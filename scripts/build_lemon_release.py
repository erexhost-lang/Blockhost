#!/usr/bin/env python3
"""Lemon Squeezy Commercial Release Packager.

Packages the BlockHost Pro Self-Hosted Kit into a clean, commercial ZIP archive:
/home/seems/blockhost/dist/blockhost-pro-kit-v1.0.zip

Excludes VCS, local development environments, tests, cache directories, and local secrets.
"""

from __future__ import annotations

import hashlib
import os
import sys
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist"
OUTPUT_ZIP = DIST_DIR / "blockhost-pro-kit-v1.0.zip"
STUDIO_DIR = Path("/home/seems/trivia/blockhost-studio")

EXCLUDE_PATTERNS = {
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
    "database",
    "node_modules",
    ".next",
    ".dart_tool",
    "workspaces",
    ".zcode",
}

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
}

EXCLUDE_EXACT_FILES = {
    ".env",
    ".env.local",
    ".license_cache.json",
    "license_cache.json",
}


def should_exclude(path: Path) -> bool:
    """Checks whether a given file or directory should be omitted from the release bundle."""
    # Check parts against pattern exclusions
    for part in path.parts:
        if part in EXCLUDE_PATTERNS:
            return True
        if part.startswith(".env"):
            return True

    if path.name in EXCLUDE_EXACT_FILES:
        return True

    if path.suffix in EXCLUDE_EXTENSIONS:
        return True

    return False


def build_release_zip(output_path: Path = OUTPUT_ZIP) -> tuple[Path, int, int, str]:
    """Builds the release ZIP file and returns (path, file_count, size_bytes, sha256)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Temporary removal of existing zip
    if output_path.exists():
        output_path.unlink()

    file_count = 0
    total_uncompressed_bytes = 0

    print("=================================================================")
    print(" 📦 Building BlockHost Pro Self-Hosted Kit for Lemon Squeezy")
    print(f" Source Root: {ROOT_DIR}")
    print(f" Target Zip : {output_path}")
    print("=================================================================")

    with zipfile.ZipFile(output_path, mode="w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zipf:
        # 1. Package BlockHost backend & root essentials
        for root, dirs, files in os.walk(ROOT_DIR):
            root_path = Path(root)
            
            # Prune directories in place
            dirs[:] = [d for d in dirs if not should_exclude(root_path / d)]

            for file in sorted(files):
                file_path = root_path / file
                if should_exclude(file_path):
                    continue

                rel_path = file_path.relative_to(ROOT_DIR)
                arcname = Path("blockhost-pro-kit") / rel_path

                zipf.write(file_path, arcname=str(arcname))
                file_count += 1
                total_uncompressed_bytes += file_path.stat().st_size

        # 2. Package BlockHost Studio (if present on machine)
        if STUDIO_DIR.is_dir():
            print(f" Bundling BlockHost Studio from: {STUDIO_DIR}")
            for root, dirs, files in os.walk(STUDIO_DIR):
                root_path = Path(root)
                dirs[:] = [d for d in dirs if not should_exclude(root_path / d)]

                for file in sorted(files):
                    file_path = root_path / file
                    if should_exclude(file_path):
                        continue

                    rel_path = file_path.relative_to(STUDIO_DIR)
                    arcname = Path("blockhost-pro-kit") / "studio" / rel_path

                    zipf.write(file_path, arcname=str(arcname))
                    file_count += 1
                    total_uncompressed_bytes += file_path.stat().st_size

    # Compute sha256 of resulting zip
    hasher = hashlib.sha256()
    with open(output_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    zip_sha256 = hasher.hexdigest()
    zip_size_bytes = output_path.stat().st_size

    print("\n✅ Commercial Release Archive Created Successfully!")
    print(f" Total files bundled  : {file_count}")
    print(f" Raw content size     : {total_uncompressed_bytes / (1024*1024):.2f} MB")
    print(f" Compressed ZIP size  : {zip_size_bytes / (1024*1024):.2f} MB")
    print(f" SHA-256 Checksum     : {zip_sha256}")
    print(f" Destination          : {output_path}")

    return output_path, file_count, zip_size_bytes, zip_sha256


if __name__ == "__main__":
    build_release_zip()
