#!/usr/bin/env python3
"""Lemon Squeezy Commercial Release Packager.

Packages the BlockHost Pro Kit into an optimized, ultra-lean commercial ZIP archive:
dist/blockhost-pro-kit-v1.0.zip (< 30 MB target).

Features:
- Rigorous Secret & Path Scanner (rejects .env, private keys, API tokens, and personal paths).
- Selective packaging (omits node_modules, build caches, test fixtures, venvs, and local DBs).
- Top 20 largest files audit printout.
- Bakes in Lemon Squeezy Store ID and Product ID into release_config.json if specified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import subprocess
import zipfile
from pathlib import Path
from typing import List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist"
OUTPUT_ZIP = DIST_DIR / "blockhost-pro-kit-v1.0.zip"

# Explicit directory exclusions
EXCLUDE_DIR_NAMES = {
    ".git",
    ".github",
    ".venv",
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

# Explicit file extension exclusions
EXCLUDE_EXTENSIONS = {
    ".pyc",
    ".pyo",
    ".pyd",
    ".so",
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

PROPRIETARY_MODULE_STEMS = {
    "deployments",
    "node_migrator",
    "billing_lifecycle",
    "evacuator",
    "license_guard",
}

# Secret scanner signatures (constructed dynamically to avoid self-matching)
FORBIDDEN_CONTENT_PATTERNS = [
    b"-----" + b"BEGIN " + b"PRIVATE KEY-----",
    b"-----" + b"BEGIN " + b"RSA PRIVATE KEY-----",
    b"-----" + b"BEGIN " + b"OPENSSH PRIVATE KEY-----",
    b"-----" + b"BEGIN " + b"EC PRIVATE KEY-----",
    b"/" + b"home" + b"/seems",  # Personal workstation path check
]

SUSPICIOUS_TOKEN_PREFIXES = [
    b"sk-" + b"ant-",
    b"gh" + b"p_",
    b"sq0" + b"csp-",
]

FORBIDDEN_FILE_PATTERNS = [
    "id_rsa",
    "id_ed25519",
]


def is_excluded_path(path: Path) -> bool:
    """Checks whether a path belongs to an excluded directory or file."""
    base_name = path.name.split(".")[0]
    if base_name in PROPRIETARY_MODULE_STEMS:
        if path.suffix.lower() == ".so":
            return False  # Pre-compiled native artifact MUST be shipped
        if path.suffix.lower() in {".py", ".c", ".pyx"}:
            return True   # Proprietary source code MUST NEVER be shipped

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


import re

LIVE_TOKEN_REGEXES = [
    re.compile(rb"sk-ant-[A-Za-z0-9_-]{30,}"),
    re.compile(rb"ghp_[A-Za-z0-9_]{30,}"),
    re.compile(rb"sq0csp-[A-Za-z0-9_-]{30,}"),
]


def scan_file_for_secrets(file_path: Path) -> None:
    """Scans individual file for leaked secrets, private keys, or personal paths."""
    if file_path.suffix.lower() in {".pem", ".pfx", ".p12", ".keystore"}:
        raise ValueError(f"Secret Scan Violation: Private key/certificate file included: {file_path}")

    binary_suffixes = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".woff", ".woff2", ".ttf", ".eot", ".zip", ".tar", ".gz"}
    if file_path.suffix.lower() in binary_suffixes:
        return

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


def bake_release_config(store_id: str | None = None, product_id: str | None = None) -> None:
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

    cfg_file.write_text(json.dumps(data, indent=2), encoding="utf-8")


def build_release_zip(
    output_path: Path = OUTPUT_ZIP,
    store_id: str | None = None,
    product_id: str | None = None,
) -> Tuple[Path, int, int, str]:
    """Assembles and verifies the commercial release ZIP package."""
    bake_release_config(store_id, product_id)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.exists():
        output_path.unlink()

    file_entries: List[Tuple[int, str]] = []  # (size, arcname)
    total_raw_bytes = 0

    print("=================================================================")
    print(" 📦 BlockHost Pro — Lemon Squeezy Commercial Release Packager")
    print(f" Source Root : {ROOT_DIR}")
    print(f" Target Zip  : {output_path}")
    print("=================================================================")

    # 0. Ensure fresh Cython compilation of core proprietary modules
    py311_bin = ROOT_DIR / ".venv311" / "bin" / "python"
    python_exec = str(py311_bin) if py311_bin.is_file() else sys.executable
    print(f" ⚙️ Compiling core proprietary modules into .so using {python_exec}...")
    subprocess.run(
        [python_exec, str(ROOT_DIR / "scripts" / "compile_core.py"), "build_ext", "--inplace"],
        check=True,
        cwd=ROOT_DIR,
    )
    for so_file in (ROOT_DIR / "src").rglob("*.so"):
        subprocess.run(["strip", "--strip-unneeded", str(so_file)], check=False)

    # 1. Collect core root release files
    root_files_whitelist = [
        "Dockerfile.pro-release",
        "docker-compose.pro.yml",
        ".dockerignore",
        "start.sh",
        "start.ps1",
        "BUYER_README.md",
        "LICENSE-COMMERCIAL.md",
        "PRODUCT_DESCRIPTION.md",
        "REFUND_AND_SUPPORT.md",
        "PRIVACY.md",
        "pyproject.toml",
        "alembic.ini",
    ]

    # Directories in blockhost to include
    include_directories = [
        ROOT_DIR / "src",
        ROOT_DIR / "scripts",
        ROOT_DIR / "deploy",
        ROOT_DIR / "docs",
        ROOT_DIR / "alembic",
    ]

    files_to_pack: List[Tuple[Path, str]] = []  # (file_path, arcname)

    for fname in root_files_whitelist:
        fpath = ROOT_DIR / fname
        if fpath.is_file():
            files_to_pack.append((fpath, f"blockhost-pro-kit/{fname}"))

    for inc_dir in include_directories:
        if not inc_dir.is_dir():
            continue
        for root, dirs, files in os.walk(inc_dir):
            root_path = Path(root)
            dirs[:] = [d for d in dirs if not is_excluded_path(root_path / d)]
            for file in sorted(files):
                file_path = root_path / file
                if is_excluded_path(file_path):
                    continue
                rel = file_path.relative_to(ROOT_DIR)
                files_to_pack.append((file_path, f"blockhost-pro-kit/{rel}"))

    # 2. Security Scan & Packing
    print(f" Scanning {len(files_to_pack)} candidate files for secrets and forbidden paths...")
    with zipfile.ZipFile(output_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zipf:
        for file_path, arcname in files_to_pack:
            scan_file_for_secrets(file_path)
            fsize = file_path.stat().st_size
            zipf.write(file_path, arcname=arcname)
            file_entries.append((fsize, arcname))
            total_raw_bytes += fsize

    # Clean up temporary compiled artifacts from workspace so source tests remain pure
    for so_file in (ROOT_DIR / "src").rglob("*.so"):
        try:
            so_file.unlink()
        except OSError:
            pass
    shutil.rmtree(ROOT_DIR / "build", ignore_errors=True)

    zip_size_bytes = output_path.stat().st_size
    zip_size_mb = zip_size_bytes / (1024 * 1024)

    # 4. Verification & Constraints
    MAX_ALLOWED_MB = 30.0
    if zip_size_mb > MAX_ALLOWED_MB:
        output_path.unlink()
        raise RuntimeError(f"Release ZIP size ({zip_size_mb:.2f} MB) exceeds maximum allowed {MAX_ALLOWED_MB} MB limit!")

    # 5. Compute SHA256 Checksum
    hasher = hashlib.sha256()
    with open(output_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    zip_sha256 = hasher.hexdigest()

    # 6. Print Audit Report & Top 20 Largest Files
    file_entries.sort(key=lambda x: x[0], reverse=True)
    print("\n-----------------------------------------------------------------")
    print(" 📊 TOP 20 LARGEST FILES INCLUDED IN ZIP:")
    print("-----------------------------------------------------------------")
    for size, name in file_entries[:20]:
        print(f"  {size / 1024:>8.1f} KB  |  {name}")
    print("-----------------------------------------------------------------")

    print("\n✅ Lemon Squeezy Commercial Release Archive Built Successfully!")
    print(f" Total files bundled  : {len(file_entries)}")
    print(f" Raw uncompressed     : {total_raw_bytes / (1024*1024):.2f} MB")
    print(f" Compressed ZIP size  : {zip_size_mb:.2f} MB (Target < 30 MB)")
    print(f" SHA-256 Checksum     : {zip_sha256}")
    print(f" Artifact Path        : {output_path}")

    return output_path, len(file_entries), zip_size_bytes, zip_sha256


def main() -> None:
    parser = argparse.ArgumentParser(description="Lemon Squeezy Release Packager")
    parser.add_argument("--store-id", help="Lemon Squeezy Store ID", default=os.getenv("LEMON_STORE_ID"))
    parser.add_argument("--product-id", help="Lemon Squeezy Product ID", default=os.getenv("LEMON_PRODUCT_ID"))
    parser.add_argument("--out", help="Output zip path", default=str(OUTPUT_ZIP))
    args = parser.parse_args()

    build_release_zip(
        output_path=Path(args.out),
        store_id=args.store_id,
        product_id=args.product_id,
    )


if __name__ == "__main__":
    main()
