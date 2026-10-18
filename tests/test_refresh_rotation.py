"""Unit tests for refresh-token rotation."""
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from blockhost_backend.core.security import TokenError
from blockhost_backend.services.auth_tokens import rotate_refresh_token


def _user():
    return MagicMock()


@patch("blockhost_backend.services.auth_tokens.issue_refresh_token")
@patch("blockhost_backend.services.auth_tokens.revoke_refresh_token")
@patch("blockhost_backend.services.auth_tokens.validate_refresh_token")
def test_rotation_revokes_old_and_issues_new(validate_mock, revoke_mock, issue_mock):
    user = _user()
    validate_mock.return_value = user
    issue_mock.return_value = "new-refresh-token"

    returned_user, new_token = rotate_refresh_token(db=MagicMock(), token="old-refresh-token")

    assert returned_user is user
    assert new_token == "new-refresh-token"
    revoke_mock.assert_called_once_with(db=validate_mock.call_args.kwargs["db"], token="old-refresh-token")


@patch("blockhost_backend.services.auth_tokens.issue_refresh_token")
@patch("blockhost_backend.services.auth_tokens.revoke_refresh_token")
@patch("blockhost_backend.services.auth_tokens.validate_refresh_token")
def test_rotation_rejects_invalid_or_revoked_tokens(validate_mock, revoke_mock, issue_mock):
    validate_mock.side_effect = TokenError("Refresh token revoked or unknown")
    with pytest.raises(TokenError):
        rotate_refresh_token(db=MagicMock(), token="replayed-token")
    revoke_mock.assert_not_called()
    issue_mock.assert_not_called()
