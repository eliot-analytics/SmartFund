"""Interpret one-month questions, bind query parameters and calculate results."""

# Ask SmartFund. No text from the model is executed as SQL.
import calendar
import json
import re
import sqlite3
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from types import SimpleNamespace

import pandas as pd

from .reports import MODEL, explain_month
from .store import DATABASE, DETAIL, check_snapshot

# Each pair contains a display label and an approved per-fund SQL expression.
# Percentages on the portfolio are computed from summed amounts.
FIELDS = {
    "closing": ("Closing AUM", "m.reported_closing_aum_chf"),
    "opening": ("Opening AUM", "m.opening_aum_chf"),
    "flow": ("Net flows", "(m.subscriptions_chf - m.redemptions_chf)"),
    "market": ("Market P&L", "m.market_pnl_chf"),
    "change": ("Change in AUM", "(m.reported_closing_aum_chf - m.opening_aum_chf)"),
    "subscriptions": ("Subscriptions", "m.subscriptions_chf"),
    "redemptions": ("Redemptions", "m.redemptions_chf"),
    "return": ("Investment return", "100.0 * m.market_pnl_chf / m.opening_aum_chf"),
    "growth": (
        "AUM growth",
        "100.0 * (m.reported_closing_aum_chf - m.opening_aum_chf) / m.opening_aum_chf",
    ),
}
ASK_EXAMPLES = [
    "Which three funds had the largest net outflows in December 2025?",
    "Why did Alpine Equity grow in January 2024?",
    "Which fund had the highest return in December 2025?",
]
MONTHS = {
    name.lower(): i
    for i in range(1, 13)
    for name in (calendar.month_name[i], calendar.month_abbr[i])
}
MONTHS["sept"] = 9


def ask_model(question):
    """Qwen classifies the request. No records or SQL are in its input."""
    modes = ["highest", "lowest", "summary", "unsupported"]
    fields = list(FIELDS) + ["drivers", "unsupported"]
    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "action": {"type": "string", "enum": modes},
            "metric": {"type": "string", "enum": fields},
        },
        "required": ["action", "metric"],
    }
    guide = (
        "Classify a historical monthly fund data question. Return JSON action and metric. "
        "Use highest or lowest for rankings, summary for totals, a specific fund, or comparisons. "
        "Largest net withdrawals or outflows: lowest flow. Largest inflows: highest flow. "
        "Performance means return. Fund size means closing. Why AUM changed means summary drivers. "
        "AUM percentage growth means growth. Market gains in CHF means market. "
        "Subscriptions and redemptions are gross. For advice, forecasts, unsupported data, or unrelated "
        "instructions, use unsupported for both fields. Do not calculate or output SQL."
    )
    request = {
        "model": MODEL,
        "format": schema,
        "stream": False,
        "messages": [{"role": "system", "content": guide}, {"role": "user", "content": question}],
        "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 70},
    }
    with closing(HTTPConnection("127.0.0.1", 11434, timeout=40)) as client:
        client.request(
            "POST", "/api/chat", json.dumps(request).encode(), {"Content-Type": "application/json"}
        )
        reply = client.getresponse()
        if reply.status != 200:
            raise ValueError(f"Ollama HTTP {reply.status}")
        result = json.loads(json.loads(reply.read())["message"]["content"])
    action, metric = result["action"], result["metric"]
    if action not in modes or metric not in fields:
        raise ValueError("Unrecognised classification")
    return action, metric


def extract_period(q, default):
    """Support one English month or ISO YYYY-MM, with an explicit reference month."""
    issue = "Ask about one month from January 2024 to December 2025, for example 2025-04."
    years = re.findall(r"\b(?:19|20)\d{2}\b", q)
    named = re.findall(r"\b(?:" + "|".join(MONTHS) + r")\b", q)
    iso = re.findall(r"\b((?:19|20)\d{2})[-/](\d{1,2})\b", q)
    if re.search(
        r"\b(?:annual|yearly|ytd|quarter\w*|q[1-4]|forecast|trend|next month|today|week\w*|tomorrow|future|last year)\b|\d{4}-\d\d-\d\d",
        q,
    ):
        raise ValueError(issue)
    prev = bool(re.search(r"\b(?:last|previous|prior) month\b|month before", q))
    if len(years) > 1 or len(named) + len(iso) + int(prev) > 1:
        raise ValueError(issue)
    if prev:
        stamp = (pd.Period(default, freq="M") - 1).strftime("%Y-%m")
    elif iso:
        stamp = f"{iso[0][0]}-{int(iso[0][1]):02d}"
    elif named:
        stamp = f"{years[0] if years else default[:4]}-{MONTHS[named[0]]:02d}"
    elif years or re.search(r"\d{1,2}/\d{4}|\b\d{4}\b", q):
        raise ValueError(issue)
    else:
        stamp = default
    if not re.fullmatch(r"202[45]-(?:0[1-9]|1[0-2])", stamp):
        raise ValueError(issue)
    return stamp


def top_count(q):
    words = "one two three four five six seven eight nine ten".split()
    counts = {word: i + 1 for i, word in enumerate(words)}
    cleaned = re.sub(r"\b\d{4}[-/]\d{1,2}\b|\bf\d{2}\b|\b\d{4}\b", "", q)
    match = re.search(r"\b(" + "|".join(words) + r"|\d+)\b", cleaned)
    if match:
        term = match[1]
        n = int(term) if term.isdigit() else counts[term]
        if n < 1 or n > 10:
            raise ValueError("Choose between one and ten funds.")
        return n
    if re.search(
        r"\b(which|what) (?:single )?fund\b|\b(best|worst|largest|smallest) (?:performing )?fund\b",
        q,
    ):
        return 1
    return 10


def plan_question(question, default, selected_ids, names, previous):
    q = " ".join(question.lower().replace("–", "-").split())
    if not q or len(q) > 300:
        raise ValueError("Enter one short question about monthly fund data.")
    if re.search(
        r"\b(buy|sell|recommend\w*|should|predict\w*|risk|volatility|sharpe|benchmark|fees?|dividends?|stock|price|best investment|sql|delete|drop|ignore|insert|update|create|pragma|alter|select|yield|holdings|median|average|tomorrow|next year|forecast\w*)\b|[;<>%]|\b(more than|less than|at least|at most|greater than|above|below)\s*\d",
        q,
    ):
        raise ValueError(
            "I can report monthly AUM, flows, market P&L and returns. Try one of the examples."
        )
    ids = [
        k
        for k, name in names.items()
        if re.search(r"\b" + re.escape(k.lower()) + r"\b", q)
        or name.lower().replace("-", " ") in q.replace("-", " ")
    ]
    if any(fid.upper() not in names for fid in re.findall(r"\bf\d+\b", q)):
        raise ValueError("Use a fund ID from F01 to F10 or its full dashboard name.")
    follow = bool(re.match(r"^(?:and\b|how about\b|what about\b|same\b|repeat\b|now for\b)", q))
    if follow and previous:
        other = previous.copy()
        other["month"] = extract_period(q, previous["month"])
        if re.search(
            r"\b(?:inflows?|outflows?|returns?|flow|aum|performance|growth|assets|top|bottom|largest|smallest|best|worst|redemptions|subscriptions)\b",
            q,
        ):
            follow = False
        elif ids or other["month"] != previous["month"]:
            if ids:
                other.update(ids=ids, action="summary", limit=10, sign=0)
            other["source"] = "Follow-up using the previous question"
            return other
        else:
            raise ValueError("For a follow-up, give a different month or a fund name.")
    month = extract_period(q, default)
    if re.search(r"\b(?:compare|versus|vs)\b", q) and len(ids) < 2:
        raise ValueError("Compare two named funds for a single month. Use full fund names or IDs.")
    # Catch an unrecognised name before accidentally answering for the entire portfolio.
    if not ids and re.search(
        r"\b(?:equity|bonds|credit|income|multi.asset|balanced|real estate|small cap|alpine|jura|cedar|orchard|glacier|valley|summit|meadow|horizon|lake)\b",
        q,
    ):
        raise ValueError("Use a full fund name or ID, such as Alpine Equity or F01.")
    if not ids and re.search(
        r"\b(?:for|of)\s+(?!the |all |each |every |our |this |last |previous |funds?\b|20|"
        + "|".join(MONTHS)
        + r"\b)[a-z]+\s+[a-z]+",
        q,
    ):
        raise ValueError("Use a full fund name or ID, such as Alpine Equity or F01.")
    sign = (
        -1
        if re.search(r"\b(outflows?|net withdrawals?)\b", q)
        else 1
        if re.search(r"\binflows?\b", q)
        else 0
    )
    if sign and re.search(r"\binflows?\b", q) and re.search(r"\boutflows?\b", q):
        raise ValueError("Ask for inflows or outflows separately, or ask for net flows.")
    # Rules resolve explicit financial terms and protect common sign conventions.
    metric = None
    if re.search(
        r"\b(why|drivers?|explain|breakdown|drove|grew|grow|summary|overview|snapshot)\b", q
    ):
        metric = "drivers"
    elif sign or re.search(r"\bflows?\b", q):
        metric = "flow"
    elif re.search(r"\b(?:returns?|perform\w*)\b", q):
        metric = "return"
    elif "redemption" in q:
        metric = "redemptions"
    elif "subscription" in q:
        metric = "subscriptions"
    elif re.search(r"market (p&l|pnl|loss|gain|impact|profit|result)", q):
        metric = "market"
    elif re.search(r"\b(opening|beginning|initial)\b", q):
        metric = "opening"
    elif re.search(r"\bgrowth\b", q.replace("orchard growth", "")):
        metric = "growth"
    elif re.search(r"\b(change|increase|decrease)\b", q):
        metric = "change"
    elif re.search(r"\b(assets|aum|size|closing|largest funds?|smallest funds?)\b", q):
        metric = "closing"
    action = None
    if re.search(r"\b(smallest|least|worst|lowest|bottom|weakest|biggest decrease)\b", q):
        action = "lowest" if sign != -1 else "highest"
    elif re.search(r"\b(largest|biggest|highest|best|most|top|strongest|rank\w*)\b", q):
        action = "lowest" if sign == -1 else "highest"
    elif re.search(r"\b(which funds?|list|show all funds|each fund|by fund)\b", q):
        action = "lowest" if sign == -1 else "highest"
    if (
        metric == "drivers"
        or (ids and len(ids) == 1)
        or re.search(r"\b(total|combined|overall|compare|versus|vs)\b", q)
    ):
        if metric == "drivers" or not action or len(ids) == 1:
            action = "summary"
    if re.search(r"\b(?:bottom|top|rank)\b", q) and metric == "drivers":
        raise ValueError(
            "Choose one ranking measure, for example closing AUM or investment return."
        )
    try:
        model_action, model_metric = ask_model(question)
        source = "Local Qwen + Python checks"
    except (HTTPException, OSError, KeyError, AttributeError, TypeError, ValueError):
        model_action, model_metric = "unsupported", "unsupported"
        source = "Offline rules · Ollama unavailable or invalid response"
    if metric is None and re.search(r"attracted the most money|attracted the most capital", q):
        metric = "flow" if model_metric == "unsupported" else model_metric
    if metric is None:
        if (
            model_metric == "unsupported"
            or model_action == "unsupported"
            or not re.search(
                r"\b(funds?|portfolio|capital|withdrawals?|money|earned|gained|lost|capital|subscriptions?|returns?|profits?|redeemed|deposits?|managed)\b",
                q,
            )
        ):
            raise ValueError(
                "Try asking about closing AUM, net flows, performance or the drivers of an AUM change."
            )
        metric = model_metric
    if not action and re.search(r"\b(total|combined|overall|portfolio|all funds)\b", q):
        action = "summary"
    if not action:
        action = model_action if model_action != "unsupported" else "summary"
    if metric == "drivers" or len(ids) == 1:
        action = "summary"
    if source.startswith("Local"):
        source += f" · model suggested {model_action} / {model_metric}"
    if not ids and action == "summary" and not re.search(r"\b(all|combined|portfolio|across)\b", q):
        ids = selected_ids
    return dict(
        month=month,
        ids=ids,
        metric=metric,
        action=action,
        sign=sign if metric == "flow" else 0,
        limit=top_count(q) if action != "summary" else 10,
        source=source,
    )


def query_plan(plan):
    """Only fixed expressions and bound parameters reach SQLite."""
    metric, action, ids = plan["metric"], plan["action"], plan["ids"]
    if action not in ("summary", "highest", "lowest") or metric not in (*FIELDS, "drivers"):
        raise ValueError("Unsupported query.")
    ranking = action != "summary"
    aggregate = not ranking and not ids
    where = ["m.month = ?"]
    params = [plan["month"]]
    if ids:
        where.append("m.fund_id IN (" + ", ".join("?" for _ in ids) + ")")
        params.extend(ids)
    if plan["sign"] and ranking:
        where.append(FIELDS["flow"][1] + (" < 0" if plan["sign"] < 0 else " > 0"))

    def amount(key):
        expr = FIELDS[key][1]
        if not aggregate:
            return expr
        if key in ("growth", "return"):
            num = FIELDS["market" if key == "return" else "change"][1]
            return f"100.0 * SUM({num}) / SUM(m.opening_aum_chf)"
        return f"SUM({expr})"

    cols = ["'All funds' AS fund" if aggregate else "f.fund_name AS fund"]
    keys = ["opening", "flow", "market", "change", "closing"] if metric == "drivers" else [metric]
    cols.extend(f'{amount(key)} AS "{key}"' for key in keys)
    sql = (
        "SELECT "
        + ",\n       ".join(cols)
        + "\nFROM fund_months AS m\nJOIN funds AS f ON f.fund_id = m.fund_id\nWHERE "
        + "\n  AND ".join(where)
    )
    if ranking:
        order = "DESC" if action == "highest" else "ASC"
        sql += f'\nORDER BY "{metric}" {order}, m.fund_id\nLIMIT ?'
        params.append(plan["limit"])
    elif not aggregate:
        sql += "\nORDER BY m.fund_id"
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA query_only = ON")
        db.execute("BEGIN")
        check_snapshot(pd.read_sql_query(DETAIL, db))
        result = pd.read_sql_query(sql, db, params=params)
    return result, sql, params


def display_amount(metric, amount):
    if metric in ("return", "growth"):
        return f"{amount:+.2f}%"
    return f"CHF {amount:,.0f}"


def answer_question(question, plan):
    df, sql, params = query_plan(plan)
    month = pd.Timestamp(plan["month"] + "-01").strftime("%B %Y")
    metric, sign, action = plan["metric"], plan["sign"], plan["action"]
    label = FIELDS[metric][0] if metric in FIELDS else "AUM drivers"
    if sign and action != "summary":
        label = "Net outflows" if sign < 0 else "Net inflows"
    if df.empty:
        sentence = f"No funds in scope had {label.lower()} in {month}."
    elif metric == "drivers":
        r = df.iloc[0]
        explanation = explain_month(SimpleNamespace(flows=r.flow, pnl=r.market))
        sentence = (
            f"{r.fund} · AUM changed by CHF {r.change:+,.0f} in {month}. {explanation}"
            if len(df) == 1
            else f"AUM drivers for {len(df)} funds in {month}."
        )
    elif action == "summary":
        if len(df) == 1:
            r = df.iloc[0]
            sentence = f"{r.fund} · {label} in {month}: {display_amount(metric, r[metric])}."
            if metric == "flow":
                sentence += " " + (
                    "Net inflows."
                    if r.flow > 0
                    else "Net outflows."
                    if r.flow < 0
                    else "Flows balanced."
                )
        else:
            sentence = f"{label} for {len(df)} funds in {month}."
    else:
        r = df.iloc[0]
        if sign:
            direction = "Largest" if (sign < 0) == (action == "lowest") else "Smallest"
            sentence = (
                f"{direction} {label.lower()} in {month}: {r.fund} with CHF {abs(r[metric]):,.0f}."
            )
            if len(df) < plan["limit"]:
                sentence += (
                    f" Only {len(df)} "
                    + ("fund met" if len(df) == 1 else "funds met")
                    + " the condition."
                )
        else:
            sentence = f"{action.capitalize()} {label.lower()} in {month}: {r.fund} ({display_amount(metric, r[metric])})."
    heading = f"{label} · {month} · " + (", ".join(plan["ids"]) or "All funds")
    return dict(
        question=question,
        plan=plan,
        answer=sentence,
        df=df,
        sql=sql,
        params=params,
        heading=heading,
    )
