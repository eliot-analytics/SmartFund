"""SmartFund | Monthly review, financial questions and report evaluation."""

import json
import sqlite3
from contextlib import closing
from html import escape
from http.client import HTTPException

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from smartfund.assistant import ASK_EXAMPLES, FIELDS, answer_question, plan_question
from smartfund.comparison import run_comparison
from smartfund.reports import (
    allowed_sentences,
    assemble_report,
    explain_month,
    local_draft,
    make_prompt,
    report_flags,
)
from smartfund.store import DATABASE, DETAIL, HISTORY, TOP_THREE, check_snapshot

st.set_page_config(page_title="SmartFund · Monthly review", layout="wide")
WIDE = (
    {"width": "stretch"}
    if tuple(map(int, st.__version__.split(".")[:2])) >= (1, 52)
    else {"use_container_width": True}
)

NAVY, GREEN, RED = "#163454", "#00796f", "#b44732"


def load_dashboard():
    # Read-only mode prevents an accidental edit or creation of an empty file.
    with closing(sqlite3.connect(DATABASE.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        df = pd.read_sql_query(DETAIL, db)
        check_snapshot(df)
        names = dict(zip(df.fund_id, df.fund_name))
        names["All"] = "All funds"
        title, fund_box, date_box = st.columns([2, 1, 1])
        title.markdown(
            '<div class="brand">SmartFund</div><div class="sub">MONTHLY REVIEW &nbsp; / &nbsp; SYNTHETIC DATA</div>',
            unsafe_allow_html=True,
        )
        fund = fund_box.selectbox(
            "Fund", ["All"] + sorted(df.fund_id.unique()), format_func=names.get
        )
        month = date_box.selectbox("Report month", sorted(df.month.unique(), reverse=True))
        fund_id = None if fund == "All" else fund
        history = pd.read_sql_query(HISTORY, db, params=(month, fund_id, fund_id))
        leaders = pd.read_sql_query(TOP_THREE, db, params=(month,))
    selected = df[df.month == month]
    if fund_id:
        selected = selected[selected.fund_id == fund_id]
    return history, leaders, selected, df


def metric(label, value, note, signed=False):
    colour = (GREEN if value >= 0 else RED) if signed else NAVY
    number = f"{value / 1e6:+,.2f}" if signed else f"{value / 1e6:,.2f}"
    return f"""<div class="tile"><div>{label}</div>
    <strong style="color:{colour}">{number}<small> M</small></strong>
    <div>{note}</div></div>"""


def plot(history, balance):
    """Fixed room for axis labels, with endpoints that follow the month filter."""
    dates = pd.to_datetime(history.month + "-01")
    fig = go.Figure()
    if balance:
        # A line without a shaded area can focus on the observed range.
        values = history.closing / 1e6
        pad = max((values.max() - values.min()) * 0.16, values.max() * 0.006, 0.05)
        fig.add_scatter(
            x=dates,
            y=values,
            mode="lines+markers",
            line=dict(width=2.7, color=NAVY),
            marker_size=6,
            hovertemplate="%{x|%b %Y}<br>CHF %{y:,.2f}M<extra></extra>",
        )
        fig.update_yaxes(range=[max(0, values.min() - pad), values.max() + pad])
    else:
        # Bars always start at zero, including when all flows are positive.
        fig.add_bar(
            x=dates,
            y=history.flows / 1e6,
            width=21 * 86400000,
            marker_color=[GREEN if n >= 0 else RED for n in history.flows],
            hovertemplate="%{x|%b %Y}<br>CHF %{y:+,.2f}M<extra></extra>",
        )
        fig.update_yaxes(rangemode="tozero")

    # Show up to four evenly spaced month labels, including the latest month.
    count = min(len(dates), 4)
    ticks = [dates.iloc[round(i * (len(dates) - 1) / max(count - 1, 1))] for i in range(count)]
    edge = pd.Timedelta(days=23)
    fig.update_layout(
        height=274,
        margin=dict(t=18, b=48, l=66, r=32),
        paper_bgcolor="white",
        plot_bgcolor="white",
        font=dict(family="Arial", color="#465c74", size=12),
        hoverlabel=dict(bgcolor=NAVY, font_color="white"),
        xaxis=dict(
            type="date",
            range=[dates.iloc[0] - edge, dates.iloc[-1] + edge],
            tickmode="array",
            tickvals=ticks,
            ticktext=[d.strftime("%b %y") for d in ticks],
            ticks="outside",
            ticklen=6,
            tickcolor="white",
            tickangle=0,
            showgrid=False,
            automargin=True,
        ),
        yaxis=dict(
            gridcolor="#e1e9ef",
            zerolinecolor="#93a9b8",
            tickformat=",.1f",
            ticks="outside",
            ticklen=6,
            tickcolor="white",
            nticks=6,
            automargin=True,
        ),
    )
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False}, **WIDE)


def comparison_panel():
    with st.expander("Compare prompts · 12 fixed fund-months"):
        st.write(
            "Guided writes a sentence. Constrained chooses among statements calculated by Python. "
            "Both use the same financial data and model settings."
        )
        st.caption(
            "24 local Ollama calls. This fixed sample excludes the initial 12 cases. "
            "Keep the tab open and wait before changing filters. Your database stays unchanged."
        )
        if st.button("Run comparison"):
            st.session_state.pop("comparison", None)
            bar = st.progress(0)
            try:
                st.session_state["comparison"] = run_comparison(
                    lambda n, msg: bar.progress(n / 24, text=f"{n}/24 complete · {msg}")
                )
            except (OSError, HTTPException):
                st.error("Ollama did not respond. Check the local app and try again.")
            except (sqlite3.Error, pd.errors.DatabaseError, ValueError) as exc:
                st.error(str(exc))
        result = st.session_state.get("comparison")
        if result:
            n = result["complete_pairs"]
            st.write(f"{n} complete pairs. Excluded {12 - n} pairs with request errors.")
            if n:
                st.table(
                    pd.DataFrame(
                        [
                            {
                                "Prompt": m,
                                "Original wording check": f"{v['wording_pass']} / {n}",
                                "Approved sentence match": f"{v['pattern_match']} / {n}",
                            }
                            for m, v in result["summary"].items()
                        ]
                    ).set_index("Prompt")
                )
            st.caption(
                "These tests measure compliance. A correct paraphrase may fail the exact sentence check. "
                "Read the drafts before making any accuracy claim."
            )
            st.download_button(
                "Download comparison JSON",
                json.dumps(result, indent=2),
                file_name=f"SmartFund_comparison_{result['run_id']}.json",
                mime="application/json",
            )
            for case in result["cases"]:
                st.markdown(f"**{escape(case['fund'])} · {case['month']}**")
                st.caption(
                    f"CHF · flows {case['net_flows_chf']:+,}  /  market {case['market_pnl_chf']:+,}  /  AUM change {case['aum_change_chf']:+,}"
                )
                for m in ("Guided", "Constrained"):
                    st.text(
                        m + " — " + (case[m].get("draft") or case[m].get("error", "Unavailable"))
                    )


def review_panel(row, selected, period):
    fund = selected.iloc[0].fund_name if len(selected) == 1 else "All funds"
    scope = f"{fund} · {period}"
    with st.expander("AI monthly report · Local Ollama", expanded=True):
        st.caption(f"{scope} · Qwen 2.5 3B · Synthetic data")
        left, right = st.columns([2, 1])
        mode = left.radio("Prompt version", ["Constrained", "Guided", "Basic"], horizontal=True)
        prompt = make_prompt(row, mode)
        if st.checkbox("Show the exact prompt"):
            st.code(prompt, language="text")
        key = (scope, prompt, int(row.opening), int(row.closing))
        if st.session_state.get("report_key") != key:
            st.session_state["report_key"] = key
            st.session_state.pop("local_text", None)
            st.session_state.pop("confirmed", None)
        if right.button("Generate draft", type="primary"):
            st.session_state.pop("local_text", None)
            st.session_state.pop("confirmed", None)
            try:
                with st.spinner("Drafting on this computer…"):
                    st.session_state["local_text"] = local_draft(prompt)
            except (OSError, HTTPException):
                st.warning("Ollama did not respond. Open the Ollama app on this Mac and try again.")
            except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
                st.warning("Ollama returned an unexpected format. Try the Constrained option.")
            except ValueError as error:
                st.warning(str(error))
        text = st.session_state.get("local_text")
        if not text:
            st.caption(
                "Constrained uses Qwen to choose wording from a list calculated by Python. All modes require a matching sentence and human review before export."
            )
            return
        flags = report_flags(text, row)
        if flags:
            st.warning("Draft held for review. " + " ".join(flags))
            st.text(text)
            st.caption("Reference · " + allowed_sentences(row)[0])
            st.caption(
                "The dashboard above remains available. A valid paraphrase can also trigger a hold."
            )
            return
        report = assemble_report(text, row)
        st.write(report)
        st.caption(
            "Approved wording matched. Compare the explanation with the figures above before approval."
        )
        if st.checkbox("I checked the flow direction, market impact and figures.", key="confirmed"):
            content = f"SmartFund | {scope}\nSynthetic portfolio | Analyst-reviewed AI draft\n\n{report}\n"
            st.download_button(
                "Download reviewed report",
                content,
                file_name=f"SmartFund_{row.month}_{'all' if len(selected) > 1 else selected.iloc[0].fund_id}.txt",
                mime="text/plain",
            )


def ask_panel(all_rows, selected, current):
    names = dict(zip(all_rows.fund_id, all_rows.fund_name))
    selected_ids = selected.fund_id.tolist() if len(selected) == 1 else []
    context = (current.month, tuple(selected_ids), int(pd.util.hash_pandas_object(all_rows).sum()))
    if st.session_state.get("ask_context") != context:
        st.session_state["ask_context"] = context
        st.session_state["ask_history"] = []
    recent = st.session_state["ask_history"]
    st.subheader("Explore monthly fund data")
    st.caption(
        "Ask about one month from Jan 2024 to Dec 2025. Rankings cover all funds. A fund or month in your question overrides the filters."
    )
    examples = st.columns(3)
    question = None
    for col, title, example in zip(
        examples,
        ["Largest net outflows", "Explain Alpine Equity", "Best monthly return"],
        ASK_EXAMPLES,
    ):
        if col.button(title, help=example, **WIDE):
            question = example
    with st.form("ask_form", clear_on_submit=True):
        line, button = st.columns([5, 1])
        entered = line.text_input(
            "Your question",
            label_visibility="collapsed",
            placeholder=ASK_EXAMPLES[0],
            max_chars=300,
        )
        if button.form_submit_button("Ask", type="primary", **WIDE):
            question = entered.strip()
    if question is not None:
        try:
            with st.spinner("Interpreting the question and checking the database…"):
                plan = plan_question(
                    question,
                    current.month,
                    selected_ids,
                    names,
                    recent[0]["plan"] if recent else None,
                )
                result = answer_question(question, plan)
            recent.insert(0, result)
            del recent[6:]
        except (ValueError, sqlite3.Error, pd.errors.DatabaseError) as error:
            st.warning(str(error))
    if not recent:
        st.caption(
            "Try a question above. Qwen interprets your request locally. Python runs a read-only SQL query. No forecasts or recommendations."
        )
        return
    item = recent[0]
    st.caption("Latest answered question")
    st.text(item["question"])
    st.markdown(
        '<div class="review"><b>' + escape(item["answer"]) + "</b></div>", unsafe_allow_html=True
    )
    st.caption(item["heading"] + " · " + item["plan"]["source"])
    df = item["df"]
    if not df.empty:
        display = df.rename(columns={"fund": "Fund", **{k: v[0] for k, v in FIELDS.items()}})
        formats = {
            FIELDS[k][0]: ("{:+.2f}%" if k in ("return", "growth") else "{:,.0f}")
            for k in df.columns
            if k != "fund"
        }
        st.caption("Monetary amounts in CHF · A negative net flow indicates net withdrawals.")
        st.table(display.set_index("Fund").style.format(formats))
    with st.expander("Verify the SQL and parameters"):
        st.code(item["sql"], language="sql")
        st.code(json.dumps(item["params"]), language="json")
        st.caption(
            "Amounts in CHF. Net flows equal subscriptions less redemptions. Returns use opening AUM with month-end flows. Negative flows represent net withdrawals."
        )
    if len(recent) > 1:
        with st.expander("Previous answers"):
            for previous in recent[1:]:
                st.text(previous["question"])
                st.write(previous["answer"])
    st.caption(
        "To repeat a query for another month, try “What about November 2025?” Changing a dashboard filter clears this history."
    )
    if st.button("Clear questions"):
        st.session_state["ask_history"] = []
        st.rerun()


st.markdown(
    """
<style>
.stApp {background:#f5f8fa;color:#163454;color-scheme:light}
.block-container {padding-top:3.9rem;max-width:1400px}
.brand {font:700 34px/1.2 Georgia;color:#163454;letter-spacing:-1px}
.sub {font:600 11px/2 Arial;letter-spacing:1.5px;color:#00796f}
.review {border-left:3px solid #00796f;padding:8px 14px;color:#163454;background:#e7f2f2;
         font-size:15px;line-height:1.55;margin:0 0 5px}
[data-testid="stPlotlyChart"] {border-radius:12px;overflow:hidden}
.grid {display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:12px 0}
.tile {background:white;border:1px solid #dee6ec;border-radius:12px;padding:17px;
       color:#53667b;font-size:14px;font-weight:500}
.tile strong {display:block;font-size:clamp(21px,2.35vw,36px);letter-spacing:-1px;
              margin:5px 0;font-variant-numeric:tabular-nums}
.tile small {font-size:14px;letter-spacing:0}
.stApp [data-testid="stVerticalBlockBorderWrapper"] > div[style*="border: 1px"] {background:white}
.stApp h3,.stApp label p,.stApp [data-testid="stCaptionContainer"] p {color:#163454}
.stApp h3 {font-size:18px;padding:0 0 6px}
@media(max-width:800px){.grid{grid-template-columns:repeat(2,1fr)}}
</style>""",
    unsafe_allow_html=True,
)

try:
    history, leaders, selected, all_rows = load_dashboard()
except (sqlite3.Error, pd.errors.DatabaseError, ValueError) as err:
    st.error(f"Report on hold. {err}")
    st.write("Check the SmartFund folder and run this command in the terminal.")
    st.code("python build_database.py")
    st.stop()

current = history.iloc[-1]
growth = 100 * (current.closing - current.opening) / current.opening
performance = 100 * current.pnl / current.opening  # Flows occur at month-end.
change = current.closing - current.opening
cards = [
    metric("Closing AUM", current.closing, f"{growth:+.2f}% monthly growth"),
    metric("Net flows", current.flows, "Subscriptions less redemptions", True),
    metric("Market P&L", current.pnl, f"{performance:+.2f}% investment return", True),
    metric("Change in AUM", change, "Net flows plus market P&L", True),
]
period = pd.Timestamp(current.month + "-01").strftime("%B %Y")


def show_kpis():
    st.markdown('<div class="grid">' + "".join(cards) + "</div>", unsafe_allow_html=True)

    st.markdown(
        f'<div class="review"><b>{period}</b> &nbsp; · &nbsp; {explain_month(current)}</div>',
        unsafe_allow_html=True,
    )


overview_tab, ask_tab, report_tab = st.tabs(["Monthly review", "Ask SmartFund", "Reports & tests"])
with ask_tab:
    ask_panel(all_rows, selected, current)
with report_tab:
    show_kpis()
    review_panel(current, selected, period)
    comparison_panel()
with overview_tab:
    show_kpis()
    # Selecting an earlier month excludes any later data from the charts.
    left, right = st.columns(2)
    with left:
        st.subheader("Closing assets · CHF millions")
        plot(history, True)
    with right:
        st.subheader("Net flows · CHF millions")
        plot(history, False)

    if len(selected) > 1:
        st.subheader(f"Three largest funds by closing AUM · {current.month}")
        items = [
            f"<div class='tile'>{i}. {escape(row.fund_name)}<br><b>CHF {row.closing:,.0f}</b></div>"
            for i, row in enumerate(leaders.itertuples(), 1)
        ]
        st.markdown(
            '<div class="grid" style="grid-template-columns:repeat(auto-fit,minmax(210px,1fr))">'
            + "".join(items)
            + "</div>",
            unsafe_allow_html=True,
        )
        with st.expander("See the SQL behind this ranking"):
            st.code(TOP_THREE.strip(), language="sql")
            st.write("The question mark takes the report month you selected.")

    st.subheader("Monthly detail · CHF")
    detail = selected.sort_values("reported_closing_aum_chf", ascending=False).copy()
    detail["return_pct"] = 100 * detail.market_pnl_chf / detail.opening_aum_chf
    columns = {
        "fund_name": "Fund",
        "opening_aum_chf": "Opening AUM",
        "subscriptions_chf": "Subscriptions",
        "redemptions_chf": "Redemptions",
        "net_flow": "Net flows",
        "market_pnl_chf": "Market P&L",
        "reported_closing_aum_chf": "Closing AUM",
        "return_pct": "Return",
    }
    table = detail[list(columns)].rename(columns=columns)
    # Format only the display so sorting still compares numeric values.
    formats = {name: "{:,.0f}" for name in list(columns.values())[1:-1]}
    formats["Return"] = "{:+.2f}%"
    st.dataframe(table.style.format(formats), hide_index=True, **WIDE)
    st.caption(
        "Synthetic data · Returns assume month-end flows. Figures reflect the last saved SQLite import."
    )
    st.download_button(
        "Download selected records",
        detail.to_csv(index=False).encode("utf-8"),
        file_name=f"SmartFund_{current.month}_{'all' if len(detail) > 1 else detail.iloc[0].fund_id}.csv",
        mime="text/csv",
    )
