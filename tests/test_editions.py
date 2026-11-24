"""Tests for the single hosted BlockHost platform configuration."""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import alembic.command
import alembic.config
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from blockhost_backend.database.db import get_db
from blockhost_backend.main import app
from blockhost_backend.services.startup import _bootstrap_admin_from_env

client = TestClient(app)


def test_hosted_configuration_allows_public_registration():
    from blockhost_backend.edition import EDITION, MAX_NODES, REGISTRATION_ENABLED

    assert EDITION == "hosted"
    assert MAX_NODES is None
    assert REGISTRATION_ENABLED is True


def test_hosted_platform_allows_unlimited_nodes():
    mock_session = MagicMock()
    mock_session.scalar.return_value = 10
    mock_session.execute.return_value.scalars.return_value.first.return_value = None

    def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with patch("blockhost_backend.edition.MAX_NODES", None), \
             patch("blockhost_backend.edition.EDITION", "hosted"), \
             patch("blockhost_backend.api.nodes._verify_admin_or_internal", return_value=None):
            resp = client.post(
                "/api/v1/nodes/provision-token",
                json={"node_name": "node-11", "node_type": "SHARED_POOL"},
                headers={"Authorization": "Bearer internal_token"},
            )
            assert resp.status_code == 200
            assert resp.json()["token"].startswith("bh_node_")
    finally:
        app.dependency_overrides.clear()


def test_admin_bootstrap_creates_owner_account():
    mock_session = MagicMock()
    mock_session.scalar.side_effect = [0, None]

    with patch.dict("os.environ", {"ADMIN_EMAIL": "owner@blockhost.dev", "ADMIN_PASSWORD": "SecretOwnerPassword123!"}):
        _bootstrap_admin_from_env(mock_session)

    mock_session.add.assert_called_once()
    added_user = mock_session.add.call_args[0][0]
    assert added_user.email == "owner@blockhost.dev"
    assert added_user.is_admin is True
    assert added_user.auth_hash is not None
    mock_session.commit.assert_called()


def _get_test_postgres_engine():
    """Use TEST_DATABASE_URL/DATABASE_URL or start the local test Postgres container."""
    candidate_urls = [
        os.getenv("TEST_DATABASE_URL"),
        "postgresql+psycopg://postgres:test@127.0.0.1:5433/test",
        os.getenv("DATABASE_URL"),
    ]
    for url in candidate_urls:
        if not url:
            continue
        try:
            eng = create_engine(url)
            with eng.connect() as conn:
                conn.execute(sa.text("SELECT 1"))
            return eng
        except Exception:
            continue

    try:
        subprocess.run(
            [
                "docker", "run", "-d", "--name", "test-postgres-migration",
                "-e", "POSTGRES_PASSWORD=test", "-e", "POSTGRES_DB=test",
                "-p", "5433:5432", "postgres:16-alpine",
            ],
            check=True,
            capture_output=True,
        )
        import time
        time.sleep(2)
        eng = create_engine("postgresql+psycopg://postgres:test@127.0.0.1:5433/test")
        with eng.connect() as conn:
            conn.execute(sa.text("SELECT 1"))
        return eng
    except Exception as exc:
        pytest.skip(f"PostgreSQL test database not available: {exc}")


def test_alembic_migrations_match_hosted_schema():
    """Fresh migrations match ORM schema and reconcile legacy wallet data."""
    engine = _get_test_postgres_engine()
    with engine.connect() as conn:
        conn.execute(sa.text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        conn.commit()

    raw_db_url = engine.url.render_as_string(hide_password=False)
    alembic_cfg = alembic.config.Config(str(ROOT_DIR / "alembic.ini"))
    with patch.dict(os.environ, {"DATABASE_URL": raw_db_url}):
        alembic.command.upgrade(alembic_cfg, "ea1b2c3d4e5f")
        user_id = uuid.uuid4()
        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO users (id, is_admin, email, auth_hash, nickname, referrer_code, "
                    "blockcoin_balance, auth_provider, created_at, updated_at) "
                    "VALUES (:id, false, :email, 'hash', 'Wallet Test', :ref, 15, 'local', :now, :now)"
                ),
                {"id": user_id, "email": f"migration-{user_id}@example.test", "ref": user_id.hex[:16], "now": now},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO blockcoin_ledger (id, user_id, amount, reason, metadata, created_at) "
                    "VALUES (:id, :user_id, 10, CAST('purchase' AS blockcoinreason), :metadata, :now)"
                ),
                {"id": uuid.uuid4(), "user_id": user_id, "metadata": '{"pack":"starter"}', "now": now},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO blockcoin_ledger (id, user_id, amount, reason, metadata, created_at) "
                    "VALUES (:id, :user_id, 2, CAST('daily_task' AS blockcoinreason), NULL, :now)"
                ),
                {"id": uuid.uuid4(), "user_id": user_id, "now": now},
            )
        alembic.command.upgrade(alembic_cfg, "head")

    with engine.connect() as conn:
        wallet_balance = conn.execute(
            sa.text("SELECT blockcoin_balance FROM users WHERE id=:id"), {"id": user_id}
        ).scalar_one()
        ledger_balance = conn.execute(
            sa.text("SELECT SUM(amount_credits) FROM credit_ledger_entries WHERE user_id=:id"),
            {"id": user_id},
        ).scalar_one()
        imported_pack = conn.execute(
            sa.text("SELECT amount FROM blockcoin_ledger WHERE user_id=:id AND reason='purchase'"),
            {"id": user_id},
        ).scalar_one()
    assert wallet_balance == 1_500  # preserve the old $15 wallet value as cents
    assert ledger_balance == wallet_balance
    assert imported_pack == 1_000  # $10 purchase pack keeps its historical face value

    inspector = inspect(engine)
    migrated_tables = set(inspector.get_table_names())
    from blockhost_backend.database.schema import Base

    expected_tables = set(Base.metadata.tables.keys())
    assert expected_tables <= migrated_tables, f"Migration missing tables: {expected_tables - migrated_tables}"

    missing_cols = {}
    for table_name in expected_tables:
        model_cols = {column.name for column in Base.metadata.tables[table_name].columns}
        db_cols = {column["name"] for column in inspector.get_columns(table_name)}
        if diff := model_cols - db_cols:
            missing_cols[table_name] = diff

    assert not missing_cols, f"Migration missing columns: {missing_cols}"
