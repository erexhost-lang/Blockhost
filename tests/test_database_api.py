from datetime import datetime, timezone
from types import SimpleNamespace
import uuid
from unittest.mock import MagicMock

import pytest

from blockhost_backend.api.databases import DatabaseOut, _build_connection_url
from blockhost_backend.database.schema import DatabaseEngine, DeploymentState
from blockhost_backend.runtime.docker_runtime import DockerRuntime


def test_database_response_does_not_expose_credentials():
    now = datetime.now(timezone.utc)
    instance = SimpleNamespace(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        name="test-db",
        engine=DatabaseEngine.postgresql,
        version="16",
        internal_hostname="db-test.internal",
        internal_port=5432,
        db_name="test_db",
        db_username="test_db",
        db_password="encrypted-at-rest",
        ram_limit_mb=512,
        cpu_limit=0.5,
        storage_limit_mb=1024,
        state=DeploymentState.created,
        created_at=now,
        updated_at=now,
    )

    result = DatabaseOut.model_validate(instance).model_dump()

    assert str(result["id"]) == str(instance.id)
    assert "db_password" not in result
    assert "connection_url" not in result


def test_database_container_gets_only_initialization_capabilities():
    client = MagicMock()
    client.info.return_value = {"SwapLimit": False}
    container = MagicMock()
    container.status = "exited"
    container.attrs = {"NetworkSettings": {"Ports": {}}}
    container.logs.return_value = b"simulated startup failure"
    client.containers.run.return_value = container
    runtime = DockerRuntime(client=client)

    with pytest.raises(RuntimeError, match="simulated startup failure"):
        runtime.start_deployment(
            deployment_id=str(uuid.uuid4()),
            docker_image="postgres:16",
            internal_port=5432,
            ram_limit_mb=512,
            cpu_limit=0.5,
            is_database=True,
        )

    run_kwargs = client.containers.run.call_args.kwargs
    assert run_kwargs["cap_drop"] == ["ALL"]
    assert set(run_kwargs["cap_add"]) == {"CHOWN", "DAC_OVERRIDE", "FOWNER", "SETGID", "SETUID"}
    assert "user" not in run_kwargs
    assert run_kwargs["restart_policy"] == {"Name": "on-failure", "MaximumRetryCount": 5}
    assert run_kwargs["healthcheck"]["test"] == [
        "CMD-SHELL",
        'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
    ]


def test_database_network_alias_is_passed_in_sdk_expected_shape(monkeypatch):
    monkeypatch.setattr("blockhost_backend.runtime.docker_runtime.time.sleep", lambda _seconds: None)
    client = MagicMock()
    client.info.return_value = {"SwapLimit": False}
    endpoint = {"Aliases": ["db-example.internal"]}
    client.api.create_endpoint_config.return_value = endpoint
    client.networks.get.return_value = MagicMock()
    container = MagicMock()
    container.status = "running"
    container.attrs = {
        "NetworkSettings": {"Ports": {"5432/tcp": []}},
        "State": {"Health": {"Status": "healthy"}},
    }
    client.containers.run.return_value = container

    runtime = DockerRuntime(client=client)
    runtime.start_deployment(
        deployment_id=str(uuid.uuid4()),
        docker_image="postgres:16",
        internal_port=5432,
        project_id="project-1",
        network_aliases=["db-example.internal"],
        is_database=True,
    )

    networking_config = client.containers.run.call_args.kwargs["networking_config"]
    assert networking_config == {"blockhost-net-project-1": endpoint}
    client.api.create_networking_config.assert_not_called()


def test_database_restart_restarts_existing_container_in_place():
    container = MagicMock()
    container.id = "existing-container"
    container.name = "existing-postgres"
    container.status = "running"
    container.attrs = {"State": {"Health": {"Status": "healthy"}}}
    client = MagicMock()
    client.containers.list.return_value = [container]
    runtime = DockerRuntime(client=client)

    result = runtime.restart_deployment("db-id")

    container.restart.assert_called_once_with(timeout=20)
    client.containers.run.assert_not_called()
    assert result["container_id"] == "existing-container"


def test_build_connection_url_formats_redis_and_sql_correctly():
    redis_url = _build_connection_url(
        engine=DatabaseEngine.redis,
        username="test-redish",
        password="secretpassword",
        hostname="db-08dff586.internal",
        port=6379,
        db_name="test_redish_db",
    )
    assert redis_url == "redis://default:secretpassword@db-08dff586.internal:6379/0"

    pg_url = _build_connection_url(
        engine=DatabaseEngine.postgresql,
        username="myuser",
        password="mypassword",
        hostname="db-postgres.internal",
        port=5432,
        db_name="mydb",
    )
    assert pg_url == "postgresql://myuser:mypassword@db-postgres.internal:5432/mydb"

    escaped_url = _build_connection_url(
        engine=DatabaseEngine.postgresql,
        username="owner@team",
        password="p@ss:word/with?symbols",
        hostname="db-postgres.internal",
        port=5432,
        db_name="app data",
    )
    assert escaped_url == (
        "postgresql://owner%40team:p%40ss%3Aword%2Fwith%3Fsymbols@"
        "db-postgres.internal:5432/app%20data"
    )

