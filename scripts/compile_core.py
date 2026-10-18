"""Cython compilation script for BlockHost Pro Commercial Release.

Compiles core proprietary orchestration modules into binary C-extensions (.so).
"""

from setuptools import Extension, setup
from Cython.Build import cythonize

ext_modules = [
    Extension(
        "blockhost_backend.api.deployments",
        ["src/blockhost_backend/api/deployments.py"],
    ),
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
    Extension(
        "blockhost_backend.services.license_guard",
        ["src/blockhost_backend/services/license_guard.py"],
    ),
]

setup(
    name="blockhost-pro-core",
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
