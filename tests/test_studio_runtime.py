import sqlite3
import uuid

from blockhost_agent import agent
from blockhost_backend.runtime.docker_runtime import DockerRuntime


def test_studio_runtime_generates_node_sqlite_server(tmp_path):
    runtime = DockerRuntime(client=object())
    runtime._write_generated_dockerfile(
        tmp_path,
        deployment_kind="studio_web",
        internal_port=8000,
        install_command=None,
        build_command=None,
        start_command=None,
        output_directory="dist",
        runtime_version="20",
    )
    dockerfile = (tmp_path / "Dockerfile").read_text()
    server = (tmp_path / "blockhost-studio-server.mjs").read_text()
    assert "better-sqlite3" in dockerfile
    assert "BLOCKHOST_SQLITE_PATH=/data/db.sqlite3" in dockerfile
    assert "server/routes" in server
    assert "express.static(\"dist\")" in server


def test_agent_studio_sqlite_endpoints_are_scoped_to_deployment_dir(monkeypatch, tmp_path):
    deployment_id = str(uuid.uuid4())
    monkeypatch.setattr(agent, "DEPLOYMENTS_ROOT_DIR", tmp_path)
    dep_dir = tmp_path / deployment_id
    dep_dir.mkdir()
    db_file = dep_dir / "db.sqlite3"
    with sqlite3.connect(db_file) as conn:
        conn.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT)")
        conn.execute("INSERT INTO notes(body) VALUES ('hello')")

    assert agent.studio_sqlite_info(deployment_id, "agent-token")["table_count"] == 1
    rows = agent.studio_sqlite_table_data(deployment_id, "notes", _token="agent-token")
    assert rows["rows"] == [{"id": 1, "body": "hello"}]
    result = agent.studio_sqlite_query(deployment_id, {"query": "UPDATE notes SET body='updated'"}, "agent-token")
    assert result["type"] == "mutation"

    try:
        agent.studio_sqlite_query(deployment_id, {"query": "ATTACH DATABASE ':memory:' AS other"}, "agent-token")
    except Exception as exc:
        assert "query failed" in str(exc.detail).lower()
    else:
        raise AssertionError("SQLite ATTACH must be denied")

    outside = tmp_path / "should-not-be-created.sqlite3"
    try:
        agent.studio_sqlite_query(deployment_id, {"query": f"VACUUM INTO '{outside}'"}, "agent-token")
    except Exception as exc:
        assert "query failed" in str(exc.detail).lower()
    else:
        raise AssertionError("VACUUM INTO must not write outside the app volume")
    assert not outside.exists()


def test_agent_rejects_sqlite_symlink_escape(monkeypatch, tmp_path):
    deployment_id = str(uuid.uuid4())
    monkeypatch.setattr(agent, "DEPLOYMENTS_ROOT_DIR", tmp_path)
    dep_dir = tmp_path / deployment_id
    dep_dir.mkdir()
    outside = tmp_path / "outside.sqlite3"
    outside.touch()
    (dep_dir / "db.sqlite3").symlink_to(outside)
    try:
        agent.studio_sqlite_info(deployment_id, "agent-token")
    except Exception as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("SQLite database symlinks must be rejected")


def test_agent_rejects_malformed_customer_ssh_key():
    from fastapi import HTTPException
    try:
        agent.update_customer_ssh_key({"public_key": "not-an-ssh-key"}, "agent-token")
    except HTTPException as exc:
        assert exc.status_code == 400
    else:
        raise AssertionError("Malformed SSH keys must be rejected")
