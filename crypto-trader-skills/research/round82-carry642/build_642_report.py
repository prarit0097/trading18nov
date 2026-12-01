from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from statistics import median
import json
import sys

ROOT = Path(__file__).resolve().parent
D = Decimal
DAY = datetime(2019, 11, 1, tzinfo=timezone.utc)
EXPIRY = DAY.replace(hour=8)
MINUTES = (450, 470, 478, 479, 480, 481, 485)
ASSETS = ("BTC", "ETH")
SOURCE = "https://www.fmz.com/strategy/157269"
PROVIDER = "https://api.coinmarketcap.com/v2/ticker/825/"
GATE = D(".015")
CLOSING = D(".001")
AGE = timedelta(seconds=5)

def timestamp(value):
    # datetime truncates the seventh fractional digit of the wire recorder's receipt timestamp.
    return datetime.fromisoformat(value)

def proofs(directory, data):
    metadata = {}
    for key, path in data.items():
        payload = (directory / path).read_bytes()
        metadata[key] = {"name": path, "sha256": sha256(payload).hexdigest(), "bytes": len(payload)}
    return metadata

def parse_feed(directory, lane, minute):
    name = f"tardis-{lane}-{minute}.body"
    begin = DAY + timedelta(minutes=minute)
    for row in (directory / name).read_text(encoding="utf-8").splitlines():
        if not row:
            continue
        capture_raw, payload = row.split(" ", 1)
        capture = timestamp(capture_raw)
        assert begin <= capture < begin + timedelta(minutes=1)
        wire = json.loads(payload)
        for item in wire.get("data", []):
            yield wire["table"], item["instrument_id"], capture, capture_raw, timestamp(item["timestamp"]), item

def security(asset, offset, lane):
    if lane == "spot":
        return asset + "-USDT"
    return asset + ("-USD-191101" if offset < 480 else "-USD-191108")

def latest(candidates, decision):
    index = bisect_right(candidates["captured"], decision)
    if not index:
        return None
    row = candidates["rows"][index - 1]
    # Gate both collector availability and native exchange freshness. Read ticker Last, as the source does.
    capture, native = row[0], row[2]
    if not decision - AGE <= native <= capture <= decision:
        return None
    return row

def opaque(*values):
    return [str(x) for x in values]

def measure_market(directory, quarters, daily):
    classes = Counter()
    markets = defaultdict(list)
    all_tickers = defaultdict(list)
    total = 0
    for lane in ("okex", "okex-futures", "index"):
        for minute in MINUTES:
            for channel, market, capture, capture_raw, native, item in parse_feed(directory, lane, minute):
                row = (capture, capture_raw, native, item)
                total += 1
                classes[(lane, market, channel)] += 1
                if channel in ("futures/trade", "futures/ticker", "spot/trade", "spot/ticker", "index/ticker"):
                    markets[(market, channel)].append(row)
                if channel in ("spot/ticker", "futures/ticker"):
                    all_tickers[market].append(row)
    ticker_series = {}
    for market, rows in all_tickers.items():
        rows.sort(key=lambda row: row[0])
        ticker_series[market] = {"rows": rows, "captured": [row[0] for row in rows]}
    market_evidence = {}
    for (market, channel), rows in sorted(markets.items()):
        first = min(rows, key=lambda x: x[0])
        last = max(rows, key=lambda x: x[0])
        marked = [row for row in rows if row[2] >= EXPIRY]
        fields = ("last", "price", "best_ask", "best_bid", "side", "size", "qty", "trade_id", "open_interest")
        def record(row):
            return {"received": row[1], "native": row[3]["timestamp"],
                    "fields": {field: row[3][field] for field in fields if field in row[3]}}
        market_evidence[market + ":" + channel] = {
            "records": len(rows), "on_or_after_expiry_native": len(marked),
            "first": record(first), "last": record(last),
        }
    market_measure = {}
    for asset in ASSETS:
        counts = Counter()
        worst = None
        minute_summary = {}
        for minute in MINUTES:
            begin = DAY + timedelta(minutes=minute)
            selected = quarters[begin.replace(minute=(begin.minute // 15) * 15)]
            fx_lo, fx_hi = (D(str(selected["quote"][k])) for k in ("low", "high"))
            daily_lo, daily_hi = (D(str(daily["quote"][k])) for k in ("low", "high"))
            counts["scheduled_pair_polls"] += 20
            part = Counter()
            for seconds in range(0, 60, 3):
                decision = begin + timedelta(seconds=seconds)
                spot = latest(ticker_series[security(asset, minute, "spot")], decision)
                future = latest(ticker_series[security(asset, minute, "futures")], decision)
                if spot is None or future is None:
                    part["missing_or_stale_tickers"] += 1
                    continue
                part["fresh_pairs"] += 1
                s, f = (D(row[3]["last"]) for row in (spot, future))
                ratio = f / s
                ret_lo, ret_hi = ratio / fx_hi - 1, ratio / fx_lo - 1
                daily_ret_lo, daily_ret_hi = ratio / daily_hi - 1, ratio / daily_lo - 1
                extreme = max(abs(ret_lo), abs(ret_hi))
                part["15m_range_possible_entry"] += int(extreme > GATE)
                part["daily_range_possible_entry"] += int(max(abs(daily_ret_lo), abs(daily_ret_hi)) > GATE)
                part["15m_range_possible_convergence"] += int(ret_lo <= CLOSING and ret_hi >= -CLOSING)
                if worst is None or extreme > D(worst["maximum_absolute_basis"]):
                    worst = {
                        "poll": decision.isoformat(), "spot_last": str(s), "future_last": str(f),
                        "spot_contract": spot[3]["instrument_id"], "future_contract": future[3]["instrument_id"],
                        "spot_receipt": spot[1], "future_receipt": future[1],
                        "spot_native": spot[3]["timestamp"], "future_native": future[3]["timestamp"],
                        "usd_per_usdt_range": opaque(fx_lo, fx_hi),
                        "signed_basis_range": opaque(ret_lo, ret_hi), "maximum_absolute_basis": str(extreme),
                        "exact_fx_must_be_below_or_above_for_entry": opaque(ratio / (1 + GATE), ratio / (1 - GATE)),
                    }
            counts.update(part)
            minute_summary[str(minute)] = dict(part)
        assert counts["fresh_pairs"] and counts["scheduled_pair_polls"] == counts["fresh_pairs"] + counts["missing_or_stale_tickers"]
        market_measure[asset] = {"counts": dict(counts), "minutes": minute_summary, "extreme": worst}
    return {
        "wire_rows": total, "selected_minute_offsets": list(MINUTES),
        "expiry_boundary_utc": EXPIRY.isoformat(),
        "counts_by_source_product_and_channel": {":".join(k): v for k, v in sorted(classes.items())},
        "market_markers": market_evidence,
        "screen_method": "Twenty source-spacing opportunities per selected minute. Source-defined ticker Last. Both market receipt and native time verified at UTC 3-second slots with a stated five-second maximum age. Use current CMC retrospective candle low/high as diagnostic FX envelopes only; no timestamped legacy response is assigned to any slot. The next expiry is substituted for front week only in the post-boundary screen, with exact raw instrument IDs retained.",
        "result": market_measure,
    }

def analyse():
    data = ROOT / "archive"
    archives = {
        f"{lane}-{minute}": f"tardis-{lane}-{minute}.body"
        for lane in ("okex", "okex-futures", "index") for minute in MINUTES
    }
    aux = json.loads((ROOT / "aux642.json").read_bytes())
    archives.update({n: n + ".body" for n in aux})
    hashes = proofs(data, archives)
    archive_meta = json.loads((ROOT / "archive642.json").read_bytes())
    for archive_key, record in hashes.items():
        expected = aux.get(archive_key) or archive_meta["tardis-" + archive_key]
        assert record["sha256"] == expected["sha256"], archive_key
    parse = lambda name: json.loads((data / (name + ".body")).read_bytes())
    quotes = parse("cmc-20191101-15m")["data"]["quotes"]
    quarters = {timestamp(q["timeOpen"]): q for q in quotes if q["timeOpen"].startswith("2019-11-01T")}
    assert len(quarters) == 96
    daily = parse("cmc-daily-20191101")["data"]["quotes"][0]
    assert timestamp(daily["timeOpen"]) == DAY
    oct_quotes = {timestamp(q["timeOpen"]): q for q in parse("cmc-20191001-15m")["data"]["quotes"]}
    capture = datetime(2019, 10, 1, 0, 17, 15, tzinfo=timezone.utc)
    prior_raw = (data / "prior-cmc-v2-20191001001715.body").read_bytes()
    prior_sha = sha256(prior_raw).hexdigest()
    assert prior_sha == "da60d621a93f1cc648f5530bd31a2e3e5b67478c8e48d2f3f6eeffe6e9bf521a"
    prior_provider = json.loads(prior_raw, parse_float=D)["data"]["825"]
    assert prior_provider["id"] == 825 and prior_provider["symbol"] == "USDT"
    actual_provider_price = prior_provider["quotes"]["USD"]["price"]
    hashes["prior-cmc-v2-20191001001715"] = {
        "name": "prior-cmc-v2-20191001001715.body", "bytes": len(prior_raw), "sha256": prior_sha,
        "url": "https://web.archive.org/web/20191001001715id_/https://api.coinmarketcap.com/v2/ticker/",
    }
    oct_row = oct_quotes[capture.replace(minute=15, second=0)]
    oct_prev = oct_quotes[capture.replace(minute=0, second=0)]
    def bounds(row):
        return tuple(D(str(row["quote"][key])) for key in ("low", "high", "close"))
    c_q, c_prev = bounds(oct_row), bounds(oct_prev)
    recent, historical = {}, {}
    for family in ASSETS:
        for label, output in (("recent", recent), ("2019", historical)):
            row = parse(f"my-okx-{family}-{label}")
            assert row["code"] == "0"
            output[family] = row["data"]
        assert len(recent[family]) == 3
        assert historical[family] == []
    market = measure_market(data, quarters, daily)
    normalized = json.loads((ROOT / "normalized642.json").read_bytes())
    matching_final_trade_ids = {}
    for family in ASSETS:
        key = family + "-USD-191101"
        normalized_data = normalized[key]
        total_bytes = (data / normalized_data["file"]).read_bytes()
        assert sha256(total_bytes).hexdigest() == normalized_data["sha256"]
        final = market["market_markers"][key + ":futures/trade"]["last"]
        same = [row for row in normalized_data["trades_near_boundary_2sec"]
                if row["id"] == final["fields"]["trade_id"]]
        assert len(same) == 1
        assert same[0]["price"] == final["fields"]["price"]
        assert same[0]["amount"] == final["fields"]["qty"]
        for proof_field, raw_field in (("timestamp", "native"), ("local_timestamp", "received")):
            raw = timestamp(final[raw_field])
            epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
            micros = (raw - epoch) // timedelta(microseconds=1)
            assert int(same[0][proof_field]) == micros
        matching_final_trade_ids[key] = same[0]
    assert market["wire_rows"] == 19120
    assert all(row["counts"]["15m_range_possible_entry"] == 0 for row in market["result"].values())
    assert market["market_markers"]["BTC-USD-191101:futures/trade"]["on_or_after_expiry_native"] == 3
    assert market["market_markers"]["ETH-USD-191101:futures/trade"]["on_or_after_expiry_native"] == 0

    return {
        "id": 642,
        "title": "OKEX期现对冲",
        "coverage": [[642, "Pending · exact CMC arrivals and attributable weekly futures settlement",
                      "Original spot and dated inverse weekly futures are observed around the 2019-11-01 expiry. Recovered public retrospective CoinMarketCap 15-minute archive. Across 67 fresh BTC/ETH ticker pairs, no entry met the 1.5% gate under retrospective 15-minute FX bounds. Source-executed roll controls show spot-only unwind or closing a successor position. Legacy quote receipts, a qualifying entry and attributable closed legs remain unverified. Win rate, before/after-fee P&L and drawdown are unmeasured."]],
        "results": [],
        "metrics": [],
        "source": {
            "publisher": SOURCE,
            "strategy_markdown_sha256": "15796d64a8ac503d51cc215f13c64e8ac0201746b10817f1b7e3133625634f6f",
            "original_quote_route": PROVIDER,
            "original_quote_field": "data.quotes.USD.price",
            "contract": "this_week inverse dated OKEx using Futures_OKCoin; BTC/ETH USD face values 100/10; 10x; 1.5% open gate and .1% convergence threshold",
            "clock": "Spot and future operations are serial. Source attempts 3-second polling spacing plus time spent reading inputs, settling outstanding orders, and processing the two legs. The archival frame does not assert that a real source session polled at these clock slots.",
            "gate_cost": "The source hardcodes 0.001 as a per-leg trading fee assumption on each of the two venues, so its four-leg estimate is 0.4%. This enters the threshold and supplies no public account fee or expiry fee proof.",
        },
        "provider_history": {
            "daily_Nov1_USD_per_USDT": dict(zip(("low", "high", "close"), opaque(*bounds(daily)))),
            "exact_Nov1_15m_intervals": len(quarters),
            "native_recovery": {name: item for name, item in aux.items() if name.startswith("cmc-")},
            "crypto2_endpoint_discovery": "https://github.com/sstoeckl/crypto2/blob/master/R/crypto_history.R",
            "known_Oct1_prior_capture_clock": capture.isoformat(),
            "known_Oct1_prior_capture_rate": str(actual_provider_price),
            "prior_captured_point_in_retrospective_same_bucket": c_q[0] <= actual_provider_price <= c_q[1],
            "oct1_same_bucket_low_high_close": opaque(*c_q),
            "oct1_preceding_bucket_low_high_close": opaque(*c_prev),
            "boundary": "The fine CMC series was built retrospectively, some candle endpoint times are later than decisions, and provider candle/schema timing does not establish HttpQuery response arrival. No candle value was assigned as the live conversion trigger.",
        },
        "dated_venue_wire_recovery": market,
        "normalized_trade_crosschecks": {"scope": "Separate downloadable Tardis daily CSV normalization of the same collector, complementary to the native wire. The last observed expiring trades agree in ID, price, size, native time and receipt.", "files": normalized, "matching_final_trade_ids": matching_final_trade_ids},
        "delivery_receipts": {
            "official_2019_notification": "https://www.okx.com/en-gb/help/launch-of-futures-contract-daily-settlement-and-adjustments-of-perpetual-swap-settlement-and-funding-time",
            "expiry_clock": "The historical exchange notice maintains Friday 08:00 UTC weekly settlement and distinguishes a three-times-daily perpetual funding change. It names BTC and ETH for the Aug 30 futures settlement migration.",
            "price": "No payable 2019 delivery receipt recovered. Final trade, mark, and sampled index prices represent different fields and cannot be called the delivery price. The exact contemporaneous sampling method and constituent tape were not verified.",
            "recent_positive_controls": recent, "date_filtered_2019_return": historical,
            "api_retention_document": "https://www.okx.com/docs-v5/en/#public-data-rest-api-get-delivery-exercise-history",
            "official_fee_reference": "https://www.okx.com/en-us/help/futures-trading-liquidation-mode-settings-and-fees-update",
            "cost_boundary": "Dated inverse settlement is a separate leg from perpetual funding. Different 2019 maker/taker schedules and liquidation regimes cannot identify the paid fees for an unknown account and lifecycle.",
        },
        "runtime_controls": json.loads((ROOT / "runtime642-roll.json").read_bytes()),
        "remaining_dependency": "Historical exact CMC input receipt at each source decision, a candidate divergence entry, two independently attributable historical fill/fee sequences, same-maturity closed or reconciled delivery and spot release. Native API mapping of historical account positions needs separate proof. No market interval, source fixture or trade print substituted for a closing cashflow.",
        "failed_index_attempts": {n: {"url": x.get("url"), "status": x.get("status"), "error": x.get("error")}
                                  for n, x in archive_meta.items() if n.startswith("cc-")},
        "input_proofs": hashes,
    }

if __name__ == "__main__":
    data = analyse()
    destination = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "fmz-native-round82-642-cmc-futures-delivery.json"
    destination.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    print("Raw recorded rows:", data["dated_venue_wire_recovery"]["wire_rows"])
    for asset, row in data["dated_venue_wire_recovery"]["result"].items():
        print(asset, row["counts"], "max 15m diagnostic basis", row["extreme"]["maximum_absolute_basis"])
    for key, row in data["dated_venue_wire_recovery"]["market_markers"].items():
        if "-191101:" in key:
            print(key, row["records"], row["on_or_after_expiry_native"], row["last"])
    print("Prior genuine CMC sample in retrospective 15-minute bucket:",
          data["provider_history"]["prior_captured_point_in_retrospective_same_bucket"])
    print(destination)
