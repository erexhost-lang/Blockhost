"""VPS Bootstrapper service for Dedicated Contabo Cloud VPS nodes.

Automates:
1. Contabo VPS ordering (Pro $19 -> V45 8GB, Enterprise $45 -> V46 16GB).
2. Polling for public IPv4 assignment.
3. Paramiko SSH bootstrap executing scripts/install_user_vps.sh with bh_node_<token>.
4. Node registration and DB synchronization.
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import secrets
import tarfile
import time
import uuid
import base64
import shlex
from pathlib import Path
from typing import Any, Optional

import paramiko
from sqlalchemy.orm import Session

from blockhost_backend.config.config_manager import get_settings
from blockhost_backend.database.schema import Node, NodeState, NodeType
from blockhost_backend.services.contabo_client import ContaboProvider

logger = logging.getLogger(__name__)

# Plan tier mappings to Contabo product IDs
# V45: Cloud VPS 1 (8GB RAM, 4 vCPU, 50GB NVMe)
# V46: Cloud VPS 2 (16GB RAM, 6 vCPU, 100GB NVMe)
PLAN_TO_CONTABO_PRODUCT: dict[str, str] = {
    "PRO_VPS": "V45",
    "PROFESSIONAL": "V45",
    "PRO": "V45",
    "ENTERPRISE_VPS": "V46",
    "ENTERPRISE": "V46",
}

DEFAULT_SCRIPT_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent / "scripts" / "install_user_vps.sh"
)
DEFAULT_AGENT_DIR = (
    Path(__file__).resolve().parent.parent.parent / "blockhost_agent"
)


def pack_agent_payload(package_dir: Optional[Path] = None) -> bytes:
    """Creates a tar.gz archive of blockhost_agent to unpack onto the node."""
    pkg_dir = package_dir or DEFAULT_AGENT_DIR
    buf = io.BytesIO()
    if pkg_dir.is_dir():
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            for path in sorted(pkg_dir.rglob("*")):
                if "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo"):
                    continue
                if path.is_file():
                    arcname = os.path.join("blockhost_agent", str(path.relative_to(pkg_dir)))
                    tar.add(path, arcname=arcname)
    return buf.getvalue()


def render_vps_bootstrap_command(
    token: str,
    control_plane_url: str,
    script_path: str = "/tmp/install_user_vps.sh",
    ssh_public_key_path: str | None = None,
) -> str:
    """Generates the bash invocation command for install_user_vps.sh."""
    command = (
        f"bash {shlex.quote(script_path)} --token {shlex.quote(token)} "
        f"--control-plane-url {shlex.quote(control_plane_url)}"
    )
    if ssh_public_key_path:
        command += f" --customer-ssh-public-key-file {ssh_public_key_path}"
    return command


def validate_ssh_public_key(value: str) -> str:
    """Accept one well-formed OpenSSH public key line; reject options/comments."""
    parts = value.strip().split()
    supported = {"ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384", "ecdsa-sha2-nistp521"}
    if len(parts) < 2 or parts[0] not in supported or len(value) > 2048:
        raise ValueError("Provide a valid OpenSSH RSA, Ed25519, or ECDSA public key.")
    try:
        decoded = base64.b64decode(parts[1], validate=True)
    except Exception as exc:
        raise ValueError("SSH public key data is not valid base64.") from exc
    encoded_type_len = int.from_bytes(decoded[:4], "big") if len(decoded) >= 4 else 0
    encoded_type = decoded[4 : 4 + encoded_type_len].decode("ascii", errors="ignore")
    if encoded_type != parts[0]:
        raise ValueError("SSH public key type does not match its encoded key data.")
    return f"{parts[0]} {parts[1]}" + (f" {parts[2]}" if len(parts) > 2 else "")


def ssh_bootstrap_node(
    host: str,
    root_password: str,
    token: str,
    control_plane_url: str,
    ssh_port: int = 22,
    timeout_seconds: int = 300,
    script_file_path: Optional[Path] = None,
    max_connection_retries: int = 5,
    retry_delay_seconds: float = 5.0,
    customer_ssh_public_key: str | None = None,
) -> str:
    """Connects via Paramiko SSH to a newly provisioned VPS and runs install_user_vps.sh."""
    script_path = script_file_path or DEFAULT_SCRIPT_PATH
    script_content = ""
    if script_path.is_file():
        script_content = script_path.read_text(encoding="utf-8")
    else:
        # Fallback minimal install script if external script file is not packaged
        script_content = (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "mkdir -p /etc/blockhost\n"
            f"cat <<EOF > /etc/blockhost/agent.env\n"
            f"TOKEN={token}\n"
            f"CONTROL_PLANE_URL={control_plane_url}\n"
            "AGENT_PORT=9000\n"
            "EOF\n"
            "echo BOOTSTRAP_OK\n"
        )

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

    connected = False
    last_err: Optional[Exception] = None
    for attempt in range(max_connection_retries):
        try:
            logger.info("Attempting SSH connection to %s:%s (attempt %d/%d)...", host, ssh_port, attempt + 1, max_connection_retries)
            client.connect(
                hostname=host,
                port=ssh_port,
                username="root",
                password=root_password,
                timeout=20.0,
                banner_timeout=30.0,
                look_for_keys=False,
                allow_agent=False,
            )
            connected = True
            break
        except Exception as exc:
            last_err = exc
            if attempt < max_connection_retries - 1:
                time.sleep(retry_delay_seconds)

    if not connected:
        raise ConnectionError(f"Failed to establish SSH connection to {host}:{ssh_port}: {last_err}") from last_err

    try:
        # Transfer install_user_vps.sh and blockhost_agent payload via SFTP
        try:
            sftp = client.open_sftp()
            try:
                # Ensure /tmp directory exists and write script
                with sftp.file("/tmp/install_user_vps.sh", "w") as remote_file:
                    remote_file.write(script_content)
                sftp.chmod("/tmp/install_user_vps.sh", 0o755)

                # Transfer blockhost_agent tarball if available
                agent_tar = pack_agent_payload()
                if agent_tar:
                    with sftp.file("/tmp/blockhost_agent.tar.gz", "wb") as remote_tar:
                        remote_tar.write(agent_tar)
                if customer_ssh_public_key:
                    with sftp.file("/tmp/blockhost_customer_ssh.pub", "w") as remote_key:
                        remote_key.write(validate_ssh_public_key(customer_ssh_public_key) + "\n")
                    sftp.chmod("/tmp/blockhost_customer_ssh.pub", 0o600)
            finally:
                sftp.close()
        except Exception as exc:
            logger.warning("SFTP transfer encountered issue: %s; falling back to SSH stdin stream", exc)
            # Write script via stdin stream
            stdin, _, _ = client.exec_command("cat > /tmp/install_user_vps.sh && chmod 755 /tmp/install_user_vps.sh")
            stdin.write(script_content)
            stdin.channel.shutdown_write()
            if customer_ssh_public_key:
                encoded_key = base64.b64encode((customer_ssh_public_key + "\n").encode()).decode("ascii")
                client.exec_command(
                    f"printf '%s' '{encoded_key}' | base64 -d > /tmp/blockhost_customer_ssh.pub && chmod 600 /tmp/blockhost_customer_ssh.pub"
                )

        # Unpack agent payload if present and execute bootstrap script
        exec_cmd = (
            "mkdir -p /opt/blockhost && "
            "(test -f /tmp/blockhost_agent.tar.gz && tar -xzf /tmp/blockhost_agent.tar.gz -C /opt/blockhost || true) && "
            f"{render_vps_bootstrap_command(token=token, control_plane_url=control_plane_url, script_path='/tmp/install_user_vps.sh', ssh_public_key_path='/tmp/blockhost_customer_ssh.pub' if customer_ssh_public_key else None)}"
        )

        logger.info("Running bootstrap command on %s...", host)
        _, stdout, stderr = client.exec_command(exec_cmd, timeout=timeout_seconds)

        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode("utf-8", errors="replace")
        err = stderr.read().decode("utf-8", errors="replace")

        if exit_code != 0:
            logger.error("SSH bootstrap failed with code %d on %s: %s", exit_code, host, err or out)
            raise RuntimeError(f"Bootstrap execution failed (exit {exit_code}): {err or out}")

        logger.info("SSH bootstrap completed successfully on %s", host)
        return out
    finally:
        client.close()


def provision_and_bootstrap_vps(
    node_id: uuid.UUID | str,
    plan_tier: str,
    db: Session,
    region: str = "EU",
    image_id: str = "ubuntu-24.04",
    root_password: Optional[str] = None,
    poll_interval: float = 2.0,
    max_wait_seconds: float = 300.0,
    control_plane_url: Optional[str] = None,
    provider: Optional[ContaboProvider] = None,
    customer_ssh_public_key: str | None = None,
) -> dict[str, Any]:
    """Orchestrates Contabo VPS creation, IP polling, Paramiko SSH bootstrap, and DB node binding."""
    node_uuid = uuid.UUID(str(node_id)) if not isinstance(node_id, uuid.UUID) else node_id
    node = db.get(Node, node_uuid)
    if not node:
        raise ValueError(f"Node with id {node_id} does not exist in database")

    if customer_ssh_public_key:
        customer_ssh_public_key = validate_ssh_public_key(customer_ssh_public_key)
        node.ssh_public_key = customer_ssh_public_key
        db.commit()
    elif node.owner_user_id:
        raise ValueError("Customer-owned VPS provisioning requires an SSH public key.")

    # Map plan tier to Contabo product ID
    tier_upper = str(plan_tier).upper().strip()
    product_id = PLAN_TO_CONTABO_PRODUCT.get(tier_upper)
    if not product_id:
        if "ENTERPRISE" in tier_upper:
            product_id = "V46"
        else:
            product_id = "V45"

    password = root_password or secrets.token_urlsafe(24)

    # Generate claim token bh_node_<random_hex>
    claim_token = f"bh_node_{secrets.token_hex(16)}"
    token_hash = hashlib.sha256(claim_token.encode("utf-8")).hexdigest()
    node.registration_token_hash = token_hash
    node.node_type = NodeType.DEDICATED_VPS

    settings = get_settings()
    cp_url = control_plane_url or getattr(settings, "control_plane_url", None) or "https://api.blockhost.io"

    contabo = provider or ContaboProvider()

    # Create instance in Contabo
    logger.info("Ordering Contabo VPS instance for node %s (product=%s region=%s)...", node.id, product_id, region)
    instance_id = contabo.create_instance(
        region=region,
        product_id=product_id,
        image_id=image_id,
        root_password=password,
    )

    node.provider = "contabo"
    node.provider_instance_id = str(instance_id)
    node.status = NodeState.starting
    db.commit()
    db.refresh(node)

    # Poll until public IPv4 is reported by Contabo
    start_time = time.monotonic()
    public_ip: Optional[str] = None
    while time.monotonic() - start_time < max_wait_seconds:
        try:
            inst = contabo.get_instance(instance_id)
            if inst.ipv4:
                public_ip = inst.ipv4
                break
        except Exception as exc:
            logger.debug("Polling instance %s for IPv4: %s", instance_id, exc)

        time.sleep(poll_interval)

    if not public_ip:
        raise TimeoutError(f"Contabo instance {instance_id} was not assigned an IPv4 address within {max_wait_seconds}s")

    node.ip_address = public_ip
    node.public_ipv4 = public_ip
    db.commit()
    db.refresh(node)

    # Perform SSH bootstrap via Paramiko
    logger.info("Bootstrapping node %s at %s over SSH...", node.id, public_ip)
    bootstrap_log = ssh_bootstrap_node(
        host=public_ip,
        root_password=password,
        token=claim_token,
        control_plane_url=cp_url,
        ssh_port=node.ssh_port or 22,
        customer_ssh_public_key=customer_ssh_public_key,
    )

    return {
        "node_id": str(node.id),
        "instance_id": str(instance_id),
        "ipv4": public_ip,
        "registration_token": claim_token,
        "status": "bootstrapped",
        "bootstrap_log": bootstrap_log[-2000:],
    }
