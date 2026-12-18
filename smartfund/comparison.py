"""Run a fixed two-prompt comparison against a separate sample."""

import random
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime

import pandas as pd

from .reports import (
    MODEL,
    local_draft,
    make_prompt,
    matches_pattern,
    report_flags,
    screen_draft,
)
from .store import DATABASE, DETAIL, check_snapshot

# The initial 12 paired cases, identified by fund ID and month. The January
# demonstration month and all December 2025 dashboard examples are also excluded.
FIRST_RUN = {
    ("F04", "2024-02"),
    ("F03", "2024-02"),
    ("F01", "2024-05"),
    ("F02", "2024-03"),
    ("F02", "2025-06"),
    ("F04", "2025-12"),
    ("F04", "2024-04"),
    ("F09", "2025-11"),
    ("F07", "2025-01"),
    ("F03", "2024-09"),
    ("F09", "2024-06"),
    ("F10", "2024-09"),
}


def fresh_sample():
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        df = pd.read_sql_query(DETAIL, db)
    check_snapshot(df)
    df = df.rename(
        columns={
            "opening_aum_chf": "opening",
            "reported_closing_aum_chf": "closing",
            "net_flow": "flows",
            "market_pnl_chf": "pnl",
        }
    )
    groups = defaultdict(list)
    for r in df.itertuples(index=False):
        if (r.fund_id, r.month) in FIRST_RUN or r.month in ("2024-01", "2025-12"):
            continue
        if r.flows and r.pnl and r.closing != r.opening:
            groups[r.flows > 0, r.pnl > 0, r.closing > r.opening].append(r)
    if len(groups) != 6 or min(map(len, groups.values())) < 2:
        raise ValueError("Need two examples from each of six non-zero scenarios.")
    rng = random.Random(20261218)
    cases = [r for key in sorted(groups) for r in rng.sample(groups[key], 2)]
    rng.shuffle(cases)
    return cases


def run_comparison(progress):
    sample = fresh_sample()
    record = {
        "model": MODEL,
        "temperature": 0,
        "synthetic": True,
        "method": "12 pairs, two per nonzero sign pattern, excluding the original cases. Fixed seed 20261218.",
        "interpretation": "Constrained selects from Python-authored sentences. Match rates measure format compliance only. Review raw drafts for financial accuracy.",
        "cases": [],
    }
    modes = ["Guided", "Constrained"]
    for i, row in enumerate(sample):
        item = {
            "fund": row.fund_name,
            "fund_id": row.fund_id,
            "month": row.month,
            "net_flows_chf": int(row.flows),
            "market_pnl_chf": int(row.pnl),
            "aum_change_chf": int(row.closing - row.opening),
        }
        for j, mode in enumerate(modes if i % 2 == 0 else modes[::-1]):
            progress(2 * i + j, f"{row.fund_name} · {row.month} · {mode}")
            prompt = make_prompt(row, mode)
            try:
                sentence = local_draft(prompt)
                item[mode] = {
                    "draft": sentence,
                    "prompt": prompt,
                    "wording_pass": not screen_draft(sentence, row),
                    "pattern_match": matches_pattern(sentence, row),
                    "flags": report_flags(sentence, row),
                }
            except (KeyError, TypeError, AttributeError, ValueError) as exc:
                item[mode] = {"error": str(exc), "prompt": prompt}
                if "Model unavailable" in str(exc):
                    raise
        record["cases"].append(item)
        if i == 0 and all("error" in item[m] for m in modes):
            raise ValueError("Neither request returned a sentence. Check your Ollama installation.")
    progress(24, "Finished")
    pairs = [c for c in record["cases"] if all("draft" in c[m] for m in modes)]
    record["complete_pairs"] = len(pairs)
    record["summary"] = {
        m: {k: sum(c[m][k] for c in pairs) for k in ("wording_pass", "pattern_match")}
        for m in modes
    }
    record["run_id"] = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    return record
