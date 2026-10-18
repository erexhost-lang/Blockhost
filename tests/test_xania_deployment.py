"""Unit tests for Xania framework integration in Blockhost."""
from pathlib import Path
import tempfile
from unittest.mock import MagicMock

from blockhost_backend.database.schema import DeploymentKind
from blockhost_backend.api.deployments import CreateDeploymentRequest
from blockhost_backend.runtime.docker_runtime import DockerRuntime


def test_xania_deployment_kind_enum():
    assert DeploymentKind.xania.value == "xania"


def test_create_deployment_request_with_xania():
    req = CreateDeploymentRequest(
        name="my-xania-app",
        deployment_kind=DeploymentKind.xania,
        docker_image="python:3.12-slim",
        ram_limit_mb=512,
        cpu_limit=1.0,
    )
    assert req.deployment_kind == DeploymentKind.xania
    assert req.name == "my-xania-app"


def test_xania_generated_dockerfile():
    runtime = DockerRuntime(client=MagicMock())
    with tempfile.TemporaryDirectory() as tmp_dir:
        build_dir = Path(tmp_dir)
        runtime._write_generated_dockerfile(
            build_dir=build_dir,
            deployment_kind="xania",
            internal_port=8000,
            install_command="pip install --no-cache-dir xania uvicorn",
            build_command=None,
            start_command="uvicorn main:app --host 0.0.0.0 --port 8000",
            output_directory=None,
            runtime_version="3.12",
        )
        dockerfile = build_dir / "Dockerfile"
        assert dockerfile.exists()
        content = dockerfile.read_text(encoding="utf-8")
        assert "FROM python:3.12-slim" in content
        assert "WORKDIR /app" in content
        assert "pip install --no-cache-dir xania uvicorn" in content
        assert "EXPOSE 8000" in content
        assert "uvicorn main:app" in content
