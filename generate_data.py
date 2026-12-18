"""Generate fictional monthly records in CHF.
Run with python generate_data.py. No third-party packages are required.
"""

import json
import random
from pathlib import Path

# Each fund has a stable ID, a fictional name, an opening size in CHF millions
# and a monthly volatility assumption in basis points (100 bp = 1%).
FUNDS = [
    ("F01", "Alpine Equity", 500, 420),
    ("F02", "Lake Bonds", 300, 100),
    ("F03", "Jura Multi-Asset", 200, 225),
    ("F04", "Cedar Real Estate", 350, 180),
    ("F05", "Valley Credit", 260, 125),
    ("F06", "Horizon Equity", 460, 480),
    ("F07", "Glacier Income", 180, 95),
    ("F08", "Meadow Balanced", 320, 230),
    ("F09", "Summit Small Cap", 140, 540),
    ("F10", "Orchard Growth", 290, 500),
]


def generate_records():
    # A fixed seed makes it easy to reproduce and discuss the same examples.
    rng = random.Random(42)
    records = []
    for fund_id, name, size_m, volatility_bp in FUNDS:
        opening = size_m * 1_000_000
        for i in range(24):
            month = f"{2024 + i // 12}-{i % 12 + 1:02d}"
            if fund_id == "F01" and i == 0:
                # First exercise. AUM rises even though investors withdraw money overall.
                subscriptions = 6_000_000
                redemptions = 16_000_000
                market_pnl = 25_000_000
            else:
                # Simulated amounts in whole CHF. Redemptions are positive outflows.
                subscriptions = round(opening * rng.uniform(0.005, 0.045))
                redemptions = round(opening * rng.uniform(0.005, 0.045))
                return_bp = round(rng.gauss(35, volatility_bp))
                market_pnl = round(opening * return_bp / 10_000)

            # Both flows occur at month-end. All investment effects are in P&L.
            # No distributions, transfers or other adjustments in this exercise.
            net_flow = subscriptions - redemptions
            closing = opening + net_flow + market_pnl
            records.append(
                {
                    "fund_id": fund_id,
                    "fund_name": name,
                    "month": month,
                    "opening_aum_chf": opening,
                    "subscriptions_chf": subscriptions,
                    "redemptions_chf": redemptions,
                    "market_pnl_chf": market_pnl,
                    "reported_closing_aum_chf": closing,
                }
            )
            # Next month starts with this month's closing balance.
            opening = closing
    return records


def main():
    records = generate_records()
    target = Path(__file__).resolve().parent / "data" / "funds.json"
    target.parent.mkdir(exist_ok=True)
    content = json.dumps(records, indent=2) + "\n"
    if target.exists() and target.read_text(encoding="utf-8") != content:
        raise SystemExit(f"Existing data differs. Rename {target} first to preserve your changes.")
    target.write_text(content, encoding="utf-8")
    months = {row["month"] for row in records}
    print(f"{len(FUNDS)} funds | {len(months)} months | {len(records)} records")
    print(f"Saved synthetic data to {target}")


if __name__ == "__main__":
    main()
