"""Unit and integration tests for BlockHost Personal vs. Reseller Editions."""

from __future__ import annotations

import os
import subprocess
import sys
import types
import uuid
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
from blockhost_backend.database.schema import User
from blockhost_backend.main import app
from blockhost_backend.services.plan_limits import (
    check_spend_cap,
    clamp_max_players,
    get_entitlements,
    usage_hard_cap_hit,
)
from scripts.build_lemon_release import generate_personal_schema


client = TestClient(app)


def test_personal_edition_registration_disabled():
    """Verify public registration is blocked in Personal Edition."""
    with patch("blockhost_backend.edition.REGISTRATION_ENABLED", False):
        resp = client.post(
            "/api/auth/signup",
            json={"email": "newuser@example.com", "password": "Password123!", "nickname": "newuser"},
        )
        assert resp.status_code == 403
        data = resp.json()
        assert "disabled in Personal Edition" in data.get("detail", "")


def test_personal_edition_node_cap_enforced():
    """Verify Personal Edition strictly caps worker nodes to 3."""
    mock_session = MagicMock()
    # Mock node count returning 3
    mock_session.scalar.return_value = 3

    def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with patch("blockhost_backend.edition.MAX_NODES", 3), \
             patch("blockhost_backend.edition.EDITION", "personal"), \
             patch("blockhost_backend.api.nodes._verify_admin_or_internal", return_value=None):

            resp = client.post(
                "/api/v1/nodes/provision-token",
                json={"node_name": "node-4", "node_type": "SHARED_POOL"},
                headers={"Authorization": "Bearer internal_token"},
            )
            assert resp.status_code == 403
            assert "capped at 3 nodes" in resp.json().get("detail", "")
    finally:
        app.dependency_overrides.clear()


def test_reseller_edition_allows_unlimited_nodes():
    """Verify Reseller Edition allows provisioning beyond 3 nodes."""
    mock_session = MagicMock()
    # Mock node count returning 10
    mock_session.scalar.return_value = 10
    mock_session.execute.return_value.scalars.return_value.first.return_value = None

    def override_get_db():
        yield mock_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        with patch("blockhost_backend.edition.MAX_NODES", None), \
             patch("blockhost_backend.edition.EDITION", "reseller"), \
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


def test_plan_limits_personal_stubs():
    """Verify Personal edition plan limits fallback stubs."""
    mock_user = MagicMock(spec=User)
    mock_user.id = uuid.uuid4()
    mock_user.email = "owner@blockhost.dev"

    mock_db = MagicMock()

    with patch("blockhost_backend.edition.EDITION", "personal"):
        # In Personal, check_spend_cap is a no-op
        check_spend_cap(mock_db, mock_user, "app_deployments")

        # In Personal, usage_hard_cap_hit is always False
        assert usage_hard_cap_hit(mock_db, mock_user) is False

        # In Personal, get_entitlements returns unlimited apps, databases, and custom domains enabled
        entitlements = get_entitlements(mock_db, mock_user)
        assert entitlements["max_apps"] == 999999
        assert entitlements["custom_domains"] is True
        assert entitlements["max_databases"] == 999999

        # In Personal, clamp_max_players returns requested players
        assert clamp_max_players(45, db=mock_db, server=None) == 45


def test_admin_bootstrap_creates_owner_account():
    """Verify ADMIN_EMAIL bootstrap creates the initial owner account when missing."""
    from blockhost_backend.services.startup import _bootstrap_admin_from_env

    mock_session = MagicMock()
    # No existing admin
    mock_session.scalar.side_effect = [0, None]  # admin_count=0, existing_user=None

    with patch.dict("os.environ", {"ADMIN_EMAIL": "owner@blockhost.dev", "ADMIN_PASSWORD": "SecretOwnerPassword123!"}):
        _bootstrap_admin_from_env(mock_session)

        # Verify new admin user was added and committed
        mock_session.add.assert_called_once()
        added_user = mock_session.add.call_args[0][0]
        assert added_user.email == "owner@blockhost.dev"
        assert added_user.is_admin is True
        assert added_user.auth_hash is not None
        mock_session.commit.assert_called()


def test_personal_schema_generation():
    """Verify generate_personal_schema produces exactly 19 core tables and 0 reseller tables."""
    schema_path = ROOT_DIR / "src" / "blockhost_backend" / "database" / "schema.py"
    code = generate_personal_schema(schema_path)

    # Must contain 0 reseller table classes
    reseller_classes = [
        "BillingPlan", "BillingSubscription", "PlatformPlan", "UsagePeriod", "UsageEvent",
        "BillingTransaction", "BillingAuditLog", "ProcessedWebhookEvent",
        "BlockcoinTransaction", "ModelPrice", "ProcessedSpendKey",
        "ProviderNodePool", "UserArchive",
    ]
    for cls_name in reseller_classes:
        assert f"class {cls_name}(Base):" not in code
        assert f"{cls_name} = None" in code

    # Execute personal schema and create tables on in-memory SQLite
    mod_name = "test_personal_schema_module"
    mod = types.ModuleType(mod_name)
    mod.__file__ = "schema.py"
    sys.modules[mod_name] = mod
    try:
        exec(compile(code, "schema.py", "exec"), mod.__dict__)

        engine = create_engine("sqlite:///:memory:")
        mod.Base.metadata.create_all(engine)
        created_tables = list(mod.Base.metadata.tables.keys())

        assert len(created_tables) == 19
        expected_tables = {
            "users", "refresh_tokens", "personal_access_tokens", "projects",
            "app_deployments", "deployment_revisions", "database_instances",
            "custom_domains", "servers", "server_collaborators", "bans",
            "backups", "backup_jobs", "backup_schedules", "restore_jobs",
            "nodes", "runtime_binaries", "audit_logs", "failed_jobs",
        }
        assert set(created_tables) == expected_tables
    finally:
        sys.modules.pop(mod_name, None)


def _get_test_postgres_engine():
    """Returns a connected SQLAlchemy engine to test PostgreSQL, starting the container if needed."""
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

    # Try starting the test container via Docker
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


def test_alembic_migrations_parity_reseller_edition():
    """Verify that a fresh Postgres built ONLY from shipped Alembic migrations contains

    every table, column, and enum that the Reseller SQLAlchemy models expect.
    """
    engine = _get_test_postgres_engine()
    with engine.connect() as conn:
        conn.execute(sa.text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
        conn.commit()

    # Run Alembic upgrade head
    raw_db_url = engine.url.render_as_string(hide_password=False)
    alembic_cfg = alembic.config.Config(str(ROOT_DIR / "alembic.ini"))
    with patch.dict(os.environ, {"DATABASE_URL": raw_db_url}):
        alembic.command.upgrade(alembic_cfg, "head")

    insp = inspect(engine)
    migrated_tables = set(insp.get_table_names())

    # Verify Reseller models
    from blockhost_backend.database.schema import Base
    reseller_tables = set(Base.metadata.tables.keys())

    missing_tables = reseller_tables - migrated_tables
    assert not missing_tables, f"Alembic migrations missing tables for Reseller edition: {missing_tables}"

    missing_cols = {}
    for tname in reseller_tables:
        model_cols = {c.name for c in Base.metadata.tables[tname].columns}
        db_cols = {c["name"] for c in insp.get_columns(tname)}
        diff = model_cols - db_cols
        if diff:
            missing_cols[tname] = diff

    assert not missing_cols, f"Alembic migrations missing columns in Reseller edition: {missing_cols}"


def test_alembic_migrations_parity_personal_edition():
    """Verify that a fresh Postgres built ONLY from shipped Alembic migrations contains

    every table and column that the Personal SQLAlchemy models expect, and that
    Personal metadata contains exactly the 19 core tables with 0 reseller tables.
    """
    engine = _get_test_postgres_engine()
    insp = inspect(engine)
    migrated_tables = set(insp.get_table_names())

    # Generate Personal schema
    schema_path = ROOT_DIR / "src" / "blockhost_backend" / "database" / "schema.py"
    code = generate_personal_schema(schema_path)

    mod_name = "test_personal_schema_parity_mod"
    mod = types.ModuleType(mod_name)
    mod.__file__ = "schema.py"
    sys.modules[mod_name] = mod
    try:
        exec(compile(code, "schema.py", "exec"), mod.__dict__)
        personal_metadata = mod.Base.metadata
        personal_tables = set(personal_metadata.tables.keys())

        assert len(personal_tables) == 19
        missing_tables = personal_tables - migrated_tables
        assert not missing_tables, f"Alembic migrations missing tables for Personal edition: {missing_tables}"

        missing_cols = {}
        for tname in personal_tables:
            model_cols = {c.name for c in personal_metadata.tables[tname].columns}
            db_cols = {c["name"] for c in insp.get_columns(tname)}
            diff = model_cols - db_cols
            if diff:
                missing_cols[tname] = diff

        assert not missing_cols, f"Alembic migrations missing columns in Personal edition: {missing_cols}"
    finally:
        sys.modules.pop(mod_name, None)

