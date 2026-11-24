from unittest.mock import MagicMock
import uuid


def test_append_credit_entry_updates_cent_balance_and_appends_row():
    from blockhost_backend.services.credit_ledger import append_credit_entry

    user = MagicMock()
    user.id = uuid.uuid4()
    user.blockcoin_balance = 250
    db = MagicMock()
    db.execute.return_value.scalars.return_value.first.return_value = None

    entry = append_credit_entry(
        db,
        user=user,
        amount_credits=-75,
        entry_type="charge",
        product="studio",
        idempotency_key="studio:prompt:1",
        metadata={"usd": "0.75"},
    )

    assert user.blockcoin_balance == 175
    assert entry.amount_credits == -75
    assert entry.metadata_json == {"usd": "0.75"}
    db.add.assert_called_once_with(entry)


def test_append_credit_entry_replay_does_not_change_balance():
    from blockhost_backend.services.credit_ledger import append_credit_entry

    existing = MagicMock()
    user = MagicMock()
    user.id = uuid.uuid4()
    user.blockcoin_balance = 250
    db = MagicMock()
    db.execute.return_value.scalars.return_value.first.return_value = existing

    entry = append_credit_entry(
        db,
        user=user,
        amount_credits=-75,
        entry_type="charge",
        product="studio",
        idempotency_key="studio:prompt:1",
    )

    assert entry is existing
    assert user.blockcoin_balance == 250
    db.add.assert_not_called()
