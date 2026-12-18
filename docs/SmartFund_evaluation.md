# SmartFund | Monthly commentary evaluation

**Two of the seven Guided drafts that passed the automated checks contained contradictory explanations.** One further pass was ambiguous. A word match alone cannot establish which driver was larger.

## Test design

Qwen 2.5 3B generated one Basic and one Guided draft for each of 12 synthetic fund-months. The test covered six combinations of flow direction, market movement and AUM change, with two cases per combination. Temperature was zero. All 24 local calls completed.

Both prompts requested a short, number-free explanation. Guided also supplied the AUM direction and exact phrases the dashboard checks. A higher wording pass rate therefore measures compliance with this reporting format. It cannot establish independent financial reasoning. The small, deliberately balanced sample does not estimate performance across all months.

## Results

| Measure | Basic | Guided |
|---|---:|---:|
| Passed dashboard wording checks | 0/12 | 7/12 |
| Triggered the figures check | 12/12 | 2/12 |
| Financially consistent | 0/12 | 6/12 |
| Clear financial error | 11/12 | 5/12 |
| Unclear | 1/12 | 1/12 |

The financial assessment is an AI-assisted review of the raw drafts against the synthetic records. It covers direction, relative size, stated numbers and unsupported claims. Reasonable rounding is acceptable. An unclear judgment indicates ambiguous wording or number formatting. These judgments are separate from the dashboard's automated labels.

| Guided result | Consistent | Error | Unclear |
|---|---:|---:|---:|
| PASS | 4 | 2 | 1 |
| HOLD | 2 | 3 | 0 |

## Example for regression testing

In May 2024, Alpine Equity had CHF 6,424,899 in net outflows and CHF 4,705,781 in market gains. AUM fell by CHF 1,719,118. Guided passed the wording checks but reversed which effect was larger.

A suitable report sentence would be “Net outflows of CHF 6.42 million outweighed market gains of CHF 4.71 million, reducing AUM by CHF 1.72 million.”

## Follow-up design

Have Python compute the direction and dominant driver before asking the model to write. When flows and markets have opposite signs, compare their absolute sizes. When their signs match, both effects reinforce each other. Treat ties and zero flows separately.

Use these cases as regression tests. Apply the revised prompts to a fresh set of fund-months, hide prompt labels during financial review, and record both wording compliance and factual errors. Retain analyst review before export.

The [second experiment](SmartFund_comparison.md) tested constrained wording on a separate sample.

## Evidence for all 24 drafts

All amounts below are in whole CHF. For each record, net flows plus market P&L equal the change in AUM. The figures were checked against the project’s synthetic data generator.

### 1. Cedar Real Estate · 2024-02

Net flows **-2,293,526** · Market P&L **+4,230,558** · Change in AUM **+1,937,032**

**Basic · HOLD · Error**

> The change in assets under management increased by 193,703.2 CHF, reflecting positive market performance contributing to a gain of 423,055.8 CHF, despite investor flows outflowing by 2,293,526 CHF.

The AUM change and market gain are each a tenth of their actual amounts. The outflow is correct.

**Guided · PASS · Consistent**

> Assets rose as market gains outweighed net outflows from investors.

Market gains exceeded net withdrawals.

### 2. Jura Multi-Asset · 2024-02

Net flows **+1,662,999** · Market P&L **-6,255,727** · Change in AUM **-4,592,728**

**Basic · HOLD · Error**

> The change in assets under management (AUM) of -459,272.8 CHF was influenced by investor flows outflow of 166,299.9 CHF and market performance loss of 625,572.7 CHF.

The draft reverses the flow direction and understates the magnitudes by a factor of ten.

**Guided · HOLD · Error**

> Assets fell due to larger market losses outweighing net outflows from investors.

The fund received net inflows. Market losses exceeded those inflows.

### 3. Alpine Equity · 2024-05

Net flows **-6,424,899** · Market P&L **+4,705,781** · Change in AUM **-1,719,118**

**Basic · HOLD · Error**

> The change in assets under management decreased by 1.7 million Swiss Francs due to investor outflows and market performance losses.

The fall of CHF 1.7 million is a reasonable rounding. The draft calls a market gain a loss.

**Guided · PASS · Error**

> Assets fell due to net outflows from investors and market gains, with the latter having a larger impact as they outweighed the negative effect of the former.

The draft says gains outweighed outflows even though assets fell. Outflows exceeded gains by CHF 1,719,118.

### 4. Lake Bonds · 2024-03

Net flows **+5,476,071** · Market P&L **-1,442,033** · Change in AUM **+4,034,038**

**Basic · HOLD · Error**

> The change in assets under management, considering investor flows and market performance, was positive by 403,403.8 CHF. Investor flows contributed positively, while market performance had a slight negative impact of 144,203.3 CHF.

Both the reported change and market loss are a tenth of the actual amounts.

**Guided · HOLD · Consistent**

> Assets rose due to net inflows from investors outweighing market losses, resulting in a net gain of 4034038 CHF.

Inflows exceeded losses and CHF 4,034,038 is correct. The model broke the rule against figures.

### 5. Lake Bonds · 2025-06

Net flows **+2,823,263** · Market P&L **+1,803,038** · Change in AUM **+4,626,301**

**Basic · HOLD · Error**

> The change in assets under management increased by 462,630 Swiss Francs due to positive market performance contributing 180,303 Swiss Francs and investor flows adding 282,326 Swiss Francs to the portfolio.

The change and both drivers are roughly a tenth of their correct values.

**Guided · PASS · Error**

> Assets under management rose due to net inflows from investors and market gains, with the combined effect of these two factors outweighing the slight decrease in assets under management.

Both drivers increased AUM. The draft invents an additional decrease.

### 6. Cedar Real Estate · 2025-12

Net flows **+4,921,048** · Market P&L **-11,795,765** · Change in AUM **-6,874,717**

**Basic · HOLD · Error**

> The change in assets under management (AUM) of -687,471 CHF was influenced by investor outflows totaling 4,921,048 CHF, which outweighed the positive market performance gain of 1,179,576 CHF.

Both drivers are reversed. The draft also understates the AUM decline and market loss by a factor of ten.

**Guided · HOLD · Error**

> Assets fell due to larger market losses outweighing net outflows from investors.

The fund had positive net flows. Market losses exceeded the inflows.

### 7. Cedar Real Estate · 2024-04

Net flows **-3,009,979** · Market P&L **+9,434,507** · Change in AUM **+6,424,528**

**Basic · HOLD · Error**

> The change in assets under management increased by 642,452.8 CHF, reflecting positive market performance of 943,450.7 CHF and investor flows of -3,009,979 CHF.

The AUM change and market gain are each a tenth of their actual amounts.

**Guided · PASS · Consistent**

> Assets under management rose as market gains outweighed net outflows from investors.

Market gains outweighed the outflows.

### 8. Summit Small Cap · 2025-11

Net flows **+1,729,005** · Market P&L **-585,322** · Change in AUM **+1,143,683**

**Basic · HOLD · Error**

> The change in assets under management increased by 114,368.3 CHF, reflecting positive market performance contributing to a positive PNL of -58,532.2 CHF and investor flows of 172,900.5 CHF.

The draft understates amounts by a factor of ten and describes a market loss as positive.

**Guided · HOLD · Error**

> Assets rose due to net inflows from investors outweighing market losses, resulting in a net gain of 114,368.3 CHF in assets under management.

The direction is right, but CHF 114,368.3 is a tenth of the correct increase.

### 9. Glacier Income · 2025-01

Net flows **-2,905,243** · Market P&L **+345,348** · Change in AUM **-2,559,895**

**Basic · HOLD · Error**

> The change in assets under management decreased by 255,989.50 CHF due to investor outflows of 2,905,243 CHF outweighing market performance gains of 345,348 CHF.

The two drivers are right, but the size of the fall is understated by a factor of ten.

**Guided · PASS · Unclear**

> Assets fell due to net outflows from investors and the market gains, leading to a combined effect of a decrease in assets under management.

The draft names both drivers and the correct net direction, but could imply gains contributed to the fall. Outflows outweighed gains.

### 10. Jura Multi-Asset · 2024-09

Net flows **-3,201,246** · Market P&L **-594,236** · Change in AUM **-3,795,482**

**Basic · HOLD · Unclear**

> The change in assets under management was negatively impacted by investor outflows and poor market performance, resulting in a total decrease of -379,5482 CHF.

The directions are right. The amount “-379,5482” has ambiguous formatting. The correct decline is CHF 3,795,482.

**Guided · PASS · Consistent**

> Assets fell due to net outflows from investors and market losses, resulting in a combined effect of a decrease in assets under management.

Outflows and market losses both reduced assets.

### 11. Summit Small Cap · 2024-06

Net flows **+1,600,595** · Market P&L **+2,718,764** · Change in AUM **+4,319,359**

**Basic · HOLD · Error**

> The change in assets under management increased by 431,935.9 CHF due to positive market performance contributing 2,718,764 CHF and investor flows adding 1,600,595 CHF to the portfolio.

Both driver amounts are right, but the increase is understated by a factor of ten.

**Guided · PASS · Consistent**

> Assets under management rose due to net inflows from investors and market gains, with the combined effect of these two factors resulting in a significant increase in total assets.

Both drivers increased assets. Omit “significant” unless a threshold is defined.

### 12. Orchard Growth · 2024-09

Net flows **-5,620,963** · Market P&L **-1,413,839** · Change in AUM **-7,034,802**

**Basic · HOLD · Error**

> The change in assets under management decreased by 703,480 Swiss Francs due to negative investor flows and market performance losses.

The decline is roughly a tenth of the correct magnitude.

**Guided · HOLD · Consistent**

> Assets fell due to net outflows from investors and market losses, with the combined effect being more significant than the market losses alone.

Both drivers reduced assets. Repeating “market losses” triggered a wording hold.
