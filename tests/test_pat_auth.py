"""Unit tests for personal access tokens (PATs) and the bearer fallback."""
import uuid
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from blockhost_backend.api.deps import get_current_user
from blockhost_backend.services.pat_service import (
    PAT_PREFIX,
    authenticate_pat,
    generate_pat,
    hash_pat,
)


def _user():
    user = MagicMock()
    user.id = uuid.uuid4()
    user.deleted_at = None
    return user


def _pat_row(user, *, expired=False, revoked=False):
    row = MagicMock()
    row.user_id = user.id
    row.expires_at = datetime(1970, 1, 1, tzinfo=timezone.utc) if expired else None
    row.revoked_at = datetime.now(timezone.utc) if revoked else None
    row.last_used_at = None
    return row


def test_generate_pat_shape():
    raw, prefix, token_hash = generate_pat()
    assert raw.startswith(PAT_PREFIX)
    assert prefix == raw[: len(PAT_PREFIX) + 6]
    assert token_hash == hash_pat(raw)
    assert len(token_hash) == 64


def test_authenticate_pat_resolves_user_and_stamps_last_used():
    user = _user()
    raw, _, token_hash = generate_pat()
    row = _pat_row(user)

    db = MagicMock()
    db.execute.return_value.scalars.return_value.first.return_value = row
    db.get.return_value = user

    result = authenticate_pat(db, raw)
    assert result is user
    assert row.last_used_at is not None


def test_authenticate_pat_rejects_unknown_hash():
    db = MagicMock()
    db.execute.return_value.scalars.return_value.first.return_value = None
    assert authenticate_pat(db, PAT_PREFIX + "unknown-token") is None


def test_authenticate_pat_rejects_non_pat_tokens():
    db = MagicMock()
    assert authenticate_pat(db, "not-a-pat-token") is None
    assert authenticate_pat(db, "eyJhbGciOiJIUzI1NiJ9.jwt.sig") is None


def test_authenticate_pat_rejects_expired():
    user = _user()
    raw, _, _ = generate_pat()
    db = MagicMock()
    db.execute.return_value.scalars.return_value.first.return_value = _pat_row(user, expired=True)
    assert authenticate_pat(db, raw) is None


def test_authenticate_pat_rejects_revoked():
    user = _user()
    raw, _, _ = generate_pat()
    db = MagicMock()
    db.execute.return_value.scalars.return_value.first.return_value = _pat_row(user, revoked=True)
    assert authenticate_pat(db, raw) is None


def _creds(token: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


@patch("blockhost_backend.api.deps.authenticate_pat_with_scopes")
def test_get_current_user_falls_back_to_pat(pat_mock):
    user = _user()
    db = MagicMock()
    pat_mock.return_value = (user, {"*"})

    result = get_current_user(
        creds=_creds(PAT_PREFIX + "valid"), token=None, db=db
    )
    assert result is user
    pat_mock.assert_called_once()


@patch("blockhost_backend.api.deps.authenticate_pat_with_scopes")
def test_get_current_user_rejects_bad_pat(pat_mock):
    pat_mock.return_value = None
    db = MagicMock()
    with pytest.raises(HTTPException) as exc:
        get_current_user(creds=_creds(PAT_PREFIX + "bogus"), token=None, db=db)
    assert exc.value.status_code == 401
