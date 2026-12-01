# FMZ #5004 historical replay with recorded Binance trade evidence

The original HatiKO Envelopes 1.0 logic was replayed on Binance BTC and ETH USDT perpetuals over the FMZ publisher's October 23 to November 22, 2023 window (UTC+8). Each market had its own 50,000 USDT starting equity. The entry and exit rules use confirmed hourly data, with the original three-hour OHLC4 average and 4%, 7%, and 10% price channels. BTC matches the saved contract. The original author permits other crypto pairs and the ETH replay keeps the same inputs. [Original TradingView publication](https://www.tradingview.com/script/QVIOQozI-hatiko-envelopes/) · [FMZ strategy and sample settings](https://www.fmz.com/strategy/433004)

| Market | Closed lots | Net win rate | Price P&L | Trading fees | P&L after fees | Funding | Net P&L | Closed equity drawdown | Hourly marked drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 6 | 66.67% | +1,013.1368 | 165.595329 | +847.541471 | +14.744641 | +862.286112 | 2,059.985273 (4.1200%) | 6,675.526599 (12.7289%) |
| ETHUSDT | 5 | 80.00% | +1,105.55119 | 113.790162 | +991.761028 | +54.500405 | +1,046.261433 | 736.453023 (1.4428%) | 1,418.840367 (2.7687%) |

All amounts are in USDT. Three BTC lots closed simultaneously using one recorded quote's combined capacity. The closed equity curve updates those three closes together. The marked drawdown includes price moves of open lots at each hourly mark and can miss intrahour extremes.

## Execution and independent checks

- Resting orders are matched at their specified price only when a later recorded same-side trade passes the price and its unused quantity covers the whole lot. This is a modeled fill with tape evidence. The historical passive queue position remains unknown.
- A source market close uses the first available recorded quote with enough combined displayed size within 30 seconds. Both Binance transaction and event timestamps must be after the hourly decision. A competing attached exit freshly repriced on an existing market-close signal cannot receive maker credit. The BTC combined buy of 4.458 BTC is supported by 4.723 BTC displayed at the 34,071.10 ask. The ETH November 10 close was verified from an actual ask after the hourly boundary.
- The fee basis is Binance's documented general regular-user example of 0.02% maker and 0.05% taker. This is an explicit replay assumption. Funding rates and times are exchange records. Settlement marks use the public REST value where available and the official hourly mark open for missing October values.
- An independent verifier reads each witness directly from the checksummed compressed exchange file, checks price direction and volume, reconstructs initial size and SMA thresholds, and recomputes fee and funding postings. It verifies each of the 720 hour-end equity samples per asset and confirms that every lot closes within the window.

[TradingView Pine v4 broker semantics](https://www.tradingview.com/pine-script-docs/v4/essential/strategies/) · [Binance public archives](https://github.com/binance/binance-public-data) · [Binance fees](https://www.binance.com/en-AU/support/faq/detail/360033544231) · [Binance funding history](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

The native FMZ sample still lacks a detailed export establishing its execution and fee rules. That sample remains separate from this replay. These historical results support one small preset period, with no out-of-sample performance inference.

## Reproduce

Provide the adjacent Round 89 scratch package with data staged and its canonical report rebuilt. If keeping the Round 89 package elsewhere, point the R89_ENVELOPE_PATH environment variable to its directory.

1. `python stage_tapes_5004_r90.py aggTrades 2023-10-23 2023-10-24 2023-11-09 2023-11-14`
2. `python stage_tapes_5004_r90.py bookTicker 2023-10-24 --market BTCUSDT`
3. `python stage_tapes_5004_r90.py bookTicker 2023-11-10 --market ETHUSDT`
4. `python stage_tapes_5004_r90.py aggTrades 2023-11-10 --market ETHUSDT`
5. `python replay_tape_5004_r90.py`
6. `python verify_tape_5004_r90.py`
7. `python build_tape_5004_r90.py`
