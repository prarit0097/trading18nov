# FMZ #4831 liquidity strategy

The publisher's ETHUSDT screenshots show 50,000 USDT starting cash and a terminal short of 32.155 ETH. Its 1,551.47875 USDT open P&L and 1,839.22 mark imply an entry price of 1,887.47. The position notional divided by the recorded margin gives exactly 10× leverage. The reported closeout P&L, commissions, funding, and margin reconcile to free cash. The remaining open P&L reconciles to the reported 12,210.36071137 USDT account return. [FMZ strategy](https://www.fmz.com/lang/en/strategy/488896)

The final screenshot candle matches the Binance hour starting March 29, 2025 at 15:00 UTC. FMZ displays 23:00, establishing the UTC+08 offset for this sample. The original fill-level ledger and fee schedule are unavailable.

The portable replay uses the verified 50,000 USDT cash and 10% modeled margin under the UTC+08 decision calendar. Its public regular taker comparator is 0.05% per fill. Both markets have 2,112 hourly candles. The published hourly bars, minute-reconstructed bars, and targeted individual-trade repairs give identical fills and holdings in this model. Independently rebuilt FIFO lots, cash sizing, and funding reconcile. The code preserves every entry site and keeps the two final short positions marked separately. [Binance fees](https://www.binance.com/en-AU/support/faq/detail/360033544231)

| Contract | Net winners / closed lots | Gross USDT | After-fee USDT | Signed funding USDT | Closed net USDT | Closed net drawdown USDT |
|---|---:|---:|---:|---:|---:|---:|
| ETHUSDT | 130 / 306 | 27,711.40 | 10,508.98 | −33.68 | 10,475.30 | 15,762.96 |
| BTCUSDT | 118 / 314 | 11,318.20 | −4,208.29 | +19.73 | −4,188.56 | 11,922.35 |

The 10% margin test has more than 37,000 USDT headroom in both markets even at adverse hourly extrema. The source's conditional short breakout uses only sampled values from its locally evaluated five-bar window. Moving that expression to every bar changes the signal. The broker transcript verifies the original local-scope evaluation on the portable engine. [Pine conditional history](https://www.tradingview.com/pine-script-docs/errors/CW10003/)

The workbook's closed drawdown fraction uses 50,000 USDT starting capital. Actual historic funding uses the venue's rates and funding marks, with same-hour funding applied to the previous held position before market-open orders. Alternate timing and marked equity appear in the evidence. Funding is external to the model's sizing feedback. [Binance funding data](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

Keep the original source, price archives, checksums, screenshots, and funding captures in the referenced local research folders. The evidence includes their source links and hashes. To reproduce, run these scripts in order.

1. `python verify_fmz4831_prints_r86.py`
2. `python replay_fmz4831_r86.py`
3. `python verify_fmz4831_books_r86.py`
4. `python verify_fmz4831_raw_repair_r86.py`
5. `python assemble_fmz4831_report_r86.py`
