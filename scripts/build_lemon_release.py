#!/usr/bin/env python3
"""Lemon Squeezy Commercial Release Packager (Personal & Reseller Editions).

Packages BlockHost into optimized, ultra-lean commercial ZIP archives:
- dist/blockhost-personal-v1.0.zip (< 20 MB target)
- dist/blockhost-reseller-v1.0.zip (< 30 MB target)

Features:
- Enforces build-time EDITION compilation into native C-extensions (.so).
- Complete stripping of reseller machinery (22 modules) in Personal Edition.
- Dynamic generation of Personal schema (19 core tables, zero reseller models).
- Secret & Path Scanner (rejects .env, private keys, API tokens, workstation paths).
- Native .so stripping and string audit to ensure zero personal path leakage.
- Post-build verification asserting zero reseller artifacts in Personal zip.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist"

EXCLUDE_DIR_NAMES = {
    ".git",
    ".github",
    ".venv",
    ".venv311",
    "venv",
    "ENV",
    "env",
    "tests",
    ".pytest_cache",
    ".coverage",
    "htmlcov",
    "__pycache__",
    "build",
    "dist",
    "agent_storage",
    "servers",
    "backups",
    "node_modules",
    ".next",
    ".vite",
    ".dart_tool",
    "workspaces",
    "snapshots",
    ".zcode",
    "tmp",
    "flutter_client",
    "runtime_binaries",
    "website",
    "blockhost-admin",
    "source_uploads",
    "gui-test-screenshots",
}

EXCLUDE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".db-shm",
    ".db-wal",
    ".log",
    ".dump",
}

EXCLUDE_EXACT_FILES = {
    ".env",
    ".env.local",
    ".env.example.bak",
    ".license_cache.json",
    "license_cache.json",
    "build_lemon_release.py",
    "smoke_test_buyer_flow.sh",
    "compile_core.py",
    "local_stack.sh",
    "run_local_simulation.sh",
    "start_dev_stack.sh",
    "install_user_vps.sh",
}

CORE_PROPRIETARY_STEMS = {
    "edition",
    "deployments",
    "license_guard",
}

RESELLER_PROPRIETARY_STEMS = {
    "node_migrator",
    "billing_lifecycle",
    "evacuator",
}

# The 22 reseller modules stripped from Personal edition
RESELLER_STRIP_FILENAMES = {
    "billing.py",
    "platform_billing.py",
    "credits.py",
    "credits_internal.py",
    "servers_migration.py",
    "google_auth.py",
    "openrouter_service.py",
    "contabo_client.py",
    "vps_bootstrapper.py",
    "node_migrator.py",
    "migration_guards.py",
    "node_rebalancer.py",
    "billing_lifecycle.py",
    "evacuator.py",
    "update_paddle_prices.py",
}

RESELLER_STRIP_DIRS = {
    "cloud",
}

FORBIDDEN_CONTENT_PATTERNS = [
    b"-----" + b"BEGIN " + b"PRIVATE KEY-----",
    b"-----" + b"BEGIN " + b"RSA PRIVATE KEY-----",
    b"-----" + b"BEGIN " + b"OPENSSH PRIVATE KEY-----",
    b"-----" + b"BEGIN " + b"EC PRIVATE KEY-----",
    b"/" + b"home" + b"/seems",
]

LIVE_TOKEN_REGEXES = [
    re.compile(rb"sk-ant-[A-Za-z0-9_-]{30,}"),
    re.compile(rb"ghp_[A-Za-z0-9_]{30,}"),
    re.compile(rb"sq0csp-[A-Za-z0-9_-]{30,}"),
]

FORBIDDEN_FILE_PATTERNS = [
    "id_rsa",
    "id_ed25519",
]


def is_excluded_path(path: Path, edition: str) -> bool:
    """Checks whether a path belongs to an excluded directory, file, or edition boundary."""
    base_name = path.name.split(".")[0]

    # Proprietary Cython modules handling
    if edition == "personal":
        # In Personal, reseller proprietary modules are completely stripped (no .py, no .so)
        if base_name in RESELLER_PROPRIETARY_STEMS:
            return True
        if base_name in CORE_PROPRIETARY_STEMS:
            if path.suffix.lower() == ".so":
                return False  # Compiled native binary MUST be shipped
            if path.suffix.lower() in {".py", ".c", ".pyx"}:
                return True   # Proprietary source code MUST NEVER be shipped
    else:  # reseller
        all_proprietary = CORE_PROPRIETARY_STEMS | RESELLER_PROPRIETARY_STEMS
        if base_name in all_proprietary:
            if path.suffix.lower() == ".so":
                return False  # Compiled native binary MUST be shipped
            if path.suffix.lower() in {".py", ".c", ".pyx"}:
                return True   # Proprietary source code MUST NEVER be shipped

    # Personal Edition stripping rules
    if edition == "personal":
        if path.name in RESELLER_STRIP_FILENAMES:
            return True
        for part in path.parts:
            if part in RESELLER_STRIP_DIRS and "services" in path.parts:
                return True
        if path.name in {"LICENSE-COMMERCIAL.md", "LICENSE-RESELLER.md"}:
            return True
    else:
        if path.name in {"LICENSE-COMMERCIAL.md", "LICENSE-PERSONAL.md"}:
            return True

    for part in path.parts:
        if part == "database":
            if "blockhost_backend" in path.parts:
                continue
            return True
        if part in EXCLUDE_DIR_NAMES:
            return True
        if part.startswith(".env") and part != ".env.example":
            return True

    if path.name in EXCLUDE_EXACT_FILES:
        return True

    if path.suffix.lower() in EXCLUDE_EXTENSIONS:
        return True

    for pattern in FORBIDDEN_FILE_PATTERNS:
        if pattern in path.name:
            return True

    return False


def scan_file_for_secrets(file_path: Path, content: bytes | None = None) -> None:
    """Scans individual file or content bytes for leaked secrets, private keys, or personal paths."""
    if file_path.suffix.lower() in {".pem", ".pfx", ".p12", ".keystore"}:
        raise ValueError(f"Secret Scan Violation: Private key/certificate file included: {file_path}")

    binary_suffixes = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".woff", ".woff2", ".ttf", ".eot", ".zip", ".tar", ".gz"}
    if file_path.suffix.lower() in binary_suffixes:
        return

    if content is None:
        try:
            content = file_path.read_bytes()
        except Exception:
            return

    for pattern in FORBIDDEN_CONTENT_PATTERNS:
        if pattern in content:
            raise ValueError(f"Secret Scan Violation: Forbidden pattern '{pattern.decode()}' found in {file_path}")

    for token_regex in LIVE_TOKEN_REGEXES:
        if token_regex.search(content):
            raise ValueError(f"Secret Scan Violation: Live secret token pattern found in {file_path}")


def generate_personal_schema(source_file: Path) -> str:
    """Generates the clean Personal schema with 19 core tables and stubs."""
    text = source_file.read_text(encoding="utf-8")
    reseller_classes = [
        "BillingPlan", "BillingSubscription", "PlatformPlan", "UsagePeriod", "UsageEvent",
        "BillingTransaction", "BillingAuditLog", "ProcessedWebhookEvent",
        "BlockcoinTransaction", "ModelPrice", "ProcessedSpendKey",
        "ProviderNodePool", "UserArchive",
    ]

    # Remove User.archives relationship
    text = re.sub(r"^[ \t]*archives:[^\n]*\n", "", text, flags=re.MULTILINE)

    # Remove each reseller class definition
    for cls_name in reseller_classes:
        pattern = rf"class {cls_name}\(Base\):.*?(?=(?:\nclass |\Z))"
        text, n = re.subn(pattern, "", text, flags=re.DOTALL)
        if n == 0:
            raise RuntimeError(f"Failed to locate and strip reseller class: {cls_name}")

    # Append compatibility stubs for Personal Edition
    stubs = "\n\n# Reseller compatibility stubs for Personal Edition (omitted in Personal release)\n"
    for cls_name in reseller_classes:
        stubs += f"{cls_name} = None\n"

    return text + stubs


def write_edition_source(edition: str) -> None:
    """Writes the edition.py source file before Cython compilation."""
    edition_file = ROOT_DIR / "src" / "blockhost_backend" / "edition.py"
    if edition == "personal":
        content = (
            '"""BlockHost Personal Edition configuration (build-time compiled constant)."""\n\n'
            'EDITION = "personal"\n'
            'MAX_NODES = 3\n'
            'REGISTRATION_ENABLED = False\n'
        )
    else:
        content = (
            '"""BlockHost Reseller Edition configuration (build-time compiled constant)."""\n\n'
            'EDITION = "reseller"\n'
            'MAX_NODES = None\n'
            'REGISTRATION_ENABLED = True\n'
        )
    edition_file.write_text(content, encoding="utf-8")


def bake_release_signing_secret() -> str:
    """Generates a random 64-char hex secret and bakes it into license_guard.py before Cython build."""
    lg_path = ROOT_DIR / "src" / "blockhost_backend" / "services" / "license_guard.py"
    secret = secrets.token_hex(32)
    content = lg_path.read_text(encoding="utf-8")
    content = re.sub(
        r'RELEASE_SIGNING_SECRET:\s*str\s*=\s*"[^"]*"',
        f'RELEASE_SIGNING_SECRET: str = "{secret}"',
        content,
    )
    lg_path.write_text(content, encoding="utf-8")
    return secret


def restore_release_signing_secret() -> None:
    """Restores the default uncompiled dev secret in license_guard.py after build."""
    lg_path = ROOT_DIR / "src" / "blockhost_backend" / "services" / "license_guard.py"
    content = lg_path.read_text(encoding="utf-8")
    content = re.sub(
        r'RELEASE_SIGNING_SECRET:\s*str\s*=\s*"[^"]*"',
        'RELEASE_SIGNING_SECRET: str = "bh_rel_sec_uncompiled_dev_secret_default"',
        content,
    )
    lg_path.write_text(content, encoding="utf-8")


def bake_release_config(
    store_id: str | None = None,
    product_id: str | None = None,
    personal_variant_id: str | None = None,
    reseller_variant_id: str | None = None,
) -> None:
    """Updates release_config.json before archive packaging."""
    cfg_file = ROOT_DIR / "src" / "blockhost_backend" / "release_config.json"
    data = {}
    if cfg_file.is_file():
        try:
            data = json.loads(cfg_file.read_text(encoding="utf-8"))
        except Exception:
            pass

    if store_id:
        try:
            data["store_id"] = int(store_id)
        except ValueError:
            data["store_id"] = store_id

    if product_id:
        try:
            data["product_id"] = int(product_id)
        except ValueError:
            data["product_id"] = product_id

    if personal_variant_id:
        try:
            data["personal_variant_id"] = int(personal_variant_id)
        except ValueError:
            data["personal_variant_id"] = personal_variant_id

    if reseller_variant_id:
        try:
            data["reseller_variant_id"] = int(reseller_variant_id)
        except ValueError:
            data["reseller_variant_id"] = reseller_variant_id

    cfg_file.write_text(json.dumps(data, indent=2), encoding="utf-8")


def verify_release_archive(zip_path: Path, edition: str) -> None:
    """Performs rigorous post-build verification on the assembled release ZIP archive."""
    print(f" 🔍 Running post-build verification on {zip_path.name}...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        namelist = zf.namelist()

        # 1. Verify required compiled extensions exist
        expected_stems = ["edition", "deployments", "license_guard"]
        if edition == "reseller":
            expected_stems.extend(["node_migrator", "billing_lifecycle", "evacuator"])

        for stem in expected_stems:
            matching = [n for n in namelist if f"/{stem}." in n and n.endswith(".so")]
            if not matching:
                raise RuntimeError(f"Verification Failed: Missing required compiled extension '{stem}.so' in {zip_path.name}")

        # 2. Verify no proprietary source files (.py or .c) are present
        for stem in expected_stems:
            for bad_ext in [".py", ".c", ".pyx"]:
                bad = [n for n in namelist if n.endswith(f"/{stem}{bad_ext}") or n == f"{stem}{bad_ext}"]
                if bad:
                    raise RuntimeError(f"Verification Failed: Proprietary source file leaked: {bad} in {zip_path.name}")

        # 3. Personal Edition specific boundary checks
        if edition == "personal":
            # Check forbidden reseller modules
            for bad_file in RESELLER_STRIP_FILENAMES:
                bad = [n for n in namelist if n.endswith(f"/{bad_file}") or f"/{bad_file.split('.')[0]}." in n and n.endswith(".so")]
                if bad:
                    raise RuntimeError(f"Verification Failed: Personal edition contains forbidden reseller module: {bad}")

            for bad_stem in RESELLER_PROPRIETARY_STEMS:
                bad = [n for n in namelist if f"/{bad_stem}." in n]
                if bad:
                    raise RuntimeError(f"Verification Failed: Personal edition contains reseller proprietary module '{bad_stem}': {bad}")

            # Check forbidden cloud directory
            bad_cloud = [n for n in namelist if "/cloud/" in n]
            if bad_cloud:
                raise RuntimeError(f"Verification Failed: Personal edition contains forbidden cloud directory: {bad_cloud}")

            # Check database schema purity
            schema_entry = [n for n in namelist if n.endswith("database/schema.py")]
            if not schema_entry:
                raise RuntimeError(f"Verification Failed: Missing database/schema.py in {zip_path.name}")
            schema_text = zf.read(schema_entry[0]).decode("utf-8")
            for res_cls in ["BillingPlan(Base)", "BillingSubscription(Base)", "PlatformPlan(Base)", "UserArchive(Base)"]:
                if res_cls in schema_text:
                    raise RuntimeError(f"Verification Failed: Personal schema contains reseller definition '{res_cls}'")

        # 4. String audit: extract .so files and check for workstation paths
        with tempfile.TemporaryDirectory() as tmpdir:
            for n in namelist:
                if n.endswith(".so"):
                    extracted = zf.extract(n, tmpdir)
                    res = subprocess.run(["strings", extracted], capture_output=True, text=True)
                    forbidden_path = "/home/" + "seems"
                    if forbidden_path in res.stdout:
                        raise RuntimeError(f"Verification Failed: Personal path '{forbidden_path}' leaked into binary {n}")

    print(f" ✅ Post-build verification passed for {zip_path.name} ({edition.upper()} edition)!")


def build_release_zip(
    edition: str = "personal",
    output_path: Path | None = None,
    store_id: str | None = None,
    product_id: str | None = None,
    personal_variant_id: str | None = None,
    reseller_variant_id: str | None = None,
) -> Tuple[Path, int, int, str]:
    """Assembles and verifies the commercial release ZIP package for the given edition."""
    if edition not in ("personal", "reseller"):
        raise ValueError(f"Invalid edition '{edition}'. Must be 'personal' or 'reseller'.")

    if output_path is None:
        output_path = DIST_DIR / f"blockhost-{edition}-v1.0.zip"

    bake_release_config(
        store_id=store_id,
        product_id=product_id,
        personal_variant_id=personal_variant_id,
        reseller_variant_id=reseller_variant_id,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        output_path.unlink()

    file_entries: List[Tuple[int, str]] = []  # (size, arcname)
    total_raw_bytes = 0

    print("=================================================================")
    print(f" 📦 BlockHost Commercial Release Packager — {edition.upper()} EDITION")
    print(f" Source Root : {ROOT_DIR}")
    print(f" Target Zip  : {output_path}")
    print("=================================================================")

    # 0. Write edition.py and compile fresh Cython core proprietary modules
    write_edition_source(edition)
    bake_release_signing_secret()

    try:
        py311_bin = ROOT_DIR / ".venv311" / "bin" / "python"
        python_exec = str(py311_bin) if py311_bin.is_file() else sys.executable
        print(f" ⚙️ Compiling {edition} proprietary modules into .so using {python_exec}...")
        subprocess.run(
            [python_exec, str(ROOT_DIR / "scripts" / "compile_core.py"), f"--edition={edition}", "build_ext", "--inplace"],
            check=True,
            cwd=ROOT_DIR,
        )
        for so_file in (ROOT_DIR / "src").rglob("*.so"):
            subprocess.run(["strip", "--strip-unneeded", str(so_file)], check=False)
    finally:
        restore_release_signing_secret()

    # 1. Collect root files
    root_files_whitelist = [
        "Dockerfile.pro-release",
        "docker-compose.pro.yml",
        ".dockerignore",
        "start.sh",
        "start.ps1",
        "BUYER_README.md",
        "PRODUCT_DESCRIPTION.md",
        "REFUND_AND_SUPPORT.md",
        "PRIVACY.md",
        "pyproject.toml",
        "alembic.ini",
    ]

    files_to_pack: List[Tuple[Path, str, bytes | None]] = []  # (file_path, arcname, override_content)

    top_folder = f"blockhost-{edition}"
    for fname in root_files_whitelist:
        fpath = ROOT_DIR / fname
        if fpath.is_file():
            files_to_pack.append((fpath, f"{top_folder}/{fname}", None))

    # Add correct license file
    license_src = ROOT_DIR / (f"LICENSE-{edition.upper()}.md")
    if license_src.is_file():
        files_to_pack.append((license_src, f"{top_folder}/LICENSE.md", None))
        files_to_pack.append((license_src, f"{top_folder}/{license_src.name}", None))

    # Directories to include
    include_directories = [
        ROOT_DIR / "src",
        ROOT_DIR / "scripts",
        ROOT_DIR / "deploy",
        ROOT_DIR / "docs",
        ROOT_DIR / "alembic",
    ]

    personal_schema_content: bytes | None = None
    if edition == "personal":
        raw_schema = generate_personal_schema(ROOT_DIR / "src" / "blockhost_backend" / "database" / "schema.py")
        personal_schema_content = raw_schema.encode("utf-8")

    for inc_dir in include_directories:
        if not inc_dir.is_dir():
            continue
        for root, dirs, files in os.walk(inc_dir):
            root_path = Path(root)
            dirs[:] = [d for d in dirs if not is_excluded_path(root_path / d, edition)]
            for file in sorted(files):
                file_path = root_path / file
                if is_excluded_path(file_path, edition):
                    continue
                rel = file_path.relative_to(ROOT_DIR)
                arcname = f"{top_folder}/{rel}"

                override = None
                if edition == "personal" and file_path == ROOT_DIR / "src" / "blockhost_backend" / "database" / "schema.py":
                    override = personal_schema_content

                files_to_pack.append((file_path, arcname, override))

    # 2. Security Scan & Packing
    print(f" Scanning {len(files_to_pack)} candidate files for secrets and forbidden paths...")
    with zipfile.ZipFile(output_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zipf:
        for file_path, arcname, override in files_to_pack:
            scan_file_for_secrets(file_path, content=override)
            if override is not None:
                fsize = len(override)
                zipf.writestr(arcname, override)
            else:
                fsize = file_path.stat().st_size
                zipf.write(file_path, arcname=arcname)
            file_entries.append((fsize, arcname))
            total_raw_bytes += fsize

    # Clean up workspace compiled artifacts and restore edition.py
    for so_file in (ROOT_DIR / "src").rglob("*.so"):
        try:
            so_file.unlink()
        except OSError:
            pass
    shutil.rmtree(ROOT_DIR / "build", ignore_errors=True)
    write_edition_source("reseller")  # Restore dev workspace to default reseller state

    zip_size_bytes = output_path.stat().st_size
    zip_size_mb = zip_size_bytes / (1024 * 1024)

    # 4. Size constraints
    max_mb = 20.0 if edition == "personal" else 30.0
    if zip_size_mb > max_mb:
        output_path.unlink()
        raise RuntimeError(f"Release ZIP size ({zip_size_mb:.2f} MB) exceeds maximum allowed {max_mb} MB limit!")

    # 5. Verification & Audit Check
    verify_release_archive(output_path, edition)

    # 6. Compute SHA256 Checksum
    hasher = hashlib.sha256()
    with open(output_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    zip_sha256 = hasher.hexdigest()

    # 7. Print Audit Report
    file_entries.sort(key=lambda x: x[0], reverse=True)
    print("\n-----------------------------------------------------------------")
    print(f" 📊 TOP 20 LARGEST FILES IN {edition.upper()} ZIP:")
    print("-----------------------------------------------------------------")
    for size, name in file_entries[:20]:
        print(f"  {size / 1024:>8.1f} KB  |  {name}")
    print("-----------------------------------------------------------------")

    print(f"\n✅ {edition.upper()} Edition Release Archive Built Successfully!")
    print(f" Total files bundled  : {len(file_entries)}")
    print(f" Raw uncompressed     : {total_raw_bytes / (1024*1024):.2f} MB")
    print(f" Compressed ZIP size  : {zip_size_mb:.2f} MB (Target < {max_mb:.0f} MB)")
    print(f" SHA-256 Checksum     : {zip_sha256}")
    print(f" Artifact Path        : {output_path}")

    return output_path, len(file_entries), zip_size_bytes, zip_sha256


def main() -> None:
    parser = argparse.ArgumentParser(description="Lemon Squeezy Commercial Release Packager")
    parser.add_argument(
        "--edition",
        choices=["personal", "reseller"],
        default="personal",
        help="Edition to build ('personal' or 'reseller')",
    )
    parser.add_argument("--store-id", help="Lemon Squeezy Store ID", default=os.getenv("LEMON_STORE_ID"))
    parser.add_argument("--product-id", help="Lemon Squeezy Product ID", default=os.getenv("LEMON_PRODUCT_ID"))
    parser.add_argument("--personal-variant-id", help="Lemon Squeezy Personal Variant ID", default=os.getenv("LEMON_PERSONAL_VARIANT_ID"))
    parser.add_argument("--reseller-variant-id", help="Lemon Squeezy Reseller Variant ID", default=os.getenv("LEMON_RESELLER_VARIANT_ID"))
    parser.add_argument("--out", help="Output zip path (defaults to dist/blockhost-{edition}-v1.0.zip)")
    args = parser.parse_args()

    out_path = Path(args.out) if args.out else None

    build_release_zip(
        edition=args.edition,
        output_path=out_path,
        store_id=args.store_id,
        product_id=args.product_id,
        personal_variant_id=args.personal_variant_id,
        reseller_variant_id=args.reseller_variant_id,
    )


if __name__ == "__main__":
    main()
