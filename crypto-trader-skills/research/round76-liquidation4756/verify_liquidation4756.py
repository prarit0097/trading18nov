"""Verify source routes, causal liquidation polling, and distinct BTC futures tapes."""

import argparse
from bisect import bisect_right
from collections import Counter
import csv
from datetime import UTC, datetime
from decimal import Decimal
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess

from bs4 import BeautifulSoup

from collect_liquidation4756 import MARKETS, PREFIX_END_US, PUBLISHER, REV, SAMPLE_US, SOURCE, SOURCE_SHA, sha


REPORT = "fmz-native-round76-4756-liquidation-reversal.json"
MANIFEST_SHA = "e5be5d704d1bdc21c33628cdc3ac07fd598df933693b222bcb4fc29ebde181dc"
SCRIPT_SHA = "2e1288878ceda613b9fedc505225188c2d67ef0583664b9f8cd7680fc5eba1e0"
GIT_SHA = "093b95a7462dbe1842d551f70eb97e2ef050697b"
PROBE = Path(__file__).resolve().with_name("probe_liquidation4756.cjs")


def iso(microseconds):
    return datetime.fromtimestamp(microseconds / 1_000_000, UTC).isoformat()


def source(folder):
    doc = (folder / "4756.md").read_bytes()
    assert sha(doc) == SOURCE_SHA
    assert hashlib.sha1(f"blob {len(doc)}\x00".encode() + doc).hexdigest() == GIT_SHA
    text = doc.decode()
    block = re.search(r"``` javascript\s+([\s\S]+?)\n```", text).group(1).strip()
    assert sha(block.encode()) == SCRIPT_SHA
    page = BeautifulSoup((folder / "fmz-323894.html").read_bytes(), "html.parser")
    preview = page.select_one("pre").get_text().strip()
    assert len(preview) > 500 and block.startswith(preview)
    assert [x.get("value") for x in page.select('input[role="spinbutton"]')] == ["0", "1", "15", "20", "-1", "-1", "3"]
    assert page.select_one('button[role="switch"]')["aria-checked"] == "false"
    assert {"swap", "0.4626,"}.issubset({x.get("value") for x in page.select("input")})
    assert "固定张数" in page.get_text()
    defaults = dict(openDistance=0, cancelOrderTime=1, tickPeriod=15, margin=20, buyMinute=-1, sellMinute=-1,
                    orderVolume=3, contractType="swap", qtyValueSequence="0.4626,", xbtApi=False, orderType=0)
    currencies = [e["currency"] for e in json.loads(re.search(r"^exchanges: (.+)", block, re.M).group(1))]
    overrides = json.loads(re.search(r"^args: (.+)", block, re.M).group(1))
    deps = sorted(set(re.findall(r"\$\.(\w+)\(", block)))
    assert deps == ["CancelAllOrder", "CloseAmount", "GetAmountPrecision", "GetPosByDirection", "GetPrecision", "GetPricePrecision"]
    assert block.count("stopProfitRate") == 1  # The embedded unconsumed argument.
    return block, currencies, defaults, overrides, deps


def stream(folder, manifest, name):
    data = (folder / name).read_bytes()
    assert sha(data) == manifest[name]["sha256"]
    if name.endswith(".gz"):
        data = gzip.decompress(data)
    rows = list(csv.DictReader(io.StringIO(data.decode())))
    clocks = [int(row["local_timestamp"]) for row in rows]
    assert clocks == sorted(clocks) and clocks[0] >= SAMPLE_US
    return rows, clocks


def poll(rows, stamp, field):
    seen, selected = 0, {}
    for elapsed in range(0, 86400, 16):
        end = bisect_right(stamp, SAMPLE_US + elapsed * 1_000_000, lo=seen)
        if end > seen:
            event = rows[end - 1]
            selected[elapsed] = {"side": event["side"].upper(), "liquidation_order_timestamp_us": int(event["timestamp"]),
                                 "arrival_us": int(event["local_timestamp"]), "price": event["price"], "amount": event["amount"],
                                 "discarded_in_same_buffer": end - seen - 1, "ordering_clock": field}
        seen = end
    return selected, seen


def evidence(folder):
    manifest_blob = (folder / "archive-manifest.json").read_bytes()
    assert sha(manifest_blob) == MANIFEST_SHA
    manifest = json.loads(manifest_blob)
    streams, selected, stats, witnesses, tickers = {}, {}, {}, {}, {}
    for family, (venue, symbol, _) in MARKETS.items():
        rows, arrivals = stream(folder, manifest, family + "-liquidations.csv.gz")
        assert all((r["exchange"], r["symbol"]) == (venue, symbol) for r in rows)
        streams[family] = rows
        live, consumed = poll(rows, arrivals, "capture receipt")
        engine_times = sorted(rows, key=lambda r: int(r["timestamp"]))
        venue_poll, _ = poll(engine_times, [int(r["timestamp"]) for r in engine_times], "exchange order timestamp")
        changed = sum(live.get(t, {}).get("arrival_us") != venue_poll.get(t, {}).get("arrival_us") for t in set(live) | set(venue_poll))
        selected[family] = live
        stats[family] = {
            "event_count": len(rows), "events_in_completed_polls": consumed, "nonempty_polls": len(live),
            "discarded_older_messages": consumed - len(live), "after_final_poll": len(rows) - consumed,
            "polled_sides": dict(Counter(v["side"] for v in live.values())),
            "polls_with_different_selected_event_if_venue_time_is_used": changed,
            "first_poll_elapsed_by_side": {key: next(t for t, e in live.items() if e["side"] == key) for key in ("SELL", "BUY")},
            "first_received_checksum_rows": rows[:2], "symbol": symbol,
        }
        quotes, quote_ts = stream(folder, manifest, family + "-quotes.csv")
        trades, trade_ts = stream(folder, manifest, family + "-trades.csv")
        witnesses[family], tickers[family] = {}, {}
        for t in range(16, (PREFIX_END_US - SAMPLE_US) // 1_000_000 + 1, 16):
            current = SAMPLE_US + t * 1_000_000
            q = quotes[bisect_right(quote_ts, current) - 1]
            trade = trades[bisect_right(trade_ts, current) - 1]
            assert Decimal(q["ask_price"]) > Decimal(q["bid_price"]) > 0
            assert int(trade["local_timestamp"]) <= current and int(q["local_timestamp"]) <= current
            tickers[family][t] = trade["price"]
            witnesses[family][t] = {"quote": q, "last_public_trade": trade, "poll_utc": iso(current)}
    overlap = set(selected["coin"]) & set(selected["linear"])
    stats["overlap"] = {"both_families_nonempty_polls": len(overlap),
                        "coin_only_polls": len(set(selected["coin"]) - set(selected["linear"])),
                        "linear_only_polls": len(set(selected["linear"]) - set(selected["coin"])),
                        "opposite_sides_in_shared_buckets": sum(selected["coin"][t]["side"] != selected["linear"][t]["side"] for t in overlap)}
    comparisons = []
    for family in MARKETS:
        for t in stats[family]["first_poll_elapsed_by_side"].values():
            comparisons.append({"signal_family": family, "elapsed_seconds": t, "last_liquidation": selected[family][t],
                                "coin_market_witness": witnesses["coin"][t], "linear_market_witness": witnesses["linear"][t]})
    assert (stats["coin"]["nonempty_polls"], stats["linear"]["nonempty_polls"]) == (328, 959)
    assert stats["overlap"] == {"both_families_nonempty_polls": 311, "coin_only_polls": 17, "linear_only_polls": 648,
                                "opposite_sides_in_shared_buckets": 0}
    mechanism = {
        "scope": "Zero-overhead nominal clocks from UTC midnight using source strict greater-than 15 seconds with whole-second sleeps. FMZ read(-2) keeps only the last received packet. Causal archive receipts and public prints are market witnesses and cannot represent matched fills.",
        "published_base_poll_seconds": 15, "nominal_poll_spacing_seconds": 16, "archive_counts": stats,
        "first_two_distinct_side_witnesses": comparisons, "archive_inputs": manifest,
    }
    return mechanism, tickers, streams


def replay(folder, block, currencies, defaults, tickers, streams):
    (folder / "4756-exact.js").write_bytes(block.encode())
    inputs = {"startUs": SAMPLE_US, "tickerByTime": tickers, "renderedDefaults": defaults,
              "linearMessages": [{"side": row["side"].upper(), "arrival_us": int(row["local_timestamp"])}
                                 for row in streams["linear"] if int(row["local_timestamp"]) <= PREFIX_END_US]}
    wide = ["BTC_USD"]
    inputs["scenarios"] = {
        "embedded_author_configuration": {"currencies": currencies, "accountMarket": "BTC_USDT", "xbtApi": False,
                                          "maxSeconds": 192, "cancelOrderTime": 15},
        "usd_alias_corrects_stream_only": {"currencies": currencies, "accountMarket": "BTC_USDT", "xbtApi": True, "maxSeconds": 192},
        "intended_coin_wallet_api_switch": {"currencies": wide, "accountMarket": "BTC_USD", "xbtApi": True, "maxSeconds": 192},
        "cross_product_diagnostic_with_synthetic_collateral": {"currencies": wide, "accountMarket": "BTC_USD", "xbtApi": False, "maxSeconds": 192},
        "synthetic_failed_close_still_opens": {"currencies": wide, "accountMarket": "BTC_USD", "xbtApi": False,
                                               "existingShort": True, "maxSeconds": 16},
        "synthetic_unfilled_pending_order_onexit": {"currencies": wide, "accountMarket": "BTC_USD", "xbtApi": True,
                                                    "order": True, "maxSeconds": 16, "cancelOrderTime": 15, "onExitProbe": True},
    }
    fixture = folder / "offline-node-fixture.json"
    fixture.write_bytes((json.dumps(inputs, sort_keys=True) + "\n").encode())
    completed = subprocess.run(["node", str(PROBE), str(folder / "4756-exact.js"), str(fixture)],
                               capture_output=True, check=True, text=True, timeout=20)
    traces = json.loads(completed.stdout)
    orders = {"buyIntent", "sellIntent"}
    for name in ("embedded_author_configuration", "usd_alias_corrects_stream_only", "intended_coin_wallet_api_switch"):
        assert not any(event["kind"] in orders for event in traces[name])
    assert any(e["kind"] == "receivedNewest" for e in traces["usd_alias_corrects_stream_only"])
    assert [e["properties"][0] for e in traces["embedded_author_configuration"] if e["kind"] == "dial"] == [
        f"wss://fstream.binance.com/ws/{c.replace('_', '').lower()}t@forceOrder|reconnect=true" for c in currencies]
    adapted = [e for e in traces["cross_product_diagnostic_with_synthetic_collateral"] if e["kind"] in orders]
    assert [(e["elapsed"], e["kind"]) for e in adapted[:5]] == [(16, "buyIntent"), (32, "buyIntent"), (48, "buyIntent"),
                                                               (64, "buyIntent"), (144, "sellIntent")]
    assert all(e["properties"] == ["BTC_USD", -1, 3] for e in adapted)
    after_liquidation = [e["kind"] for e in traces["synthetic_failed_close_still_opens"] if e["elapsed"] == 16]
    assert after_liquidation == ["receivedNewest", "templateCloseIntent", "templateCancelAll", "tickerLast", "direction", "buyIntent"]
    end = traces["synthetic_unfilled_pending_order_onexit"]
    assert [e["kind"] for e in end[-2:]] == ["exitProbe", "cancelIntent"]
    assert sum(e["kind"] == "cancelIntent" for e in end) == 1
    return {"summary": "Unchanged source with isolated callback fixtures. The BTC_USD alternative receives USD-M BTCUSDT while trusting synthetic BTC collateral. It is a diagnostic alternative, not a released configured strategy or historical fill. A fixture close helper returning false did not prevent an opening intent. The termination hook cancels orders without flattening positions.",
            "traces": traces}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    block, currencies, defaults, overrides, deps = source(args.folder)
    market, tickers, streams = evidence(args.folder)
    result = {
        "coverage": [[4756, "Pending · Separate liquidation clocks and reversal path verified",
                      "The embedded USD-M pair aliases prevent wallet binding and generate incompatible streams. The exact source cannot emit BTCUSD_PERP's COIN-M route. 4,068 observed messages support 328 COIN-M and 959 USD-M case-specific poll buckets. Missing author-approved signal/settlement binding and original close/fill reconciliation prevent scoring."]],
        "results": [], "strategy_id": 4756, "source_revision": REV, "document_sha256": SOURCE_SHA,
        "compiled_source_sha256": SCRIPT_SHA, "git_blob_sha1": GIT_SHA, "author_rendered_defaults": defaults,
        "embedded_exchange_pairs": currencies, "embedded_overrides": overrides, "unresolved_template_exports": deps,
        "product_semantics": "The USD-M versus COIN-M symbols have distinct archive and quantity units. Binance defines each BTCUSD COIN-M contract as 100 USD face value. The author describes coin collateral and liquidated-position reversal. Raw force order SELL means a long is forcibly sold and the source opens long. Raw BUY means a short is forcibly bought and the source opens short. This is opposite the side of the forced order, and it differs from the author's position-direction prose.",
        "quote_and_liquidation_diagnostic": market, "exact_offline_runtime": replay(args.folder, block, currencies, defaults, tickers, streams),
        "sources": {
            "publisher": PUBLISHER, "pinned_github": SOURCE, "fmz_socket_read_mode": "https://www.fmz.com/syntax-guide/struct/otherstruct/dial-return",
            "binance_coin_futures": "https://developers.binance.com/en/docs/products/derivatives-trading-coin-futures/websocket-market-streams/Connect",
            "binance_linear_futures": "https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Connect",
            "binance_2021_liquidation_update": "https://www.binance.com/en/support/announcement/detail/bcc9e902421a46398771c5f15f550685",
            "binance_contract_size": "https://www.binance.com/en-AE/support/faq/detail/85eac2bba0b342819122dc9bd4745e9b",
        },
    }
    proof = (json.dumps(result, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
    target = args.folder / REPORT
    if args.write:
        target.write_bytes(proof)
    else:
        assert target.read_bytes() == proof
    print("Verified #4756 distinct causal polls and source branches. SHA", sha(proof))


if __name__ == "__main__":
    main()
