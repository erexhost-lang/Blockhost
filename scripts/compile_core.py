"""Cython compilation script for BlockHost Commercial Releases (Personal & Reseller).

Compiles core proprietary orchestration modules into binary C-extensions (.so).
"""

from __future__ import annotations

import os
import sys
from setuptools import Extension, setup
from Cython.Build import cythonize

edition = os.environ.get("BUILD_EDITION", "reseller").strip().lower()
args_to_clean = []
for idx, arg in enumerate(sys.argv):
    if arg.startswith("--edition="):
        edition = arg.split("=", 1)[1].strip().lower()
        args_to_clean.append(idx)
    elif arg == "--edition" and idx + 1 < len(sys.argv):
        edition = sys.argv[idx + 1].strip().lower()
        args_to_clean.extend([idx, idx + 1])

for idx in sorted(set(args_to_clean), reverse=True):
    sys.argv.pop(idx)

common_extensions = [
    Extension(
        "blockhost_backend.edition",
        ["src/blockhost_backend/edition.py"],
    ),
    Extension(
        "blockhost_backend.api.deployments",
        ["src/blockhost_backend/api/deployments.py"],
    ),
    Extension(
        "blockhost_backend.services.license_guard",
        ["src/blockhost_backend/services/license_guard.py"],
    ),
]

reseller_extensions = [
    Extension(
        "blockhost_backend.services.node_migrator",
        ["src/blockhost_backend/services/node_migrator.py"],
    ),
    Extension(
        "blockhost_backend.orchestrator.billing_lifecycle",
        ["src/blockhost_backend/orchestrator/billing_lifecycle.py"],
    ),
    Extension(
        "blockhost_agent.evacuator",
        ["src/blockhost_agent/evacuator.py"],
    ),
]

ext_modules = list(common_extensions)
if edition == "reseller":
    ext_modules.extend(reseller_extensions)

setup(
    name="blockhost-core",
    package_dir={"": "src"},
    ext_modules=cythonize(
        ext_modules,
        compiler_directives={
            "language_level": "3",
            "annotation_typing": False,
            "emit_code_comments": False,
        },
        build_dir="build",
    ),
)
