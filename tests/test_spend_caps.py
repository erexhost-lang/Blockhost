"""Unit tests for the monthly spend cap (anti-bill-shock safety net)."""
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from blockhost_backend.services.platform_billing import (
    DEFAULT_PRO_SPEND_CAP_USD,
    ResolvedPlan,
    check_spend_cap,
    resolve_spend_cap,
)


def _sub(cap):
    sub = MagicMock()
    sub.monthly_spend_cap_usd = cap
    return sub


def _plan(tier: str, sub):
    plan = ResolvedPlan({"tier": tier, "entitlements": {}})
    plan.subscription = sub
    return plan


@patch("blockhost_backend.services.platform_billing.resolve_platform_plan")
def test_pro_default_cap_is_50(plan_mock):
    plan_mock.return_value = _plan("pro", _sub(None))
    assert resolve_spend_cap(MagicMock(), "user-id") == Decimal("50.00")
    assert DEFAULT_PRO_SPEND_CAP_USD == Decimal("50.00")


@patch("blockhost_backend.services.platform_billing.resolve_platform_plan")
def test_zero_cap_means_explicitly_uncapped(plan_mock):
    plan_mock.return_value = _plan("pro", _sub(0))
    assert resolve_spend_cap(MagicMock(), "user-id") is None


@patch("blockhost_backend.services.platform_billing.resolve_platform_plan")
def test_hobby_has_no_overage_cap(plan_mock):
    plan_mock.return_value = _plan("hobby", None)
    assert resolve_spend_cap(MagicMock(), "user-id") is None


@patch("blockhost_backend.services.platform_billing.resolve_platform_plan")
def test_explicit_cap_round_trips(plan_mock):
    plan_mock.return_value = _plan("pro", _sub(25.5))
    assert resolve_spend_cap(MagicMock(), "user-id") == Decimal("25.5")


@patch("blockhost_backend.services.platform_billing.usage_summary")
@patch("blockhost_backend.services.platform_billing.resolve_spend_cap")
def test_check_spend_cap_triggers_at_limit(cap_mock, summary_mock):
    cap_mock.return_value = Decimal("50.00")
    summary_mock.return_value = {"estimated_overage_usd": 60.0}
    reason = check_spend_cap(MagicMock(), "user-id")
    assert reason is not None and "cap reached" in reason


@patch("blockhost_backend.services.platform_billing.usage_summary")
@patch("blockhost_backend.services.platform_billing.resolve_spend_cap")
def test_check_spend_cap_clears_below_limit(cap_mock, summary_mock):
    cap_mock.return_value = Decimal("50.00")
    summary_mock.return_value = {"estimated_overage_usd": 49.99}
    assert check_spend_cap(MagicMock(), "user-id") is None


@patch("blockhost_backend.services.platform_billing.usage_summary")
@patch("blockhost_backend.services.platform_billing.resolve_spend_cap")
def test_check_spend_cap_noop_when_uncapped(cap_mock, summary_mock):
    cap_mock.return_value = None
    summary_mock.return_value = {"estimated_overage_usd": 99999.0}
    assert check_spend_cap(MagicMock(), "user-id") is None
