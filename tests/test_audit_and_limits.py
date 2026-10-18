"""Sprint 1-2: audit trail, failed-jobs DLQ routes, admin bootstrap, rate-limit deps."""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from blockhost_backend.main import app

client = TestClient(app)


def _audit_db():
    from blockhost_backend.database.db import get_db

    session = MagicMock(spec=Session)

    def override():
        yield session

    app.dependency_overrides[get_db] = override
    try:
        yield session
    finally:
        app.dependency_overrides.clear()


def _admin_db(admin_user):
    from blockhost_backend.api.deps import get_admin_user
    from blockhost_backend.database.db import get_db

    session = MagicMock(spec=Session)

    def override():
        yield session

    app.dependency_overrides[get_db] = override
    app.dependency_overrides[get_admin_user] = lambda: admin_user
    try:
        yield session
    finally:
        app.dependency_overrides.clear()


def _admin():
    from blockhost_backend.database.schema import User

    user = MagicMock(spec=User)
    user.id = uuid.uuid4()
    user.email = "admin@blockhost.test"
    user.is_admin = True
    return user


def test_record_audit_adds_row_with_actor():
    from blockhost_backend.services.audit import record_audit

    db = MagicMock()
    admin = _admin()
    record_audit(db, actor=admin, action="node.approve", resource_type="node",
                 resource_id="abc-123", meta={"x": 1}, request=None)
    row = db.add.call_args[0][0]
    assert row.action == "node.approve"
    assert row.resource_id == "abc-123"
    assert row.actor_email == "admin@blockhost.test"
    assert row.meta == {"x": 1}


def test_record_audit_never_raises():
    from blockhost_backend.services.audit import record_audit

    db = MagicMock()
    db.add.side_effect = RuntimeError("boom")
    # must not raise
    record_audit(db, actor=None, action="x", resource_type="y")


def test_failed_jobs_list_and_requeue():
    from blockhost_backend.database.schema import FailedJob

    admin = _admin()
    job = MagicMock(spec=FailedJob)
    job.id = uuid.uuid4()
    job.task = "blockhost_backend.worker.tasks.provision_resource"
    job.task_id = "celery-1"
    job.args_json = {"args": ["app_deployment", "xyz"], "kwargs": {}}
    job.error = "boom"
    from datetime import datetime, timezone

    job.failed_at = datetime.now(timezone.utc)

    db_gen = _admin_db(admin)
    db = next(db_gen)
    try:
        db.execute.return_value.scalars.return_value.all.return_value = [job]
        db.get.return_value = job

        resp = client.get("/api/admin/failed-jobs")
        assert resp.status_code == 200, resp.text
        assert resp.json()[0]["task"].endswith("provision_resource")

        with patch("blockhost_backend.services.agent_client.dispatch_task") as mock_dispatch:
            resp = client.post(f"/api/admin/failed-jobs/{job.id}/requeue")
        assert resp.status_code == 200, resp.text
        mock_dispatch.assert_called_once_with(
            "blockhost_backend.worker.tasks.provision_resource", "app_deployment", "xyz"
        )
        db.delete.assert_called_once_with(job)
    finally:
        db_gen.close()  # clear overrides so later tests hit real auth


def test_admin_endpoints_enforce_admin():
    resp = client.get("/api/admin/failed-jobs")
    assert resp.status_code in (401, 403)


def test_admin_bootstrap_promotes_matching_email():
    import tempfile

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from blockhost_backend.database.schema import Base, User

    with tempfile.TemporaryDirectory() as tmp:
        engine = create_engine(f"sqlite:///{tmp}/t.db")
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)

        with Session() as db:
            db.add(User(email="boss@blockhost.test", auth_hash="x", nickname="boss", referrer_code="r1"))
            db.commit()

        with patch.dict("os.environ", {"ADMIN_EMAIL": "boss@blockhost.test"}):
            from blockhost_backend.services.startup import _bootstrap_admin_from_env

            with Session() as db:
                _bootstrap_admin_from_env(db)

        with Session() as db:
            user = db.scalars(select(User)).first()
            assert user.is_admin is True


def test_admin_bootstrap_noop_when_admin_exists():
    import tempfile

    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import sessionmaker

    from blockhost_backend.database.schema import Base, User

    with tempfile.TemporaryDirectory() as tmp:
        engine = create_engine(f"sqlite:///{tmp}/t.db")
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)

        with Session() as db:
            db.add(User(email="a@x.test", auth_hash="x", nickname="a", referrer_code="r2", is_admin=True))
            db.add(User(email="boss@blockhost.test", auth_hash="x", nickname="boss", referrer_code="r1"))
            db.commit()

        with patch.dict("os.environ", {"ADMIN_EMAIL": "boss@blockhost.test"}):
            from blockhost_backend.services.startup import _bootstrap_admin_from_env

            with Session() as db:
                _bootstrap_admin_from_env(db)

        with Session() as db:
            users = {u.email: u.is_admin for u in db.scalars(select(User)).all()}
        assert users["boss@blockhost.test"] is False  # untouched — an admin already exists
