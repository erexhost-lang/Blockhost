"""
DockerRuntime — manages Docker containers for PaaS web-app / database deployments.

Supports safe rollouts, project-level bridge networks for isolation, and resource limits.
"""

from __future__ import annotations

import logging
import os
import uuid
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docker
import docker.errors

logger = logging.getLogger(__name__)

_CONTAINER_PREFIX = "blockhost-deploy"
_LABEL_MANAGED = "blockhost.managed"
_LABEL_DEPLOYMENT_ID = "blockhost.deployment_id"
_LABEL_PROJECT_ID = "blockhost.project_id"


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class DeploymentStartResult:
    container_id: str
    container_name: str
    host_port: int


@dataclass(frozen=True)
class DeploymentStatus:
    running: bool
    container_id: str | None = None
    state: str | None = None      # docker state: running, exited, paused, …
    host_port: int | None = None
    started_at: str | None = None
    exit_code: int | None = None


# ---------------------------------------------------------------------------
# DockerRuntime
# ---------------------------------------------------------------------------

class DockerRuntime:
    """Thin wrapper around the Docker SDK for managing PaaS containers."""

    def __init__(self, client: Any = None) -> None:
        self.client = client if client is not None else docker.from_env()

    # ---- helpers ---------------------------------------------------------

    def ensure_project_network(self, project_id: str) -> str:
        """Ensure a bridge network exists for the given project_id."""
        network_name = f"blockhost-net-{project_id}"
        try:
            self.client.networks.get(network_name)
        except docker.errors.NotFound:
            logger.info("Creating project network %s", network_name)
            try:
                self.client.networks.create(network_name, driver="bridge")
            except docker.errors.APIError as e:
                # Might have been created concurrently
                if "already exists" not in str(e):
                    raise
        return network_name

    def _supports_runsc(self) -> bool:
        """Check if gVisor (runsc) runtime is installed and configured in Docker daemon."""
        try:
            info = self.client.info()
            runtimes = info.get("Runtimes", {})
            return "runsc" in runtimes
        except Exception:
            return False

    def _supports_swap(self) -> bool:
        """Check if host kernel / cgroup supports swap limiting."""
        try:
            return bool(self.client.info().get("SwapLimit", False))
        except Exception:
            return False

    def _find_containers(self, deployment_id: str) -> list[docker.models.containers.Container]:
        return self.client.containers.list(
            all=True,
            filters={"label": f"{_LABEL_DEPLOYMENT_ID}={deployment_id}"},
        )

    def _find_active_container(self, deployment_id: str) -> docker.models.containers.Container | None:
        containers = self._find_containers(deployment_id)
        if not containers:
            return None
        # Return the most recently created container that is running, or the most recent overall
        containers.sort(key=lambda c: c.attrs.get("Created", ""), reverse=True)
        running = [c for c in containers if c.status == "running"]
        if running:
            return running[0]
        return containers[0]

    @staticmethod
    def _extract_host_port(container: docker.models.containers.Container, internal_port: int) -> int | None:
        """Read the ephemeral host port Docker assigned for *internal_port*."""
        container.reload()
        ports = container.attrs.get("NetworkSettings", {}).get("Ports", {})
        key = f"{internal_port}/tcp"
        bindings = ports.get(key)
        if bindings:
            try:
                return int(bindings[0]["HostPort"])
            except (KeyError, IndexError, TypeError, ValueError):
                pass
        return None

    # ---- public API ------------------------------------------------------

    def start_deployment(
        self,
        deployment_id: str,
        docker_image: str,
        internal_port: int,
        env_vars: dict[str, str] | None = None,
        volume_path: str | None = None,
        volume_mount_path: str = "/data",
        ram_limit_mb: int = 512,
        cpu_limit: float = 1.0,
        storage_limit_mb: int = 5120,
        project_id: str | None = None,
        health_check_path: str | None = None,
        startup_timeout_seconds: int = 120,
        command: list[str] | str | None = None,
        network_aliases: list[str] | None = None,
        is_database: bool = False,
        cleanup_old: bool = True,
    ) -> DeploymentStartResult:
        """Create and start a container for *deployment_id*."""
        old_containers = self._find_containers(deployment_id)

        revision_id = uuid.uuid4().hex[:8]
        container_name = f"{_CONTAINER_PREFIX}-{deployment_id}-{revision_id}"

        # Build volumes dict
        volumes: dict[str, dict[str, str]] = {}
        if volume_path:
            volumes[volume_path] = {"bind": volume_mount_path, "mode": "rw"}

        env = dict(env_vars) if env_vars else {}

        # Use a locally-present image when one exists (e.g. blockhost-build-*
        # tags built on this agent — pulling those from a registry always
        # fails), and pull only when the image is missing. This matches plain
        # `docker run` semantics.
        try:
            self.client.images.get(docker_image)
            logger.info("Image %s found locally for deployment %s; skipping pull", docker_image, deployment_id)
        except docker.errors.ImageNotFound:
            logger.info("Pulling image %s for deployment %s", docker_image, deployment_id)
            try:
                self.client.images.pull(docker_image)
            except docker.errors.APIError as exc:
                logger.error("Failed to pull image %s: %s", docker_image, exc)
                raise RuntimeError(f"Failed to pull Docker image '{docker_image}': {exc}") from exc

        logger.info("Starting container %s (image=%s, port=%d)", container_name, docker_image, internal_port)

        import os
        bind_address = os.environ.get("AGENT_BIND_IP", "127.0.0.1").strip() or "127.0.0.1"
        if os.environ.get("REQUIRE_PRIVATE_NODE_INGRESS", "false").lower() in {"1", "true", "yes"}:
            import ipaddress
            try:
                parsed_bind = ipaddress.ip_address(bind_address)
            except ValueError as exc:
                raise RuntimeError("AGENT_BIND_IP must be the node's WireGuard interface address") from exc
            if parsed_bind.is_unspecified or parsed_bind.is_loopback or parsed_bind.is_link_local or not parsed_bind.is_private:
                raise RuntimeError("App ports must bind to a private WireGuard interface address")
        
        network_name = None
        if project_id:
            network_name = self.ensure_project_network(project_id)

        labels = {
            _LABEL_MANAGED: "true",
            _LABEL_DEPLOYMENT_ID: str(deployment_id),
            "blockhost.storage_limit_mb": str(storage_limit_mb),
        }
        if project_id:
            labels[_LABEL_PROJECT_ID] = str(project_id)

        run_kwargs: dict[str, Any] = {
            "image": docker_image,
            "name": container_name,
            "detach": True,
            "ports": {f"{internal_port}/tcp": (bind_address, None)},
            "environment": env,
            "volumes": volumes or None,
            "mem_limit": f"{ram_limit_mb}m",
            "nano_cpus": int(cpu_limit * 1e9),
            "restart_policy": (
                {"Name": "on-failure", "MaximumRetryCount": 5}
                if is_database
                else {"Name": "unless-stopped"}
            ),
            "labels": labels,
            "security_opt": ["no-new-privileges:true"],
            "cap_drop": ["ALL"],
            "pids_limit": 256 if not is_database else 512,
            "mem_swappiness": 0,
        }
        
        # Workloads do not need Linux capabilities to listen on their private
        # container port; Docker publishes that port through the host proxy.
        if not is_database:
            run_kwargs.update({
                "user": "1000:1000",
            })
            if self._supports_swap():
                run_kwargs["memswap_limit"] = f"{ram_limit_mb}m"
            if self._supports_runsc():
                run_kwargs["runtime"] = "runsc"
        else:
            # Official database images initialize bind-mounted data directories
            # as root, then drop to their service user (for example postgres).
            # These narrowly scoped caps enable chown/permission setup and the
            # entrypoint's UID/GID drop without granting network/admin powers.
            run_kwargs["cap_add"] = ["CHOWN", "DAC_OVERRIDE", "FOWNER", "SETGID", "SETUID"]
            healthcheck_test = None
            if docker_image.startswith("postgres:"):
                healthcheck_test = ["CMD-SHELL", 'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"']
            elif docker_image.startswith(("mysql:", "mariadb:")):
                healthcheck_test = ["CMD-SHELL", "mysqladmin ping -h 127.0.0.1 --silent"]
            elif docker_image.startswith("redis:"):
                healthcheck_test = ["CMD-SHELL", "redis-cli ping | grep -q PONG"]
            if healthcheck_test:
                run_kwargs["healthcheck"] = {
                    "test": healthcheck_test,
                    "interval": 5_000_000_000,
                    "timeout": 3_000_000_000,
                    "retries": 5,
                    "start_period": 30_000_000_000,
                }
            if self._supports_swap():
                run_kwargs["memswap_limit"] = f"{ram_limit_mb * 2}m"

        if command:
            run_kwargs["command"] = command
        if network_name:
            run_kwargs["network"] = network_name
            if network_aliases:
                # containers.run wraps this mapping itself; passing a
                # create_networking_config result here nests EndpointsConfig
                # and Docker silently attaches the default endpoint instead.
                run_kwargs["networking_config"] = {
                    network_name: self.client.api.create_endpoint_config(aliases=network_aliases)
                }

        container = self.client.containers.run(
            **run_kwargs,
        )

        host_port = self._extract_host_port(container, internal_port)

        # Databases are not marked provisioned until their engine answers its
        # health probe; HTTP apps retain the short process-start check here.
        readiness_timeout = 60.0 if is_database and run_kwargs.get("healthcheck") else 2.0
        deadline = time.time() + readiness_timeout
        while True:
            container.reload()
            if container.status != "running":
                break
            if is_database and run_kwargs.get("healthcheck"):
                health = container.attrs.get("State", {}).get("Health", {}).get("Status")
                if health == "healthy":
                    break
                if health == "unhealthy":
                    break
            if time.time() >= deadline:
                break
            time.sleep(0.5)
        health = container.attrs.get("State", {}).get("Health", {}).get("Status")
        if container.status != "running" or (is_database and run_kwargs.get("healthcheck") and health != "healthy"):
            logger.error("Container %s failed readiness. Status: %s, health: %s", container_name, container.status, health)
            logs = container.logs(tail=50).decode('utf-8', errors='replace')
            logger.error("Container logs: %s", logs)
            raise RuntimeError(f"Container failed readiness (state={container.status}, health={health}): {logs}")

        if health_check_path and host_port:
            self._wait_for_http_health(
                container, bind_address, host_port, health_check_path,
                timeout_seconds=max(10, min(int(startup_timeout_seconds), 900)),
            )

        # Remove old containers after new one is confirmed running (unless deferred for blue/green zero-downtime cutover)
        if cleanup_old:
            for old_c in old_containers:
                logger.info("Removing old container %s for deployment %s", old_c.name, deployment_id)
                try:
                    old_c.stop(timeout=10)
                except docker.errors.APIError:
                    pass
                try:
                    old_c.remove(force=True)
                except docker.errors.APIError:
                    pass

        logger.info(
            "Container %s running (id=%s, host_port=%s)",
            container_name,
            container.short_id,
            host_port,
        )

        return DeploymentStartResult(
            container_id=container.id,
            container_name=container_name,
            host_port=host_port or 0,
        )

    def cleanup_old_containers(
        self,
        deployment_id: str,
        keep_container_id: str | None = None,
    ) -> list[str]:
        """Stop and remove old containers for deployment_id except keep_container_id."""
        containers = self._find_containers(deployment_id)
        removed: list[str] = []
        for c in containers:
            if keep_container_id and (c.id == keep_container_id or c.short_id == keep_container_id):
                continue
            logger.info("Blue/green post-cutover: removing old container %s for deployment %s", c.name, deployment_id)
            try:
                c.stop(timeout=10)
            except docker.errors.APIError:
                pass
            try:
                c.remove(force=True)
            except docker.errors.APIError:
                pass
            removed.append(c.name)
        return removed

    def _wait_for_http_health(
        self,
        container: docker.models.containers.Container,
        bind_address: str,
        host_port: int,
        health_check_path: str,
        *,
        timeout_seconds: int = 45,
    ) -> None:
        import httpx

        path = health_check_path if health_check_path.startswith("/") else f"/{health_check_path}"
        url = f"http://{bind_address}:{host_port}{path}"
        deadline = time.time() + timeout_seconds
        last_error = ""
        while time.time() < deadline:
            container.reload()
            if container.status != "running":
                logs = container.logs(tail=50).decode("utf-8", errors="replace")
                raise RuntimeError(f"Container exited before health check passed: {logs}")
            try:
                resp = httpx.get(url, timeout=2.0)
                if 200 <= resp.status_code < 500:
                    logger.info("Health check passed for %s via %s", container.name, url)
                    return
                last_error = f"HTTP {resp.status_code}"
            except Exception as exc:
                last_error = str(exc)
            time.sleep(2.0)
        logs = container.logs(tail=50).decode("utf-8", errors="replace")
        raise RuntimeError(f"Health check failed at {url}: {last_error}; logs: {logs}")

    def stop_deployment(self, deployment_id: str) -> None:
        """Stop and remove all containers for *deployment_id*."""
        containers = self._find_containers(deployment_id)
        if not containers:
            logger.info("No container found for deployment %s — nothing to stop", deployment_id)
            return

        failures: list[str] = []
        for container in containers:
            logger.info("Stopping and removing container %s", container.name)
            try:
                container.remove(force=True)
                logger.info("Removed container %s", container.name)
            except docker.errors.APIError as exc:
                logger.error("Error removing container %s: %s", container.name, exc)
                failures.append(container.name)

        remaining = self._find_containers(deployment_id)
        if remaining:
            names = ", ".join(container.name for container in remaining)
            raise RuntimeError(f"Could not remove deployment containers: {names}")
        if failures:
            logger.info("Containers disappeared despite Docker API errors for %s: %s", deployment_id, failures)

    def restart_deployment(self, deployment_id: str, *, timeout_seconds: int = 60) -> dict[str, Any]:
        """Restart an existing container in place and wait for its health probe."""
        container = self._find_active_container(deployment_id)
        if container is None:
            raise RuntimeError(f"No managed container found for deployment {deployment_id}")

        container.restart(timeout=20)
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            container.reload()
            state = container.attrs.get("State", {})
            health = (state.get("Health") or {}).get("Status")
            if container.status != "running":
                break
            if health in (None, "healthy"):
                return {
                    "container_id": container.id,
                    "container_name": container.name,
                    "health_status": health or "running",
                }
            if health == "unhealthy":
                break
            time.sleep(0.5)

        logs = container.logs(tail=50).decode("utf-8", errors="replace")
        raise RuntimeError(f"Container failed readiness after restart (state={container.status}): {logs}")

    def get_status(self, deployment_id: str) -> DeploymentStatus:
        container = self._find_active_container(deployment_id)
        if container is None:
            return DeploymentStatus(running=False)

        container.reload()
        state_info = container.attrs.get("State", {})
        state_str = state_info.get("Status", "unknown")
        running = state_str == "running"

        host_port: int | None = None
        if running:
            ports = container.attrs.get("NetworkSettings", {}).get("Ports", {})
            for _key, bindings in ports.items():
                if bindings:
                    try:
                        host_port = int(bindings[0]["HostPort"])
                        break
                    except (KeyError, IndexError, TypeError, ValueError):
                        pass

        return DeploymentStatus(
            running=running,
            container_id=container.id,
            state=state_str,
            host_port=host_port,
            started_at=state_info.get("StartedAt"),
            exit_code=state_info.get("ExitCode"),
        )

    def get_network_rx_bytes(self, deployment_id: str) -> int:
        container = self._find_active_container(deployment_id)
        if container is None:
            return 0
        try:
            stats = container.stats(stream=False)
            networks = stats.get("networks", {})
            rx_bytes = sum(net.get("rx_bytes", 0) for net in networks.values())
            return rx_bytes
        except docker.errors.APIError as exc:
            logger.warning("Failed to read stats for deployment %s: %s", deployment_id, exc)
            return 0

    def get_metrics(self, deployment_id: str) -> dict[str, Any]:
        container = self._find_active_container(deployment_id)
        if container is None:
            return {"running": False}
        try:
            container.reload()
            stats = container.stats(stream=False)
            memory = stats.get("memory_stats", {})
            networks = stats.get("networks", {})
            cpu_stats = stats.get("cpu_stats", {})
            precpu_stats = stats.get("precpu_stats", {})

            cpu_delta = (
                cpu_stats.get("cpu_usage", {}).get("total_usage", 0)
                - precpu_stats.get("cpu_usage", {}).get("total_usage", 0)
            )
            system_delta = cpu_stats.get("system_cpu_usage", 0) - precpu_stats.get("system_cpu_usage", 0)
            online_cpus = cpu_stats.get("online_cpus") or len(cpu_stats.get("cpu_usage", {}).get("percpu_usage", []) or []) or 1
            cpu_percent = 0.0
            if system_delta > 0 and cpu_delta >= 0:
                cpu_percent = (cpu_delta / system_delta) * online_cpus * 100.0

            pids_stats = stats.get("pids_stats", {})
            return {
                "running": container.status == "running",
                "state": container.status,
                "cpu_percent": round(cpu_percent, 2),
                "memory_usage_mb": memory.get("usage", 0) // (1024 * 1024),
                "memory_limit_mb": memory.get("limit", 0) // (1024 * 1024),
                "network_rx_bytes": sum(net.get("rx_bytes", 0) for net in networks.values()),
                "network_tx_bytes": sum(net.get("tx_bytes", 0) for net in networks.values()),
                "pids_current": pids_stats.get("current", 0),
                "restart_count": container.attrs.get("RestartCount", 0),
            }
        except docker.errors.APIError as exc:
            logger.warning("Failed to read metrics for deployment %s: %s", deployment_id, exc)
            return {"running": False, "error": str(exc)}

    def get_logs(self, deployment_id: str, tail: int = 200) -> list[str]:
        container = self._find_active_container(deployment_id)
        if container is None:
            return []
        try:
            raw = container.logs(tail=tail, timestamps=True)
            if isinstance(raw, bytes):
                return raw.decode("utf-8", errors="replace").splitlines()
            return list(raw)
        except docker.errors.APIError as exc:
            logger.warning("Failed to read logs for deployment %s: %s", deployment_id, exc)
            return []

    @staticmethod
    def _dockerfile_shell(command: str) -> str:
        import json
        return json.dumps(command)

    @staticmethod
    def _run_sh(command: str) -> str:
        # RUN in exec form with a JSON-encoded sh -c payload. JSON-escaping
        # keeps the entire command (newlines included) inside one instruction,
        # so a tenant-supplied command cannot inject additional Dockerfile
        # instructions such as FROM, RUN or ENV.
        import json
        return f"RUN [\"sh\", \"-c\", {json.dumps(command)}]"

    def _write_generated_dockerfile(
        self,
        build_dir: "Path",
        *,
        deployment_kind: str,
        internal_port: int,
        install_command: str | None,
        build_command: str | None,
        start_command: str | None,
        output_directory: str | None,
        runtime_version: str | None,
    ) -> None:
        import re

        if runtime_version and not re.fullmatch(r"[A-Za-z0-9._-]+", str(runtime_version)):
            raise ValueError("Invalid runtime_version")
        if output_directory:
            out_str = str(output_directory)
            if any(c in out_str for c in ("\n", "\r", '"', "\\")) or ".." in Path(out_str).parts:
                raise ValueError("Invalid output_directory")

        dockerfile = build_dir / "Dockerfile"
        if dockerfile.exists():
            from blockhost_backend.config.config_manager import get_settings

            if get_settings().production_mode:
                raise ValueError(
                    "Customer-supplied Dockerfiles are disabled on shared production workers; "
                    "use a supported managed runtime"
                )
            return

        from blockhost_backend.config.config_manager import get_settings
        if get_settings().production_mode and any(
            value for value in (install_command, build_command, start_command)
        ):
            raise ValueError(
                "Custom install, build, and start commands are disabled on shared production workers"
            )

        kind = (deployment_kind or "dockerfile").lower()
        if kind == "dockerfile":
            import json

            package_file = build_dir / "package.json"
            if (build_dir / "manage.py").is_file():
                raise ValueError("Django source detected, but its managed buildpack is not available yet")
            if (build_dir / "index.php").is_file():
                raise ValueError("PHP source detected, but its managed buildpack is not available yet")
            if package_file.is_file():
                try:
                    package = json.loads(package_file.read_text(encoding="utf-8"))
                except (OSError, ValueError) as exc:
                    raise ValueError("Could not read package.json for framework detection") from exc
                dependencies = {
                    **package.get("dependencies", {}),
                    **package.get("devDependencies", {}),
                }
                kind = "nextjs" if "next" in dependencies else "static_site"
            elif (build_dir / "requirements.txt").is_file() or (build_dir / "pyproject.toml").is_file():
                manifests = "\n".join(
                    path.read_text(encoding="utf-8", errors="replace")
                    for path in (build_dir / "requirements.txt", build_dir / "pyproject.toml", build_dir / "main.py", build_dir / "app.py")
                    if path.is_file()
                ).lower()
                if "xania" in manifests:
                    kind = "xania"
                elif "fastapi" in manifests:
                    kind = "fastapi"
                else:
                    raise ValueError("Python project not recognized. Select FastAPI/Xania or deploy a prebuilt image.")
            elif (build_dir / "index.html").is_file() or (build_dir / "dist" / "index.html").is_file():
                kind = "static_site"
            else:
                raise ValueError("Could not detect a supported framework. Add a supported manifest or choose one explicitly.")
        port = int(internal_port or 8080)
        if kind == "nextjs":
            node_version = runtime_version
            if not node_version and (build_dir / "package.json").exists():
                try:
                    import json
                    pkg = json.loads((build_dir / "package.json").read_text(encoding="utf-8"))
                    req = str(pkg.get("engines", {}).get("node", ""))
                    if "22" in req:
                        node_version = "22"
                    elif "20" in req:
                        node_version = "20"
                except Exception:
                    pass
            node_version = node_version or "20"
            install = install_command or "npm install"
            build = build_command or "npm run build"
            start = start_command or "npm start"
            dockerfile.write_text(
                "\n".join([
                    f"FROM node:{node_version}-slim",
                    "WORKDIR /app",
                    "COPY . .",
                    self._run_sh(install),
                    self._run_sh(build),
                    "ENV HOSTNAME=\"0.0.0.0\"",
                    f"ENV PORT={port}",
                    f"EXPOSE {port}",
                    f"CMD [\"sh\", \"-c\", {self._dockerfile_shell(start)}]",
                    "",
                ]),
                encoding="utf-8",
            )
            return

        if kind == "fastapi":
            python_version = runtime_version or "3.12"
            install = install_command or (
                "if [ -f requirements.txt ]; then pip install --no-cache-dir -r requirements.txt; "
                "elif [ -f pyproject.toml ]; then pip install --no-cache-dir .; "
                "else pip install --no-cache-dir fastapi uvicorn; fi"
            )
            start = start_command or f"uvicorn main:app --host 0.0.0.0 --port {port}"
            dockerfile.write_text(
                "\n".join([
                    f"FROM python:{python_version}-slim",
                    "WORKDIR /app",
                    "COPY . .",
                    self._run_sh(install),
                    f"ENV PORT={port}",
                    f"EXPOSE {port}",
                    f"CMD [\"sh\", \"-c\", {self._dockerfile_shell(start)}]",
                    "",
                ]),
                encoding="utf-8",
            )
            return

        if kind == "xania":
            python_version = runtime_version or "3.12"
            install = install_command or (
                "if [ -f requirements.txt ]; then pip install --no-cache-dir -r requirements.txt; "
                "elif [ -f pyproject.toml ]; then pip install --no-cache-dir .; "
                "else pip install --no-cache-dir xania uvicorn; fi"
            )
            start = start_command or f"uvicorn main:app --host 0.0.0.0 --port {port}"
            # Public PyPI lags the Xania repo; when the node has a local wheel
            # (XANIA_WHEEL_PATH), install it first so requirements like
            # 'xania>=4.0.2' resolve to the repo build instead of failing.
            wheel_lines: list[str] = []
            wheel_path = os.getenv("XANIA_WHEEL_PATH", "").strip()
            if wheel_path and Path(wheel_path).exists():
                wheel_file = Path(wheel_path).name
                (build_dir / wheel_file).write_bytes(Path(wheel_path).read_bytes())
                wheel_lines = [f"RUN pip install --no-cache-dir /app/{wheel_file}"]
            dockerfile.write_text(
                "\n".join([
                    f"FROM python:{python_version}-slim",
                    "WORKDIR /app",
                    "COPY . .",
                    *wheel_lines,
                    self._run_sh(install),
                    f"ENV PORT={port}",
                    f"EXPOSE {port}",
                    f"CMD [\"sh\", \"-c\", {self._dockerfile_shell(start)}]",
                    "",
                ]),
                encoding="utf-8",
            )
            return

        if kind == "static_site":
            has_package_json = (build_dir / "package.json").exists()
            effective_build_cmd = build_command
            effective_install_cmd = install_command
            if has_package_json:
                if not effective_build_cmd:
                    effective_build_cmd = "npm run build"
                if not effective_install_cmd:
                    effective_install_cmd = "npm install"

            out_dir = output_directory
            if not out_dir or out_dir == ".":
                if (build_dir / "dist").is_dir() or has_package_json:
                    out_dir = "dist"
                elif (build_dir / "build").is_dir():
                    out_dir = "build"
                elif (build_dir / "out").is_dir():
                    out_dir = "out"
                else:
                    out_dir = "."

            port = internal_port or 80
            nginx_setup = (
                "RUN chmod -R 777 /var/cache/nginx /var/run /var/log/nginx /etc/nginx/conf.d && "
                "sed -i '/user  nginx;/d' /etc/nginx/nginx.conf && "
                "sed -i 's,/var/run/nginx.pid,/tmp/nginx.pid,' /etc/nginx/nginx.conf && "
                f"sed -i 's/listen       80;/listen       {port};/g' /etc/nginx/conf.d/default.conf && "
                "sed -i 's/index  index.html index.htm;/index  index.html index.htm; try_files $uri $uri\\/ \\/index.html;/g' /etc/nginx/conf.d/default.conf"
            )
            if effective_build_cmd:
                node_version = runtime_version or "20"
                install = effective_install_cmd or "if [ -f package.json ]; then npm install; fi"
                dockerfile.write_text(
                    "\n".join([
                        f"FROM node:{node_version}-slim AS build",
                        "WORKDIR /app",
                        "COPY . .",
                        self._run_sh(install),
                        self._run_sh(effective_build_cmd),
                        "FROM nginx:alpine",
                        f"COPY --from=build /app/{out_dir} /usr/share/nginx/html",
                        nginx_setup,
                        f"EXPOSE {port}",
                        "",
                    ]),
                    encoding="utf-8",
                )
            else:
                dockerfile.write_text(
                    "\n".join([
                        "FROM nginx:alpine",
                        f"COPY {out_dir} /usr/share/nginx/html",
                        nginx_setup,
                        f"EXPOSE {port}",
                        "",
                    ]),
                    encoding="utf-8",
                )
            return

        if kind == "studio_web":
            # Studio apps receive a Node HTTP server and SQLite runtime. The
            # workspace-local SQLite file is excluded by the Studio bundler;
            # this container opens only the persistent /data mount.
            port = int(internal_port or 8000)
            server_source = r'''import express from "express";
import Database from "better-sqlite3";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
const app = express();
const port = Number(process.env.PORT || 8000);
const dbPath = process.env.BLOCKHOST_SQLITE_PATH || "/data/db.sqlite3";
const db = new Database(dbPath);
db.pragma("journal_mode = WAL");
app.use(express.json({limit:"1mb"}));
const routesRoot = path.resolve("server/routes");
function expressPath(file) {
  let rel = path.relative(routesRoot, file).replace(/\\/g, "/").replace(/\.(mjs|js)$/, "");
  rel = rel.replace(/(^|\/)index$/, "").replace(/\[\.\.\.([\w]+)\]/g, "*$1").replace(/\[([\w]+)\]/g, ":$1");
  return "/" + rel.replace(/^\/+|\/+$/g, "");
}
if (fs.existsSync(routesRoot)) {
  for (const file of fs.readdirSync(routesRoot, {recursive:true}).filter(x => /\.(mjs|js)$/.test(x))) {
    const abs = path.resolve(routesRoot, file);
    if (!abs.startsWith(routesRoot + path.sep)) continue;
    const mod = await import(pathToFileURL(abs));
    const route = expressPath(abs);
    for (const method of ["get","post","put","patch","delete"]) {
      const handler = mod[method] || (method === "get" ? mod.default : undefined);
      if (typeof handler === "function") app[method](route, (req,res) => Promise.resolve(handler(req,res,db)).catch(err => { console.error("Studio route failed", err?.message); if (!res.headersSent) res.status(500).json({error:"Request failed"}); }));
    }
  }
}
app.use(express.static("dist"));
app.get("*", (_req,res) => res.sendFile(path.resolve("dist/index.html")));
app.listen(port, "0.0.0.0");
'''
            (build_dir / "blockhost-studio-server.mjs").write_text(server_source, encoding="utf-8")
            dockerfile.write_text("\n".join([
                "FROM node:20-bookworm-slim",
                "RUN apt-get update && apt-get install -y --no-install-recommends python3 make g++ && rm -rf /var/lib/apt/lists/*",
                "WORKDIR /app",
                "COPY . .",
                "RUN npm install && npm install --no-save express@4 better-sqlite3",
                "RUN npm run build",
                "ENV PORT=" + str(port),
                "ENV BLOCKHOST_SQLITE_PATH=/data/db.sqlite3",
                "EXPOSE " + str(port),
                "CMD [\"node\", \"blockhost-studio-server.mjs\"]",
                "",
            ]), encoding="utf-8")
            return

        raise ValueError(f"Unsupported managed build framework: {kind}")

    def _docker_build_in_dir(
        self,
        build_dir: Path,
        tag: str,
        *,
        deployment_kind: str,
        internal_port: int,
        install_command: str | None,
        build_command: str | None,
        start_command: str | None,
        output_directory: str | None,
        runtime_version: str | None,
        progress_callback=None,
    ) -> str:
        """Write the generated Dockerfile (unless the source ships its own) and build."""
        from blockhost_backend.config.config_manager import get_settings

        if get_settings().production_mode:
            raise RuntimeError(
                "Source builds are disabled in production until a dedicated isolated builder "
                "is configured. Deploy a prebuilt image or use a non-production environment."
            )

        self._write_generated_dockerfile(
            build_dir,
            deployment_kind=deployment_kind,
            internal_port=internal_port,
            install_command=install_command,
            build_command=build_command,
            start_command=start_command,
            output_directory=output_directory,
            runtime_version=runtime_version,
        )

        logger.info("Building Docker image %s from %s", tag, build_dir)
        if progress_callback:
            progress_callback("Building Docker image")
        try:
            build_kwargs: dict[str, Any] = {
                "path": str(build_dir),
                "tag": tag,
                "rm": True,
                "forcerm": True,
                "network_mode": "bridge",
            }
            if self._supports_swap():
                build_kwargs["container_limits"] = {
                    "memory": 1024 * 1024 * 1024,  # Cap build container at 1GB RAM
                    "memswap": 1024 * 1024 * 1024,  # Disable swap expansion during build
                    "cpushares": 512,               # Deprioritize build CPU vs live apps
                }
            else:
                build_kwargs["container_limits"] = {
                    "memory": 1024 * 1024 * 1024,
                    "cpushares": 512,
                }
            image, build_logs = self.client.images.build(**build_kwargs)
            logger.info("Successfully built image %s", tag)
        except docker.errors.BuildError as exc:
            build_log_text = "\n".join([line.get('stream', '') for line in exc.build_log if 'stream' in line])
            logger.error("Docker build failed for %s:\n%s", tag, build_log_text)
            raise RuntimeError(f"Docker build failed: {exc}")
        except docker.errors.APIError as exc:
            logger.error("Docker API error during build for %s: %s", tag, exc)
            raise RuntimeError(f"Docker API error: {exc}")

        return tag

    @staticmethod
    def _extract_source_tar(tar_path: Path, dest_dir: Path) -> None:
        """Extract a source bundle, skipping path traversal, symlink escapes, and decompression bombs."""
        import tarfile

        MAX_ARCHIVE_MEMBERS = 2000
        MAX_TOTAL_UNCOMPRESSED_BYTES = 100 * 1024 * 1024  # 100 MB

        def _safe_member(member: tarfile.TarInfo) -> tarfile.TarInfo | None:
            name = member.name.replace("\\", "/")
            if name.startswith(("/", "\\")) or ".." in Path(name).parts:
                return None
            if not (member.isreg() or member.isdir() or member.issym() or member.islnk()):
                return None
            if member.issym() or member.islnk():
                linkname = member.linkname.replace("\\", "/")
                if linkname.startswith(("/", "\\")) or ".." in Path(linkname).parts:
                    return None
            return member

        total_bytes = 0
        member_count = 0
        dest_dir_resolved = dest_dir.resolve()

        with tarfile.open(tar_path, mode="r:gz") as tar:
            for member in tar.getmembers():
                member_count += 1
                if member_count > MAX_ARCHIVE_MEMBERS:
                    break
                total_bytes += member.size
                if total_bytes > MAX_TOTAL_UNCOMPRESSED_BYTES:
                    break
                safe = _safe_member(member)
                if safe is not None:
                    # Extra defense: verify resolved target is strictly inside destination
                    dest_target = (dest_dir_resolved / safe.name).resolve()
                    if dest_target.is_relative_to(dest_dir_resolved):
                        tar.extract(safe, path=dest_dir_resolved, filter="fully_trusted")

    def build_from_upload(
        self,
        tar_path: Path | str,
        deployment_id: str,
        *,
        deployment_kind: str = "xania",
        internal_port: int = 8080,
        install_command: str | None = None,
        build_command: str | None = None,
        start_command: str | None = None,
        output_directory: str | None = None,
        runtime_version: str | None = None,
    ) -> str:
        """Build an image from an uploaded source bundle (.tar.gz)."""
        import tempfile
        import shutil
        from pathlib import Path

        tag = f"blockhost-build-{deployment_id}"
        logger.info("Building %s from uploaded bundle %s", tag, tar_path)

        build_dir = Path(tempfile.mkdtemp(prefix=f"build-{deployment_id}-"))
        try:
            self._extract_source_tar(Path(tar_path), build_dir)
            return self._docker_build_in_dir(
                build_dir,
                tag,
                deployment_kind=deployment_kind,
                internal_port=internal_port,
                install_command=install_command,
                build_command=build_command,
                start_command=start_command,
                output_directory=output_directory,
                runtime_version=runtime_version,
            )
        finally:
            shutil.rmtree(build_dir, ignore_errors=True)

    def build_from_github(
        self,
        repo_url: str,
        branch: str,
        deployment_id: str,
        *,
        deployment_kind: str = "dockerfile",
        internal_port: int = 8080,
        install_command: str | None = None,
        build_command: str | None = None,
        start_command: str | None = None,
        output_directory: str | None = None,
        runtime_version: str | None = None,
        progress_callback=None,
    ) -> str:
        import subprocess
        import tempfile
        import shutil
        from pathlib import Path

        if not repo_url or not str(repo_url).startswith("https://") or str(repo_url).startswith("-"):
            raise ValueError("Invalid github_repo_url: must start with https://")
        if not branch or str(branch).startswith("-"):
            raise ValueError("Invalid branch")

        tag = f"blockhost-build-{deployment_id}"
        logger.info("Starting GitHub build for %s (branch: %s) -> %s", repo_url, branch, tag)

        build_dir = Path(tempfile.mkdtemp(prefix=f"build-{deployment_id}-"))
        try:
            logger.info("Cloning %s into %s", repo_url, build_dir)
            result = subprocess.run(
                ["git", "clone", "--depth", "1", "-b", branch, repo_url, str(build_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                logger.error("Git clone failed:\nSTDOUT:\n%s\nSTDERR:\n%s", result.stdout, result.stderr)
                raise RuntimeError(f"Git clone failed: {result.stderr}")

            if progress_callback:
                progress_callback("Source cloned; preparing build image")

            return self._docker_build_in_dir(
                build_dir,
                tag,
                deployment_kind=deployment_kind,
                internal_port=internal_port,
                install_command=install_command,
                build_command=build_command,
                start_command=start_command,
                output_directory=output_directory,
                runtime_version=runtime_version,
                progress_callback=progress_callback,
            )
        finally:
            shutil.rmtree(build_dir, ignore_errors=True)

    def remove_deployment(self, deployment_id: str) -> None:
        self.stop_deployment(deployment_id)

    def list_managed_containers(self) -> list[dict[str, Any]]:
        containers = self.client.containers.list(
            all=True,
            filters={"label": f"{_LABEL_MANAGED}=true"},
        )
        results = []
        for c in containers:
            c.reload()
            state_info = c.attrs.get("State", {})
            host_port = None
            ports = c.attrs.get("NetworkSettings", {}).get("Ports", {})
            for _k, bindings in ports.items():
                if bindings:
                    try:
                        host_port = int(bindings[0]["HostPort"])
                        break
                    except (KeyError, IndexError, TypeError, ValueError):
                        pass
            results.append({
                "container_id": c.id,
                "name": c.name,
                "deployment_id": c.labels.get(_LABEL_DEPLOYMENT_ID),
                "state": state_info.get("Status", "unknown"),
                "health_status": (state_info.get("Health") or {}).get("Status"),
                "restart_count": state_info.get("RestartCount", 0),
                "image": c.image.tags[0] if c.image.tags else str(c.image.id)[:19],
                "host_port": host_port,
            })
        return results

    def run_docker_exec(self, deployment_id: str, cmd: list[str], stdout_file: str | None = None, stdin_file: str | None = None) -> int:
        """Run docker exec using subprocess to allow streaming to/from disk files."""
        container = self._find_active_container(deployment_id)
        if container is None:
            raise RuntimeError(f"No active container found for deployment {deployment_id}")
            
        import subprocess
        full_cmd = ["docker", "exec"]
        if stdin_file:
            full_cmd.append("-i")
        full_cmd.extend([container.name])
        full_cmd.extend(cmd)
        
        logger.info("Running %s", full_cmd)
        
        stdin_f = open(stdin_file, 'rb') if stdin_file else None
        stdout_f = open(stdout_file, 'wb') if stdout_file else None
        
        try:
            result = subprocess.run(full_cmd, stdin=stdin_f, stdout=stdout_f)
            return result.returncode
        finally:
            if stdin_f: stdin_f.close()
            if stdout_f: stdout_f.close()
