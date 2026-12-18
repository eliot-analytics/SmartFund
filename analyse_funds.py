"""Read the synthetic fund records and check each month.

Run python analyse_funds.py or python analyse_funds.py --demo
The demo changes one amount in memory. Neither mode writes to the source file.
"""

import argparse
import json
from pathlib import Path

import pandas as pd

SOURCE = Path(__file__).resolve().parent / "data" / "funds.json"
KEY = ["fund_id", "month"]
AMOUNTS = [
    "opening_aum_chf",
    "subscriptions_chf",
    "redemptions_chf",
    "market_pnl_chf",
    "reported_closing_aum_chf",
]


def load_funds(path):
    df = pd.DataFrame(json.loads(Path(path).read_text(encoding="utf-8")))
    df = df[KEY + ["fund_name"] + AMOUNTS].copy()
    df[AMOUNTS] = df[AMOUNTS].apply(pd.to_numeric, errors="coerce")
    if df.isna().any().any():
        raise ValueError(
            "Missing or invalid data. Check these rows:\n"
            + df[df.isna().any(axis=1)].to_string(index=False)
        )
    if df.duplicated(KEY).any():
        raise ValueError(
            "Duplicate fund-month records:\n"
            + df.loc[df.duplicated(KEY, keep=False), KEY].to_string(index=False)
        )
    # This exercise expects every fund every month during 2024 and 2025.
    expected = pd.MultiIndex.from_product(
        [
            [f"F{i:02d}" for i in range(1, 11)],
            pd.period_range("2024-01", "2025-12", freq="M").astype(str),
        ],
        names=KEY,
    )
    actual = pd.MultiIndex.from_frame(df[KEY])
    if not actual.sort_values().equals(expected):
        raise ValueError(
            f"Missing fund-months: {list(expected.difference(actual))}\n"
            f"Unexpected fund-months: {list(actual.difference(expected))}"
        )
    if (df["opening_aum_chf"] <= 0).any():
        raise ValueError("This exercise requires positive opening AUM.")
    if (df[["subscriptions_chf", "redemptions_chf"]] < 0).any().any():
        raise ValueError("Subscriptions and redemptions must both be non-negative.")
    return df.sort_values(KEY).reset_index(drop=True)


def analyse(df):
    df = df.copy()
    # A positive net flow means clients added more than they withdrew.
    df["net_flow"] = df["subscriptions_chf"] - df["redemptions_chf"]
    opening = df["opening_aum_chf"]
    closing = df["reported_closing_aum_chf"]
    df["expected_close"] = opening + df["net_flow"] + df["market_pnl_chf"]
    df["gap"] = closing - df["expected_close"]

    # The first month of each fund has no previous balance to compare.
    previous_close = df.groupby("fund_id")["reported_closing_aum_chf"].shift(1)
    df["continuity_gap"] = (opening - previous_close).fillna(0)
    # The generator assumes all cash flows occur at month-end.
    df["return_pct"] = 100 * df["market_pnl_chf"] / opening
    df["aum_growth_pct"] = 100 * (closing - opening) / opening
    return df


def main():
    parser = argparse.ArgumentParser(description="Check synthetic monthly fund reports.")
    parser.add_argument(
        "--demo", action="store_true", help="Simulate an overstated closing balance."
    )
    args = parser.parse_args()
    df = load_funds(SOURCE)
    if args.demo:
        print("Demo only. The source file is unchanged.")
        df.loc[0, "reported_closing_aum_chf"] += 1_000_000
    df = analyse(df)
    print(f"{df.fund_id.nunique()} funds | {df.month.nunique()} months | {len(df)} records")
    issues = df[(df["gap"] != 0) | (df["continuity_gap"] != 0)]
    if not issues.empty:
        print("HOLD | Review these differences in CHF before reporting.")
        print(
            issues[
                KEY + ["expected_close", "reported_closing_aum_chf", "gap", "continuity_gap"]
            ].to_string(index=False)
        )
        return
    print("PASS | All 240 fund-months reconcile.")
    first = df.iloc[0]
    print(f"\n{first.fund_name} | {first.month}")
    print(f"Net flows          CHF {first.net_flow:,.0f}")
    print(f"Market P&L         CHF {first.market_pnl_chf:,.0f}")
    print(f"Investment return  {first.return_pct:+.2f}%")
    print(f"AUM growth         {first.aum_growth_pct:+.2f}%")


if __name__ == "__main__":
    main()
