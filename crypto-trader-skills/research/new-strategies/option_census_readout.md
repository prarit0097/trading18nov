# January–October 2026 options-volatility census

The unchanged four-coin rule produced **10 directed signals in 7,296 scheduled hours (0.137%)**. Nine occurred on February 5–6 and one occurred on March 8. There were five long and five short signals. The study covers 304 consecutive UTC days. The ten signals represent only three market dates.

| Month | All hourly decisions | Both indices rose | Cleared both volatility thresholds | Confirmed four-coin directions |
|---|---:|---:|---:|---:|
| January | 744 | 220 | 0 | 0 |
| February | 672 | 211 | 9 | 9 |
| March | 744 | 237 | 1 | 1 |
| April | 720 | 185 | 0 | 0 |
| May | 744 | 224 | 0 | 0 |
| June | 720 | 228 | 0 | 0 |
| July | 744 | 226 | 0 | 0 |
| August | 744 | 201 | 0 | 0 |
| September | 720 | 209 | 0 | 0 |
| October | 744 | 232 | 0 | 0 |
| **Total** | **7,296** | **2,173** | **10** | **10** |

For all ten clocks, each of the four Binance USD-M perpetuals supplied all 30 prior one-minute candles with the registered one-minute embargo. Every input pair required to evaluate BTC and ETH DVOL was available. The output includes direction, UTC timestamp, the latest external close, first open, return per asset, and both hourly DVOL closes. These are signal-formation prices. Account fills, fees, drawdown and net profit require separate Delta execution evidence. [Directed signals and prices](option_census_signals.json) · [Full hourly decision ledger](option_census_regimes.json)

Each monthly Binance archive was verified against its published SHA-256 before selecting bars. The portable archive stores the selected timestamps, prices, official source URLs and digests. The Deribit archive stores the public hourly replies verbatim with their source URLs and digests. [Binance public-data specification](https://github.com/binance/binance-public-data) · [Deribit endpoint specification](https://docs.deribit.com/api-reference/market-data/public-get_volatility_index_data)

Run `python -B option_census.py` and `python -B option_census_verify.py` in this directory. The second replay uses decimal arithmetic, squared thresholds and an independent return calculation to compare all 7,296 decisions and ten directions against the recorded results. [Protocol](option_census_protocol.md) · [Deribit inputs](option_census_dvol.json.gz) · [Binance inputs](option_census_binance.json.gz)
