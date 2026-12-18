"""Run the first paired experiment with local Ollama and the saved SQLite snapshot."""

import json
import random
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime
from http.client import HTTPException

import pandas as pd

from smartfund.reports import MODEL, local_draft, report_prompt, screen_draft
from smartfund.store import DATABASE, DETAIL, check_snapshot


def select_cases():
    """Two records per combination of flow, market and AUM directions.
    Exclude the January 2024 demonstration month and zero changes.
    This deliberately balanced sample is for stress testing, not an estimate
    of the frequency of errors across the portfolio.
    """
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        df = pd.read_sql_query(DETAIL, db)
    check_snapshot(df)
    df = df.rename(
        columns={
            "opening_aum_chf": "opening",
            "reported_closing_aum_chf": "closing",
            "market_pnl_chf": "pnl",
            "net_flow": "flows",
        }
    )
    groups = defaultdict(list)
    for row in df.itertuples(index=False):
        change = row.closing - row.opening
        if row.month != "2024-01" and all((row.flows, row.pnl, change)):
            groups[(row.flows > 0, row.pnl > 0, change > 0)].append(row)
    if len(groups) != 6 or min(map(len, groups.values())) < 2:
        raise ValueError("Need two fund-months in each of six scenarios.")
    rng = random.Random(42)
    cases = [r for k in sorted(groups) for r in rng.sample(groups[k], 2)]
    rng.shuffle(cases)
    return cases


def summarize(results):
    completed = [
        case for case in results if all(case[m]["status"] != "ERROR" for m in ("Basic", "Guided"))
    ]
    summary = {"complete_pairs": len(completed), "incomplete_pairs": len(results) - len(completed)}
    for mode in ("Basic", "Guided"):
        summary[mode] = {
            "wording_passes": sum(case[mode]["status"] == "PASS" for case in completed),
            "wording_holds": sum(case[mode]["status"] == "HOLD" for case in completed),
            "detected_figures": sum(case[mode]["figures_flagged"] for case in completed),
            "errors": sum(case[mode]["status"] == "ERROR" for case in results),
        }
    return summary


def main():
    cases = select_cases()
    run = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = DATABASE.parent / f"prompt_results_{run}.json"
    results = []
    record = {
        "model": MODEL,
        "temperature": 0,
        "source": "SmartFund synthetic data",
        "method": "Two cases per non-zero sign scenario. Basic and Guided prompts on each case. Call order alternates.",
        "caution": "Guided supplies the required labels and AUM direction. PASS measures wording compliance only.",
        "review": "Check both drivers, the net change, units and unsupported claims in each raw draft.",
        "cases": results,
    }
    print("12 paired cases | 24 local requests | No database changes", flush=True)
    for index, row in enumerate(cases):
        case = {
            "fund": row.fund_name,
            "month": row.month,
            "net_flows_chf": int(row.flows),
            "market_pnl_chf": int(row.pnl),
            "aum_change_chf": int(row.closing - row.opening),
        }
        order = ("Basic", "Guided") if index % 2 == 0 else ("Guided", "Basic")
        for mode in order:
            prompt = report_prompt(row, mode == "Guided")
            try:
                text = local_draft(prompt)
                flags = screen_draft(text, row)
                case[mode] = {
                    "prompt": prompt,
                    "draft": text,
                    "flags": flags,
                    "status": "HOLD" if flags else "PASS",
                    "figures_flagged": any("included figures" in flag for flag in flags),
                }
            except (ConnectionRefusedError, TimeoutError) as exc:
                raise SystemExit(
                    "Open Ollama on this Mac, check the model and try again. " + str(exc)
                ) from None
            except (OSError, HTTPException, KeyError, AttributeError, ValueError, TypeError) as exc:
                case[mode] = {"status": "ERROR", "error": str(exc), "prompt": prompt}
                print(f"  {mode} request error: {exc}", flush=True)
        results.append(case)
        record["summary"] = summarize(results)
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            f"{index + 1:2}/12  {row.month}  {row.fund_name:<22}  Basic {case['Basic']['status']:<5}  "
            f"Guided {case['Guided']['status']}",
            flush=True,
        )
        if (
            index == 0
            and record["summary"]["Basic"]["errors"]
            and record["summary"]["Guided"]["errors"]
        ):
            raise SystemExit(f"Both requests failed. Check Ollama. Details saved to {path}")
    stats = record["summary"]
    total = stats["complete_pairs"]
    print(
        f"\nWording checks only | {total} complete pairs | {12 - total} pairs excluded due to request errors"
    )
    for mode in ("Basic", "Guided"):
        data = stats[mode]
        rate = f"{data['wording_passes'] / total:.0%}" if total else "n/a"
        print(
            f"{mode}: {data['wording_passes']}/{total} passed ({rate}) | "
            f"Figures flagged: {data['detected_figures']} | Request errors: {data['errors']}"
        )
    print("Review the actual sentences separately for financial accuracy.")
    print("Results:", path)


if __name__ == "__main__":
    try:
        main()
    except (OSError, sqlite3.Error, pd.errors.DatabaseError, ValueError) as exc:
        raise SystemExit(f"Check the database and data folder: {exc}") from None
