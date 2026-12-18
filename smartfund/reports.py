"""Calculate explanations, call Ollama locally and check draft wording."""

from contextlib import closing


def explain_month(row):
    """A rule-based reference sentence, computed from the validated values."""
    flows, pnl = int(row.flows), int(row.pnl)
    if not flows or not pnl:
        return f"Net flows were CHF {flows:,.0f} and market P&L was CHF {pnl:,.0f}."
    investors = "Net inflows" if flows > 0 else "Net outflows"
    markets = "market gains" if pnl > 0 else "market losses"
    first = f"{investors} of CHF {abs(flows) / 1e6:,.2f}M"
    second = f"{markets} of CHF {abs(pnl) / 1e6:,.2f}M"
    if flows * pnl > 0:
        verb = "increased" if flows > 0 else "reduced"
        return f"{first} and {second} {verb} assets under management."
    if abs(flows) == abs(pnl):
        return f"{first} exactly offset {second}."
    if abs(flows) > abs(pnl):
        return f"{first} more than offset {second}."
    return f"{first} partially offset {second}."


# Local Ollama client for the report exercises.
import json
import re
from http.client import HTTPConnection

MODEL = "qwen2.5:3b"


def labels(row):
    flow = "net inflows" if row.flows > 0 else "net outflows" if row.flows < 0 else "zero net flows"
    market = "market gains" if row.pnl > 0 else "market losses" if row.pnl < 0 else "flat markets"
    return flow, market


def report_prompt(row, guided):
    instruction = (
        "Write one brief English sentence explaining the change in assets under management. "
        "Use only the supplied data. Mention both investor flows and market performance. "
        "Do not include numbers, dates, percentages, explanations of returns or investment advice. "
        'Respond as JSON with a single string field named "sentence".'
    )
    if guided:
        flow, market = labels(row)
        direction = (
            "rose"
            if row.closing > row.opening
            else "fell"
            if row.closing < row.opening
            else "were unchanged"
        )
        instruction += (
            f' Assets {direction}. Use the exact phrases "{flow}" and "{market}" once each. '
            "If the effects oppose each other, lead with the larger absolute driver. "
            "If both act in the same direction, describe their combined effect. "
            "Do not infer causes, investor intentions or a return methodology."
        )
    facts = {
        "net_investor_flows_chf": int(row.flows),
        "market_pnl_chf": int(row.pnl),
        "change_in_aum_chf": int(row.closing - row.opening),
    }
    return instruction + "\n" + json.dumps(facts)


def local_draft(prompt):
    payload = {
        "model": MODEL,
        "stream": False,
        "messages": [{"role": "user", "content": prompt}],
        "format": {
            "type": "object",
            "properties": {"sentence": {"type": "string"}},
            "required": ["sentence"],
            "additionalProperties": False,
        },
        "options": {"temperature": 0, "num_ctx": 2048, "num_predict": 150},
    }
    # No proxy, redirect or cloud fallback. Leave the dashboard usable during outages.
    with closing(HTTPConnection("127.0.0.1", 11434, timeout=90)) as client:
        client.request(
            "POST",
            "/api/chat",
            body=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        response = client.getresponse()
        if response.status == 404:
            raise ValueError("Model unavailable. In a terminal run ollama pull qwen2.5:3b")
        if response.status != 200:
            raise ValueError(f"Ollama returned HTTP {response.status}. Check the local Ollama app.")
        reply = json.loads(response.read())
    if reply.get("done_reason") == "length":
        raise ValueError("The model stopped before finishing. Try again.")
    text = json.loads(reply["message"]["content"])["sentence"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError("No draft was returned.")
    return " ".join(text.split())


def screen_draft(text, row):
    """Targeted checks. A person must still review the economic interpretation."""
    lower = text.lower()
    flow, market = labels(row)
    flags = []
    if re.search(r"\d|%|\b(?:chf|million|billion|percent)\b", lower):
        flags.append("The model included figures. Python supplies all amounts and percentages.")
    if re.search(
        r"\b(?:average|daily|annualized|annualised|weighted|returns?|realized|realised)\b", lower
    ):
        flags.append("Unsupported return basis or accounting claim.")
    for label, choices in [
        (flow, ["net inflows", "net outflows", "zero net flows"]),
        (market, ["market gains", "market losses", "flat markets"]),
    ]:
        if lower.count(label) != 1 or any(other in lower for other in choices if other != label):
            flags.append(f'Expected the phrase "{label}" exactly once and no conflicting label.')
    if (row.flows < 0 and re.search(r"\binflows?\b", lower)) or (
        row.flows > 0 and re.search(r"\boutflows?\b", lower)
    ):
        flags.append("Flow direction conflicts with the database.")
    if len(text.split()) > 42 or len(re.findall(r"[.!?](?: |$)", text)) > 1:
        flags.append("Expected one brief sentence.")
    return flags


def money(value):
    # Use whole CHF for small amounts so a non-zero flow never appears as 0.00M.
    if abs(value) < 100_000:
        return f"CHF {abs(value):,.0f}"
    return f"CHF {abs(value) / 1e6:,.2f}M"


def assemble_report(text, row):
    """Insert the two CHF figures only after checking the model's language."""
    flow, market = labels(row)
    for phrase, amount in [(flow, row.flows), (market, row.pnl)]:
        if amount:
            text = re.sub(
                re.escape(phrase),
                lambda m: m.group() + " of " + money(amount),
                text,
                count=1,
                flags=re.I,
            )
    growth = (row.closing - row.opening) / row.opening
    investment = row.pnl / row.opening
    return (
        f"AUM ended the month at {money(row.closing)} ({growth:+.2%}). "
        f"{text.rstrip('.!?')}. The investment return was {investment:+.2%}, "
        "calculated on opening AUM assuming month-end flows."
    )


# Step 8. Finance determines which explanations are admissible. The model
# selects wording only. This is deliberately stricter than free-form generation.


def allowed_sentences(row):
    flow, market = labels(row)
    f, p = int(row.flows), int(row.pnl)
    if f + p != int(row.closing) - int(row.opening):
        raise ValueError("The change in AUM does not reconcile.")
    direction = "rose" if f + p > 0 else "fell"
    if f == p == 0:
        choices = ["Assets were unchanged with zero net flows and flat markets"]
    elif f == 0:
        choices = [f"Assets {direction} with {market} and zero net flows"]
    elif p == 0:
        choices = [f"Assets {direction} with {flow} and flat markets"]
    elif f + p == 0:
        choices = [f"{flow} exactly offset {market}", f"{market} exactly offset {flow}"]
    elif (f > 0) == (p > 0):
        effect = "increased" if f > 0 else "reduced"
        choices = [
            f"Assets {direction} as a result of {flow} and {market}",
            f"{flow} and {market} both {effect} assets",
            f"Assets {direction} due to {flow} and {market}",
        ]
    else:
        large, small = (flow, market) if abs(f) > abs(p) else (market, flow)
        choices = [
            f"{large} outweighed {small}",
            f"Assets {direction} as {large} outweighed {small}",
            f"{large} more than offset {small}",
            f"{small} partially offset {large}",
        ]
    return [s[0].upper() + s[1:] + "." for s in choices]


def make_prompt(row, mode):
    if mode != "Constrained":
        return report_prompt(row, mode == "Guided")
    facts = {
        "net_investor_flows_chf": int(row.flows),
        "market_pnl_chf": int(row.pnl),
        "change_in_aum_chf": int(row.closing - row.opening),
    }
    return (
        "Select the clearest approved sentence for a monthly fund report. "
        "Copy one choice verbatim, without figures or extra claims. "
        'Return JSON with one string field "sentence".\n'
        + json.dumps({"facts": facts, "choices": allowed_sentences(row)})
    )


def matches_pattern(text, row):
    # Do not strip words or punctuation that could change the claim.
    normal = " ".join(text.split()).casefold().removesuffix(".")
    # Allow an optional attribution after the flow label, with the same meaning.
    flow, _ = labels(row)
    for approved in allowed_sentences(row):
        base = approved.casefold().removesuffix(".")
        if normal in (base, base.replace(flow, flow + " from investors")):
            return True
    return False


def report_flags(text, row):
    flags = screen_draft(text, row)
    if not matches_pattern(text, row):
        flags.append("The sentence is outside the approved explanations. It needs review.")
    return flags
