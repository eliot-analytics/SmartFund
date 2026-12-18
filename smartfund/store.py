"""Queries and validation shared by the dashboard and evaluation scripts."""

from pathlib import Path

import pandas as pd

DATABASE = Path(__file__).resolve().parents[1] / "data" / "smartfund.db"
# 1. SQL: link each monthly observation to its fund name.
DETAIL = """
SELECT m.*, f.fund_name, m.subscriptions_chf - m.redemptions_chf AS net_flow
FROM fund_months AS m JOIN funds AS f ON m.fund_id = f.fund_id
ORDER BY m.fund_id, m.month
"""

# 2. Rank funds by closing assets for the month selected in the dashboard.
TOP_THREE = """
SELECT f.fund_name, m.reported_closing_aum_chf AS closing
FROM fund_months AS m JOIN funds AS f ON f.fund_id = m.fund_id
WHERE m.month = ?
ORDER BY closing DESC, m.fund_id
LIMIT 3
"""

# 3. Sum across funds within a month. Never add month-end balances across time.
HISTORY = """
SELECT month, SUM(opening_aum_chf) AS opening,
       SUM(subscriptions_chf - redemptions_chf) AS flows,
       SUM(market_pnl_chf) AS pnl, SUM(reported_closing_aum_chf) AS closing
FROM fund_months
WHERE month <= ? AND (? IS NULL OR fund_id = ?)
GROUP BY month ORDER BY month
"""


def check_snapshot(df):
    """Check the saved database before displaying figures."""
    expected = pd.MultiIndex.from_product(
        [
            [f"F{i:02d}" for i in range(1, 11)],
            pd.period_range("2024-01", "2025-12", freq="M").astype(str),
        ]
    )
    if df.isna().any().any() or not pd.MultiIndex.from_frame(df[["fund_id", "month"]]).equals(
        expected
    ):
        raise ValueError("The database must contain all 240 complete fund-months.")
    close = df["reported_closing_aum_chf"]
    expected_close = df["opening_aum_chf"] + df["net_flow"] + df["market_pnl_chf"]
    previous = df.groupby("fund_id")["reported_closing_aum_chf"].shift()
    broken = (close != expected_close) | (previous.notna() & (previous != df["opening_aum_chf"]))
    if broken.any() or (df.opening_aum_chf <= 0).any():
        raise ValueError("Review the monthly balances and continuity before reporting.")
