import io
import tarfile
import tempfile
from pathlib import Path
from unittest.mock import MagicMock

from blockhost_backend.services.migration_guards import scan_archive_for_schema_changes
from blockhost_backend.runtime.docker_runtime import DockerRuntime


def test_scan_archive_detects_destructive_ddl():
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp:
        tar_path = Path(tmp.name)

    try:
        with tarfile.open(tar_path, mode="w:gz") as tar:
            # 1. Destructive SQL
            sql_data = b"ALTER TABLE users DROP COLUMN phone_number;\n"
            info = tarfile.TarInfo(name="migrations/0002_drop.sql")
            info.size = len(sql_data)
            tar.addfile(info, io.BytesIO(sql_data))

            # 2. Safe Python code
            py_data = b"def index(): return 'ok'\n"
            py_info = tarfile.TarInfo(name="main.py")
            py_info.size = len(py_data)
            tar.addfile(py_info, io.BytesIO(py_data))

        has_destructive, warnings = scan_archive_for_schema_changes(tar_path)
        assert has_destructive is True
        assert any("DROP COLUMN" in w for w in warnings)
    finally:
        tar_path.unlink(missing_ok=True)


def test_scan_archive_ignores_safe_migrations():
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp:
        tar_path = Path(tmp.name)

    try:
        with tarfile.open(tar_path, mode="w:gz") as tar:
            sql_data = b"CREATE TABLE users (id SERIAL PRIMARY KEY, name VARCHAR(100));\n"
            info = tarfile.TarInfo(name="migrations/0001_init.sql")
            info.size = len(sql_data)
            tar.addfile(info, io.BytesIO(sql_data))

        has_destructive, warnings = scan_archive_for_schema_changes(tar_path)
        assert has_destructive is False
        assert warnings == []
    finally:
        tar_path.unlink(missing_ok=True)


def test_docker_runtime_hardening_options():
    mock_client = MagicMock()
    mock_client.info.return_value = {
        "SwapLimit": True,
        "Runtimes": {"runc": {}}
    }
    mock_container = MagicMock()
    mock_container.status = "running"
    mock_container.attrs = {"NetworkSettings": {"Ports": {"8080/tcp": [{"HostPort": "9090"}]}}}
    mock_client.containers.run.return_value = mock_container

    runtime = DockerRuntime(client=mock_client)
    assert runtime._supports_swap() is True
    assert runtime._supports_runsc() is False

    runtime.start_deployment(
        docker_image="test:latest",
        internal_port=8080,
        ram_limit_mb=512,
        cpu_limit=0.5,
        deployment_id="dep-1234",
    )

    call_kwargs = mock_client.containers.run.call_args[1]
    assert call_kwargs["pids_limit"] == 256
    assert call_kwargs["security_opt"] == ["no-new-privileges:true"]
    assert call_kwargs["cap_drop"] == ["ALL"]
    assert "NET_BIND_SERVICE" in call_kwargs["cap_add"]
    assert "CHOWN" in call_kwargs["cap_add"]
    assert call_kwargs["memswap_limit"] == "512m"
