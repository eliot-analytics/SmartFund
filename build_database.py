"""Run python build_database.py or add --month 2024-02.
The SQLite database stores validated synthetic data in whole CHF.
"""

import argparse
import sqlite3
from contextlib import closing

from analyse_funds import AMOUNTS, SOURCE, analyse, load_funds

DATABASE = SOURCE.with_name("smartfund.db")


def validated_data():
    """Validate input. Stop before opening the database if any check fails."""
    df = analyse(load_funds(SOURCE))
    issues = df.loc[
        (df["gap"] != 0) | (df["continuity_gap"] != 0),
        ["fund_id", "month", "gap", "continuity_gap"],
    ]
    if not issues.empty:
        raise ValueError("Check these differences in CHF:\n" + issues.to_string(index=False))
    if (df[AMOUNTS] % 1 != 0).any().any():
        raise ValueError("This dataset requires whole CHF amounts.")
    if (df.groupby("fund_id")["fund_name"].nunique() != 1).any():
        raise ValueError("A fund ID has multiple names. Check the source file.")
    return df


def save_data(db, df):
    """Create two related tables. A second run updates existing keys."""
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("BEGIN")
    db.execute("""
        CREATE TABLE IF NOT EXISTS funds (
            fund_id TEXT PRIMARY KEY NOT NULL,
            fund_name TEXT NOT NULL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS fund_months (
            fund_id TEXT NOT NULL REFERENCES funds(fund_id),
            month TEXT NOT NULL,
            opening_aum_chf INTEGER NOT NULL CHECK (opening_aum_chf > 0),
            subscriptions_chf INTEGER NOT NULL CHECK (subscriptions_chf >= 0),
            redemptions_chf INTEGER NOT NULL CHECK (redemptions_chf >= 0),
            market_pnl_chf INTEGER NOT NULL,
            reported_closing_aum_chf INTEGER NOT NULL,
            PRIMARY KEY (fund_id, month),
            CHECK (reported_closing_aum_chf = opening_aum_chf
                   + subscriptions_chf - redemptions_chf + market_pnl_chf)
        )
    """)
    funds = df[["fund_id", "fund_name"]].drop_duplicates()
    db.executemany(
        """
        INSERT INTO funds (fund_id, fund_name) VALUES (?, ?)
        ON CONFLICT(fund_id) DO UPDATE SET fund_name = excluded.fund_name
    """,
        funds.itertuples(index=False, name=None),
    )

    monthly = df[["fund_id", "month"] + AMOUNTS]
    db.executemany(
        """
        INSERT INTO fund_months (fund_id, month, opening_aum_chf, subscriptions_chf,
                                 redemptions_chf, market_pnl_chf, reported_closing_aum_chf)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(fund_id, month) DO UPDATE SET
            opening_aum_chf = excluded.opening_aum_chf,
            subscriptions_chf = excluded.subscriptions_chf,
            redemptions_chf = excluded.redemptions_chf,
            market_pnl_chf = excluded.market_pnl_chf,
            reported_closing_aum_chf = excluded.reported_closing_aum_chf
    """,
        monthly.itertuples(index=False, name=None),
    )

    counts = db.execute("""
        SELECT (SELECT COUNT(*) FROM funds), COUNT(DISTINCT month), COUNT(*)
        FROM fund_months
    """).fetchone()
    if counts != (len(funds), df["month"].nunique(), len(df)):
        raise ValueError("Unexpected extra records in the database. Import rolled back.")
    return counts


def monthly_report(db, month):
    """Which funds grew despite net withdrawals? One query joins both tables."""
    return db.execute(
        """
        SELECT f.fund_name,
               m.subscriptions_chf - m.redemptions_chf AS net_flow,
               m.market_pnl_chf,
               m.reported_closing_aum_chf - m.opening_aum_chf AS aum_change
        FROM fund_months AS m
        JOIN funds AS f ON f.fund_id = m.fund_id
        WHERE m.month = ?
          AND m.subscriptions_chf < m.redemptions_chf
          AND m.reported_closing_aum_chf > m.opening_aum_chf
        ORDER BY net_flow, f.fund_id
    """,
        (month,),
    ).fetchall()


def main():
    parser = argparse.ArgumentParser(
        description="Import validated SmartFund records and run a SQL query."
    )
    parser.add_argument("--month", default="2024-01", help="Report month in YYYY-MM format")
    month = parser.parse_args().month
    try:
        df = validated_data()
        if month not in df["month"].values:
            raise ValueError("Choose a month from 2024-01 to 2025-12.")
        # The transaction commits only if the import and query both succeed.
        with closing(sqlite3.connect(DATABASE)) as db, db:
            funds, months, records = save_data(db, df)
            rows = monthly_report(db, month)
    except (ValueError, KeyError, OSError, sqlite3.Error) as error:
        raise SystemExit(f"HOLD | Import stopped. {error}") from None

    print(f"PASS | {funds} funds | {months} months | {records} monthly records")
    print(f"Database: {DATABASE}")
    print(f"\n{month} | Funds with net outflows and rising AUM (CHF)")
    if not rows:
        print("No funds met both conditions this month.")
    else:
        print(f"{'Fund':<22} {'Net flow':>14} {'Market P&L':>14} {'AUM change':>14}")
        for name, flow, pnl, change in rows:
            print(f"{name:<22} {flow:>+14,} {pnl:>+14,} {change:>+14,}")


if __name__ == "__main__":
    main()
