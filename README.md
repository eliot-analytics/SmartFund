# SmartFund

SmartFund is a monthly reporting prototype for an asset management team. It combines a Streamlit dashboard, a question interface backed by SQLite and an experiment in generating financial commentary with a local language model.

**Why did assets rise when investment returns were negative?** In December 2025, investors added CHF 48.65 million net across the ten fictional funds. Market losses reduced assets by CHF 0.92 million. The portfolio closed at CHF 3,175.02 million, up CHF 47.73 million.

![December 2025 portfolio totals, closing assets and net investor flows](docs/monthly-review.png)

## Run locally

The project includes 240 synthetic records in whole CHF for January 2024 through December 2025. It uses Python, pandas, SQLite, Plotly and Streamlit. From the project folder on macOS, use Python 3.12 and run the following commands. If your environment already has the dependencies, start with the database build.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python build_database.py
python -m streamlit run app.py
```

Open [the local dashboard](http://127.0.0.1:8501) or use the URL printed in the terminal. Press Control+C in that terminal to stop the app.

For local AI features, open Ollama and download the model once with `ollama pull qwen2.5:3b`. The app sends requests to Ollama on 127.0.0.1 port 11434. No cloud API key is required. Without Ollama, the dashboard, example questions and offline tests still work. Generating fresh drafts requires the model.

## Try a monthly review

1. In **Monthly review**, select Alpine Equity and January 2024. Market gains of CHF 25 million on CHF 500 million of opening assets imply a 5% return under the month-end flow assumption. CHF 10 million in net withdrawals limited AUM growth to 3%.
2. In **Ask SmartFund**, ask “Which three funds had the largest net outflows in December 2025?” Only Jura Multi-Asset had net withdrawals, so the result contains one fund. Then ask “What about November 2025?” The assistant carries over the ranking and returns three funds. Expand **Verify the SQL and parameters** to inspect the calculation.
3. In **Reports & tests**, generate a monthly draft. Compare the explanation with the financial data before approving an export.

![Follow-up question for November 2025 with three negative flows and an option to inspect the SQL](docs/ask-smartfund.png)

## How the figures are checked

- Net flows equal subscriptions less redemptions. Expected closing assets equal opening assets plus net flows and market P&L.
- The import checks each reported close against that calculation and each subsequent opening against the prior close. The dashboard also checks the saved snapshot.
- Monthly investment return equals market P&L divided by opening assets, assuming month-end cash flows. AUM growth includes investor flows. Portfolio returns use aggregate market P&L divided by aggregate opening assets.
- The model can suggest a question type and a metric. Python validates the request and constructs a query from predefined expressions with bound parameters. The assistant reads SQLite in read-only mode. It covers one month at a time and does not provide forecasts or investment recommendations.

## Evaluating AI commentary

Two experiments produced 48 drafts across 24 distinct synthetic fund-months with Qwen 2.5 3B. Each experiment used 12 paired cases covering six combinations of flow, market and AUM direction.

| Experiment | Approach | Passed original wording check | Matched approved wording |
|---|---|---:|---:|
| First | Basic | 0/12 | — |
| First | Guided | 7/12 | — |
| Second | Guided | 6/12 | 1/12 |
| Second | Constrained | 12/12 | 12/12 |

**What changed after the first test?** Two Guided drafts passed the wording check while reversing the relative size of the drivers. In the second experiment, Python determined which effect was larger and supplied valid sentences. The constrained model chose a sentence and Python supplied the numbers.

An AI-assisted review found all 12 constrained explanations consistent with the second sample. Simply choosing the first Python sentence also worked in all 12 cases. These results support using Python for the calculations and keeping the model's role narrow. The sample excludes zero contributions and exact offsets. The wording checks alone cannot establish financial accuracy.

- [First evaluation and draft review](docs/SmartFund_evaluation.md) · [Raw Basic and Guided results](docs/evidence/basic_guided.json)
- [Second evaluation and limitations](docs/SmartFund_comparison.md) · [Raw Guided and Constrained results](docs/evidence/guided_constrained.json)

## Reproduce the checks

Run the offline suite with `python -m unittest discover -s tests -v`. It builds a temporary database, checks financial calculations and assistant responses, and rescores the saved drafts. Use `python analyse_funds.py --demo` to see how a simulated CHF 1 million error affects two months without changing the source file.

With Ollama running, use `python evaluate_prompts.py` for the first experiment. For the second, open **Reports & tests**, expand **Compare prompts** and click **Run comparison**. Each experiment makes 24 local requests. Fresh model output may vary. The saved evidence stays separate from new runs.

## Project files

| Location | Purpose |
|---|---|
| `app.py` | Streamlit interface and charts |
| `generate_data.py`, `data/funds.json` | Reproducible synthetic data and original inputs |
| `analyse_funds.py`, `build_database.py` | Reconciliation, continuity checks and SQLite import |
| `smartfund/store.py`, `smartfund/assistant.py` | Snapshot checks, question interpretation and SQL |
| `smartfund/reports.py`, `smartfund/comparison.py`, `evaluate_prompts.py` | Drafting, wording checks and paired evaluations |
| `tests/`, `docs/` | Offline tests, screenshots, evaluation notes and raw outputs |

This prototype was developed with AI assistance. All fund names and figures are fictional.
