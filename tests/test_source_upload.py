"""Unit tests for the uploaded-source build pipeline (control plane + agent runtime)."""
import io
import tarfile
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import docker
import pytest

from blockhost_backend.api.deployments import CreateDeploymentRequest, _convert_source_zip_to_tar
from blockhost_backend.database.schema import SourceType
from blockhost_backend.runtime.docker_runtime import DockerRuntime


def _make_bundle(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, payload in entries.items():
            data = payload
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def test_upload_request_valid_without_docker_image():
    """Trivia creates upload deployments with no image; the placeholder is assigned server-side."""
    req = CreateDeploymentRequest(
        name="studio-app",
        deployment_kind="xania",
        source_type=SourceType.upload,
        ram_limit_mb=512,
        cpu_limit=0.5,
    )
    assert req.source_type == SourceType.upload
    assert req.docker_image is None


def test_upload_request_accepts_encrypted_env_and_explicit_persistent_storage():
    req = CreateDeploymentRequest(
        name="studio-app",
        source_type=SourceType.upload,
        ram_limit_mb=512,
        cpu_limit=0.5,
        persistent_storage=True,
        storage_limit_mb=128,
        env_vars={"BLOCKHOST_SQLITE_PATH": "/data/db.sqlite3"},
    )
    assert req.persistent_storage is True
    assert req.storage_limit_mb == 128
    assert req.env_vars["BLOCKHOST_SQLITE_PATH"] == "/data/db.sqlite3"

    with pytest.raises(ValueError):
        CreateDeploymentRequest(
            name="bad-env",
            source_type=SourceType.upload,
            ram_limit_mb=512,
            env_vars={"NOT VALID": "secret"},
        )


def test_zip_source_is_converted_and_rejects_path_traversal():
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "source.zip"
        tar_path = Path(tmp) / "source.tar.gz"
        with zipfile.ZipFile(zip_path, "w") as archive:
            archive.writestr("site/index.html", "<h1>hello</h1>")
        _convert_source_zip_to_tar(str(zip_path), str(tar_path))
        with tarfile.open(tar_path, "r:gz") as archive:
            assert archive.extractfile("site/index.html").read() == b"<h1>hello</h1>"

        with zipfile.ZipFile(zip_path, "w") as archive:
            archive.writestr("../escape.txt", "bad")
        try:
            _convert_source_zip_to_tar(str(zip_path), str(tar_path))
        except ValueError as exc:
            assert "unsafe path" in str(exc)
        else:
            raise AssertionError("Unsafe archive path should be rejected")


def test_extract_source_tar_skips_traversal_and_special_members():
    runtime = DockerRuntime(client=MagicMock())
    bundle = _make_bundle(
        {
            "main.py": b"app = 1\n",
            "app/page.py": b"page = 1\n",
            ".xania/web/dist/index.html": b"<html></html>",
            "../evil.txt": b"nope",
            "/absolute.txt": b"nope",
        }
    )
    with tempfile.TemporaryDirectory() as tmp:
        tar_path = Path(tmp) / "source.tar.gz"
        tar_path.write_bytes(bundle)
        dest = Path(tmp) / "out"
        dest.mkdir()
        runtime._extract_source_tar(tar_path, dest)

        assert (dest / "main.py").read_bytes() == b"app = 1\n"
        assert (dest / "app" / "page.py").exists()
        # The compiled Xania SPA must survive extraction for the PaaS runtime.
        assert (dest / ".xania" / "web" / "dist" / "index.html").read_bytes() == b"<html></html>"
        # Traversal and absolute-path members were dropped, not written.
        assert not (dest / "evil.txt").exists()
        assert not (dest.parent / "evil.txt").exists()
        assert not (dest / "absolute.txt").exists()


def test_extract_source_tar_skips_symlink_escapes():
    import tarfile
    runtime = DockerRuntime(client=MagicMock())
    with tempfile.TemporaryDirectory() as tmp:
        tar_path = Path(tmp) / "evil_symlink.tar.gz"
        with tarfile.open(tar_path, mode="w:gz") as tar:
            ti = tarfile.TarInfo(name="link_to_etc")
            ti.type = tarfile.SYMTYPE
            ti.linkname = "../../../etc/passwd"
            tar.addfile(ti)

            ti2 = tarfile.TarInfo(name="abs_symlink")
            ti2.type = tarfile.SYMTYPE
            ti2.linkname = "/etc/shadow"
            tar.addfile(ti2)

            ti3 = tarfile.TarInfo(name="legit.txt")
            data = b"hello"
            ti3.size = len(data)
            tar.addfile(ti3, io.BytesIO(data))

        dest = Path(tmp) / "out"
        dest.mkdir()
        runtime._extract_source_tar(tar_path, dest)
        assert (dest / "legit.txt").exists()
        assert not (dest / "link_to_etc").exists()
        assert not (dest / "abs_symlink").exists()



def test_build_from_upload_extracts_and_builds_with_expected_tag():
    client = MagicMock()
    client.images.build.return_value = (MagicMock(), [])
    runtime = DockerRuntime(client=client)
    bundle = _make_bundle({"main.py": b"app = 1\n", "requirements.txt": b"xania\n"})
    with tempfile.TemporaryDirectory() as tmp:
        tar_path = Path(tmp) / "source.tar.gz"
        tar_path.write_bytes(bundle)
        tag = runtime.build_from_upload(
            tar_path,
            "11111111-2222-3333-4444-555555555555",
            deployment_kind="xania",
            internal_port=8000,
            install_command="pip install --no-cache-dir xania uvicorn",
            start_command="uvicorn main:app --host 0.0.0.0 --port $PORT",
        )
    assert tag == "blockhost-build-11111111-2222-3333-4444-555555555555"
    client.images.build.assert_called_once()


def test_docker_build_in_dir_writes_xania_dockerfile():
    client = MagicMock()
    client.images.build.return_value = (MagicMock(), [])
    runtime = DockerRuntime(client=client)
    with tempfile.TemporaryDirectory() as tmp_dir:
        build_dir = Path(tmp_dir)
        tag = runtime._docker_build_in_dir(
            build_dir,
            "blockhost-build-test",
            deployment_kind="xania",
            internal_port=8000,
            install_command="pip install --no-cache-dir xania uvicorn",
            build_command=None,
            start_command="uvicorn main:app --host 0.0.0.0 --port 8000",
            output_directory=None,
            runtime_version="3.12",
        )
        assert tag == "blockhost-build-test"
        content = (build_dir / "Dockerfile").read_text(encoding="utf-8")
        assert "FROM python:3.12-slim" in content
        assert "pip install --no-cache-dir xania uvicorn" in content
        assert "uvicorn main:app" in content


def test_framework_detection_generates_next_and_fastapi_builds():
    runtime = DockerRuntime(client=MagicMock())
    with tempfile.TemporaryDirectory() as tmp:
        build_dir = Path(tmp)
        (build_dir / "package.json").write_text('{"dependencies":{"next":"14"}}', encoding="utf-8")
        runtime._write_generated_dockerfile(
            build_dir,
            deployment_kind="dockerfile",
            internal_port=3000,
            install_command=None,
            build_command=None,
            start_command=None,
            output_directory=None,
            runtime_version=None,
        )
        assert "FROM node:20-slim" in (build_dir / "Dockerfile").read_text(encoding="utf-8")

    with tempfile.TemporaryDirectory() as tmp:
        build_dir = Path(tmp)
        (build_dir / "requirements.txt").write_text("fastapi\nuvicorn\n", encoding="utf-8")
        runtime._write_generated_dockerfile(
            build_dir,
            deployment_kind="dockerfile",
            internal_port=8000,
            install_command=None,
            build_command=None,
            start_command=None,
            output_directory=None,
            runtime_version=None,
        )
        assert "FROM python:3.12-slim" in (build_dir / "Dockerfile").read_text(encoding="utf-8")


def _start_deployment_with_image(runtime: DockerRuntime, deployment_id: str) -> None:
    """Drive start_deployment past the pull step with a minimal fake docker client."""
    container = MagicMock()
    container.status = "running"
    container.attrs = {"NetworkSettings": {"Ports": {"8000/tcp": [{"HostPort": "31234"}]}}}
    runtime.client.containers.run.return_value = container
    runtime.client.containers.list.return_value = []
    runtime.start_deployment(
        deployment_id=deployment_id,
        docker_image=f"blockhost-build-{deployment_id}",
        internal_port=8000,
    )


def test_start_skips_pull_when_image_exists_locally(monkeypatch):
    monkeypatch.setattr("blockhost_backend.runtime.docker_runtime.time.sleep", lambda s: None)
    runtime = DockerRuntime(client=MagicMock())
    _start_deployment_with_image(runtime, "local-image-dep")
    runtime.client.images.get.assert_called_once()
    runtime.client.images.pull.assert_not_called()


def test_start_pulls_when_image_missing_locally(monkeypatch):
    monkeypatch.setattr("blockhost_backend.runtime.docker_runtime.time.sleep", lambda s: None)
    runtime = DockerRuntime(client=MagicMock())
    runtime.client.images.get.side_effect = docker.errors.ImageNotFound("no such image")
    _start_deployment_with_image(runtime, "registry-image-dep")
    runtime.client.images.pull.assert_called_once()
