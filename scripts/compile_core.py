"""Compile internal hosted BlockHost modules into native extensions."""

from __future__ import annotations

import sys
from setuptools import Extension, setup
from Cython.Build import cythonize

# Former edition flags are intentionally rejected; BlockHost now has one
# hosted runtime and no Personal or Reseller binary products.
if any(arg.startswith("--edition") for arg in sys.argv):
    raise SystemExit("Edition-specific builds are retired; compile the hosted runtime only.")

extensions = [
    Extension("blockhost_backend.edition", ["src/blockhost_backend/edition.py"]),
    Extension("blockhost_backend.api.deployments", ["src/blockhost_backend/api/deployments.py"]),
    Extension("blockhost_backend.services.node_migrator", ["src/blockhost_backend/services/node_migrator.py"]),
    Extension("blockhost_backend.orchestrator.billing_lifecycle", ["src/blockhost_backend/orchestrator/billing_lifecycle.py"]),
    Extension("blockhost_agent.evacuator", ["src/blockhost_agent/evacuator.py"]),
]

setup(
    name="blockhost-core",
    package_dir={"": "src"},
    ext_modules=cythonize(
        extensions,
        compiler_directives={
            "language_level": "3",
            "annotation_typing": False,
            "emit_code_comments": False,
        },
        build_dir="build",
    ),
)
