# Hummingbot #5994 stateful hedge funding witness

The pinned V1 strategy observes 1 BTC on KuCoin spot and 0.5 BTC on Binance spot from the publisher's seed fixture. It trades only the designated Binance BTCUSDT perpetual in this replay. The seeded short starts at −1 BTC. The original Bybit testnet YAML uses different connectors and supplies no portfolio quantities. [Pinned strategy](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy/hedge/hedge.py) · [Publisher test](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/test/hummingbot/strategy/hedge/test_hedge.py)

| UTC session | Modeled fills | Ending perp size | Funding on exposure added after the seed | Fee-inclusive incremental mark |
|---|---:|---:|---:|---:|
| 1 Sep 2026 | 2 sells | −1.501 BTC | +5.42689385 USDT | +542.75679130 USDT |
| 1 Oct 2026 | 2 sells | −1.501 BTC | +4.84631950 USDT | −670.36793220 USDT |
| 1 Nov 2026 | 1 sell | −1.500 BTC | +7.79405141 USDT | −433.42529859 USDT |

Each replay processes 1,439 minute decisions and confirms quote capacity using the prior archive receipt at a declared 100 ms order latency. The two spot inventories are held fixed. No session reverses the added short exposure. The marked amounts use the final observed ask and subtract modeled regular-taker fees while crediting the recorded funding on the additional hedge. They give no whole-portfolio P&L or completed trade count. [Binance fee tariff](https://www.binance.com/en/vip-institutional-services) · [Funding history schema](https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History)

To reproduce, stage the pinned inputs via the [Round66 evidence and input manifest](../nonpine-round66-hummingbot-hedge-5994.json). Keep its public quote set in a separate scratch folder supplied as `--round66`. In the new scratch folder, place the same pinned source inputs, `verify_hedge5994.py` from Round66 and the new script files. Retrieve the additional quote files under their recorded filenames. Save the three funding responses from the scenario URLs as sep-funding-BTCUSDT.json, oct-funding-BTCUSDT.json and nov-funding-BTCUSDT.json. The replay depends on pandas, Pydantic and PyYAML. The pinned fee estimator source belongs at `binance_perpetual_utils.py` in the same folder. Preserve the original inputs or check against their SHA-256 digests.

Run `python replay_5994_inventory_funding.py --round66 <old-scratch>`, `python independent_verify_5994_funding.py --round66 <old-scratch>` and `python assemble_5994_funded_witness.py` in the new folder. The last command checks the deterministic companion against the three replay outputs.
