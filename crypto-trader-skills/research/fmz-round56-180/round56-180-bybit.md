# FMZ #180 authored VWAP and BitMEX liquidation historical scenario

FMZ published the source under [strategy 182656](https://www.fmz.com/strategy/182656). The HTML bootstrap recovers the numeric defaults and its JavaScript body matches the pinned catalogue. The inherited Markdown prints 0 and 1 as Booleans. The executable defaults are `start_balance=0`, `long_qty=1`, `short_qty=1`, `maxPosition=500000`, `take_profit=45`, `trailing_profit=1`, `stop_loss=9`, both VWAP offsets 2.5%, `GG=3` and `stop_step=3600`.

The program samples the Bybit inverse BTCUSD perpetual and consumes the oldest buffered message from the all-symbol BitMEX liquidation websocket. Only the first row of each `insert` can trigger when it is XBTUSD with strictly more than 250,000 contracts and the Bybit last price is outside the corresponding VWAP band. The 1m candle used by VWAP includes only prints available at the simulated poll. The ATR estimate and 5m chart calls affect reporting and plots. The source's trailing logic evaluates inside its active initial-profit gate and uses the full held size for its market close. [Primary FMZ source](https://www.fmz.com/strategy/182656) · [FMZ websocket read semantics](https://www.fmz.com/syntax-guide/struct/otherstruct/dial-return) · [FMZ Bybit connector](https://www.fmz.com/syntax-guide/exchanges/cex/bybit)

The named research scenario runs the unchanged JavaScript with 1000 initial 1m records, treating the older FMZ backtest documentation as the preload convention. A 200-record cold-start control runs the same code over the same tapes. Each scope accumulates new bars as the run proceeds and honors the source's one-row splice when `records.length > 1440`. The author supplied no saved backtest header, legacy Bybit cache capture, initial strategy launch clock or observed FMZ-to-venue latency. A 600 ms exact polling phase, ideal immediate host response, initially flat one-way inverse position, 1 BTC research collateral and continuous connection during each scope are scenario assumptions. The author `start_balance=0` parameter affects logged profit, with research collateral set separately. [Historical FMZ record semantics](https://www.fmz.com/bbs-topic/5447) · [FMZ current record semantics](https://www.fmz.com/lang/en/syntax-guide/fun/market/exchange.getrecords)

Public Bybit dumps supply the previous UTC day's trade warmup. Tardis archives supply local-arrival time and source time for same-day Bybit prints, quotes, incremental L2 and derivative marks. Tardis's raw BitMEX minute streams preserve packet boundaries, action and row order. The receipt binds every input hash and the payloads remain reproducible from the public providers. [Bybit public trading history](https://public.bybit.com/trading/BTCUSD/) · [Tardis Bybit data](https://docs.tardis.dev/historical-data-details/bybit) · [Tardis BitMEX data](https://docs.tardis.dev/historical-data-details/bitmex) · [Tardis minute feeds](https://docs.tardis.dev/api/http-api-reference)

Orders are hypothetical market fills against the latest causal observed opposite-side L2 and consume its recorded size once per level revision. The same tape supplies mark equity. Position P&L uses inverse BTC settlement and an inverse-weighted entry basis. Modeled taker costs apply 0.075% per side with unrounded BTC arithmetic. No funding occurs while a position is held within these windows. [Bybit market orders and 0.075% fees](https://www.bybit.com/en/learn/strategies/how-to-trade-bitcoin) · [Bybit inverse contract formula](https://www.bybit.com/en/learn/trading/how-to-trade-inverse-perpetuals) · [Bybit one-way position semantics](https://www.bybit.com/en/learn/bybit-guide/close-a-trade)

The archived July packet at `06:46:06.7948137 UTC` contains a 24,200-contract XBTUSD Sell at `data[0]` and a 320,400-contract Sell at `data[1]`. The source rejects this packet's signal despite the 1000-bar VWAP being more than 2.5% above the Bybit last. Flattening the array to normalized rows produces a false entry. Later large rows in the same surge are `update` messages. July stayed flat in both scenarios.

The March 1 first-hour diagnostic produced three 1-contract short entry fills at 45,827.5, 46,258.5 and 46,452. The first-hour window ended short 3 and yielded no realized win-rate sample. The extended March scenario below keeps its same cold start and permits natural source exits before 07:30 UTC. The two dates were chosen for archived liquidation coverage and therefore are exploratory.


## Replay outcome

| Scenario (UTC) | Initial 1m records | Market fills | Closed positions | Fee-after win rate | Gross BTC | Fees BTC | Net BTC | Peak-to-trough BTC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2021-03-01 00:00–07:30 | 1000 | 4 | 1 | 1/1 | 0.00000012101081 | 0.00000009754007 | 0.00000002347074 | 0.00000074642203 |
| 2021-07-01 06:40–07:20 | 1000 | 0 | 0 | No closes | 0 | 0 | 0 | 0 |
| 2021-03-01 00:00–07:30 | 200 | 0 | 0 | No closes | 0 | 0 | 0 | 0 |
| 2021-07-01 06:40–07:20 | 200 | 0 | 0 | No closes | 0 | 0 | 0 | 0 |

On March 1, the original trailing logic bought the full 3-contract short at the archived ask of $46,092 on `01:13:53.400 UTC`. The extended 1000-record run ended flat. The result is one aggregate closing order across three entries. All four matching bids or asks also appear in the quote archive. An independent pass computed mark equity at all 111,063 available raw mark updates in the extended scope. Independently verified private-read/network denial receipts were `ERR_ACCESS_DENIED` and `EACCES`.

The approximate net result was 2.35 satoshis against a peak-to-trough movement of 74.64 satoshis. The gross and fee arithmetic retain sub-satoshi precision for comparability. Actual execution delay, rounding and admission at the published historical minimum can matter at this size. This event-selected result provides no estimate of an out-of-sample win probability.

## Reproduction files

- `author-parameters.json` links author metadata, source document and unchanged executable body hashes. The public FMZ page extraction is in `extract_author.py`.
- `bybit-raw-provenance.json`, `bitmex-raw-provenance.json` and `bitmex-extended-provenance.json` list each public input URL and SHA-256.
- `stage.py` generates the 600 ms causal input from raw files. The March extension appends `--extended` to the stage command.
- `sandbox/replay.cjs` and `sandbox/replay-extended.cjs` implement the explicitly modeled legacy FMZ host around the exact `sandbox/authored.js`. `sandbox/sandbox.ps1` starts the existing Windows offline AppContainer.
- `verify.py` independently reconstructs decisions, raw FIFO, L2 top levels and inverse BTC settlement as Decimal. `verify_marks.py` checks every archived mark revision independently.
- Both short scenario runs and their 200-record controls reproduced byte for byte under AppContainer.
