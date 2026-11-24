#!/usr/bin/env python3
"""Print a per-account wallet/ledger reconciliation CSV for the operator."""

from __future__ import annotations

import csv
import sys

from sqlalchemy import create_engine, text

from blockhost_backend.config.config_manager import get_settings


def main() -> int:
    engine = create_engine(get_settings().database_url)
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT u.id AS user_id, u.blockcoin_balance AS wallet_balance, "
                "COALESCE(SUM(l.amount_credits), 0) AS ledger_balance, "
                "COUNT(l.id) AS ledger_entries "
                "FROM users u LEFT JOIN credit_ledger_entries l ON l.user_id = u.id "
                "GROUP BY u.id, u.blockcoin_balance ORDER BY u.id"
            )
        ).mappings()
        writer = csv.writer(sys.stdout)
        writer.writerow(["user_id", "wallet_balance_credits", "ledger_balance_credits", "delta_credits", "ledger_entries", "reconciled"])
        mismatches = 0
        for row in rows:
            wallet = int(row["wallet_balance"] or 0)
            ledger = int(row["ledger_balance"] or 0)
            delta = wallet - ledger
            mismatches += delta != 0
            writer.writerow([str(row["user_id"]), wallet, ledger, delta, row["ledger_entries"], delta == 0])
    return 0 if mismatches == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
