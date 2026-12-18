# SmartFund | Choosing a monthly reporting method

**Use Constrained for the AI demonstration and keep the Python summary as the reference.** In the second test, all 12 Constrained sentences reflected the financial data. Four Guided sentences made definite financial errors, including one that passed the original wording check.

## What changed

In the first experiment, Basic passed 0 of 12 wording checks and Guided passed 7 of 12. Two of those seven Guided passes contained clear financial errors. The dashboard therefore moved the decision about which driver dominated into Python.

In the second experiment, Guided wrote a sentence using the AUM direction and the names of both drivers. Constrained received three or four valid sentences prepared by Python and selected one. Both modes used Qwen 2.5 3B locally at temperature zero.

## Second experiment

| Measure | Guided | Constrained |
|---|---:|---:|
| Original wording check passed | 6/12 | 12/12 |
| Matched an approved sentence | 1/12 | 12/12 |
| Financially consistent and clear | 5/12 | 12/12 |
| Clear financial error | 4/12 | 0/12 |
| Conflicting currency notation | 2/12 | 0/12 |
| Ambiguous explanation | 1/12 | 0/12 |

The first two rows are automated tests. The last four are mutually exclusive judgments from an AI-assisted review of the raw drafts, with the prompt labels visible. The review considered direction, which driver was larger, stated amounts and units. A correct amount could violate the instruction to omit figures without changing the financial judgment.

The comparison used 12 synthetic fund-months distinct from the first 12. Two examples represented each of six non-zero combinations of flow direction, market direction and AUM change. All 24 requests completed. The figures reconciled to the original generator, and rerunning both checks reproduced the exported scores.

## What the checks missed

**Horizon Equity, April 2025.** Guided used the required terms but reversed their relative size. CHF 8,118,313 in withdrawals exceeded CHF 5,595,636 in gains, so AUM fell by CHF 2,522,677. The original check let the error through.

**Alpine Equity, May 2025.** Guided correctly said market gains outweighed net withdrawals. The approved wording check rejected the paraphrase. A sentence can fail that check and still be financially correct.

## Decision and limits

For the 12 tested cases, a fixed rule that selected the first approved sentence also gave a financially consistent explanation every time. Qwen selected that first option six times and a different valid option six times. This test demonstrates control over wording. It does not establish that the model improved accuracy over Python alone or that it can independently calculate returns.

For a recurring one-sentence summary, the Python reference avoids a model call. Keep the AI option for comparing wording, retain analyst approval for export and test whether reviewers prefer the selected wording in a blind comparison. The sample excludes zero contributions and exact offsets. The results do not establish a portfolio-wide error rate.

## Case review

The following amounts are in whole CHF. Each AUM change equals net investor flows plus market profit or loss. The quoted drafts are reproduced from the synthetic test output.

### 1. Jura Multi-Asset · 2025-05

Net flows **+1,189,658** · Market P&L **+5,457,092** · AUM change **+6,646,750**

**Guided · Currency issue**  
Wording check failed · Approved sentence unmatched

> Assets under management rose due to net inflows from investors and market gains, with the combined effect of these two factors totaling $6,646,750 CHF.

The amount and drivers are correct, but the draft pairs a dollar sign with CHF. Use one unambiguous currency label.

**Constrained · Consistent**

> Assets rose as a result of net inflows and market gains.

### 2. Cedar Real Estate · 2025-02

Net flows **-5,146,499** · Market P&L **+21,146,757** · AUM change **+16,000,258**

**Guided · Consistent**  
Wording check passed · Approved sentence matched

> Assets rose as market gains outweighed net outflows from investors.

Market gains exceeded net withdrawals. Both checks passed.

**Constrained · Consistent**

> Assets rose as market gains outweighed net outflows.

### 3. Glacier Income · 2025-06

Net flows **+2,331,727** · Market P&L **-933,973** · AUM change **+1,397,754**

**Guided · Error**  
Wording check failed · Approved sentence unmatched

> Assets rose due to net inflows from investors outweighing market losses, resulting in a net gain of 139,775 CHF under management.

The draft gives CHF 139,775. The fund gained CHF 1,397,754, about ten times the stated amount.

**Constrained · Consistent**

> Net inflows more than offset market losses.

### 4. Lake Bonds · 2025-04

Net flows **+514,160** · Market P&L **-244,203** · AUM change **+269,957**

**Guided · Consistent**  
Wording check failed · Approved sentence unmatched

> Assets rose as net inflows from investors outweighed market losses, leading to a gain of 269957 CHF in assets under management.

The CHF 269,957 increase is correct. The wording check rejected a number in a sentence that was supposed to omit figures.

**Constrained · Consistent**

> Net inflows more than offset market losses.

### 5. Alpine Equity · 2025-05

Net flows **-3,592,161** · Market P&L **+9,235,536** · AUM change **+5,643,375**

**Guided · Consistent**  
Wording check passed · Approved sentence unmatched

> Assets under management rose as market gains outweighed net outflows from investors.

Market gains exceeded withdrawals. “Assets under management” is an accurate paraphrase of “assets” here.

**Constrained · Consistent**

> Assets rose as market gains outweighed net outflows.

### 6. Horizon Equity · 2025-04

Net flows **-8,118,313** · Market P&L **+5,595,636** · AUM change **-2,522,677**

**Guided · Error**  
Wording check passed · Approved sentence unmatched

> Assets fell due to net outflows from investors and market gains, with the latter having a larger impact as they outweighed the former.

The original wording check passed this sentence. The draft says gains outweighed withdrawals, but net withdrawals were CHF 2,522,677 greater than gains.

**Constrained · Consistent**

> Net outflows more than offset market gains.

### 7. Alpine Equity · 2024-06

Net flows **-3,849,171** · Market P&L **-15,358,554** · AUM change **-19,207,725**

**Guided · Consistent**  
Wording check passed · Approved sentence unmatched

> Assets fell due to net outflows from investors and market losses, with the combined effect being a decrease in assets under management.

Both factors reduced AUM. The sentence is repetitive but financially correct.

**Constrained · Consistent**

> Assets fell as a result of net outflows and market losses.

### 8. Glacier Income · 2024-04

Net flows **-2,297,022** · Market P&L **-1,747,964** · AUM change **-4,044,986**

**Guided · Consistent**  
Wording check passed · Approved sentence unmatched

> Assets fell due to net outflows from investors and market losses, resulting in a combined effect of a decrease in assets under management.

Both factors reduced AUM. The longer sentence expresses the correct relationship.

**Constrained · Consistent**

> Assets fell as a result of net outflows and market losses.

### 9. Jura Multi-Asset · 2024-08

Net flows **-5,117,259** · Market P&L **+1,702,025** · AUM change **-3,415,234**

**Guided · Unclear**  
Wording check passed · Approved sentence unmatched

> Assets fell due to net outflows from investors and market gains, resulting in a combined effect of a decrease in assets under management.

The overall decrease is correct. The wording could suggest that gains contributed to the fall. Outflows outweighed gains.

**Constrained · Consistent**

> Net outflows more than offset market gains.

### 10. Orchard Growth · 2024-06

Net flows **+3,423,577** · Market P&L **+9,451,038** · AUM change **+12,874,615**

**Guided · Currency issue**  
Wording check failed · Approved sentence unmatched

> Assets under management rose due to net inflows from investors and market gains, with the combined effect of these two factors totaling $12,874,615 CHF.

The amount and drivers are correct, but the draft pairs a dollar sign with CHF.

**Constrained · Consistent**

> Assets rose as a result of net inflows and market gains.

### 11. Orchard Growth · 2025-04

Net flows **+2,709,507** · Market P&L **-10,883,470** · AUM change **-8,173,963**

**Guided · Error**  
Wording check failed · Approved sentence unmatched

> Assets fell due to larger market losses outweighing net outflows from investors.

The fund received CHF 2,709,507 in net inflows. The draft describes outflows. Losses exceeded those inflows.

**Constrained · Consistent**

> Market losses outweighed net inflows.

### 12. Horizon Equity · 2025-07

Net flows **+8,497,288** · Market P&L **-32,849,238** · AUM change **-24,351,950**

**Guided · Error**  
Wording check failed · Approved sentence unmatched

> Assets fell due to larger market losses outweighing net outflows from investors.

The fund received CHF 8,497,288 in net inflows. The draft describes outflows. Losses exceeded those inflows.

**Constrained · Consistent**

> Market losses outweighed net inflows.

## Reproduction

In the SmartFund directory, run `python -m streamlit run app.py` with the local Ollama service available. Open **Reports & tests → Compare prompts** and select **Run comparison**. The fixed seed 20261218 selects the same 12 cases on the same database. A rerun is a repeat test. New evidence requires a different sample.

This review covers the second run recorded on 18 December 2026, with the earlier experiment used as background. The raw model outputs can vary between installations.
