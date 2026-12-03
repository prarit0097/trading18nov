# Did insufficient margin hide a profitable quarterly-premium signal?

Increasing hypothetical starting cash from $136.80 to $1,000 made **295 previously vetoed historical production baskets priceable** across the two 2025 periods. Sixty-three were profitable after costs. Across those individually funded baskets the strategy earned **$18.0138 gross** and lost **$505.4206 after modeled fees and execution drag**. More margin admitted both winners and losers. It did not rescue this rule on the studied production prices. [Fixed sensitivity](calendar_cash_protocol.md) · [Reproducible results](calendar_cash_results.json)

| Production period | Proposals | Original priceable at $136.80 | Priceable at $1,000 | Wins at $1,000 | Gross USD | Net USD | Stressed net USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Sep 1–15, 2025 | 126 | 0 | 124 | 18 | −10.10 | −258.55 | −382.78 |
| Nov 1–15, 2025 | 172 | 0 | 171 | 45 | +28.11 | −246.87 | −384.36 |
| Nov 11–20, 2026 | 121 | 116 | 116 | 26 | −17.75 | −116.33 | −165.62 |
| Nov 22–Dec 1, 2026 | 102 | 88 | 88 | 12 | −23.36 | −93.33 | −128.32 |

The experiment changed cash alone. Four coins, three contracts each, 80% available margin, 5× leverage ceiling, $10 per leg and $30 daily risk limits remained part of the model. Each row above resets account state at each signal. When the $1,000 account actually had to carry losses and respect the daily cap, September 2025 settled 92 baskets before the end of the block and lost $194.96, with a $196.49 peak-to-trough drawdown. November 2025 suspended after 68 settlements and one unknown exit, so its terminal P&L is unknown. No testnet candles were available in either 2025 block at either cash setting. In the two 2026 testnet blocks the same 24 and four standalone baskets were priceable with either balance. No demo deposit, margin-setting update or order was involved. [Original calendar study](calendar_impulse_readout.md) · [Independent coverage check](holdout_calendar_readout.md)
