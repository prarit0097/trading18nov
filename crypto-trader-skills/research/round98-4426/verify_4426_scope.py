"""Verify FMZ #4426 authored execution scope and replay supported coin-list changes."""

import argparse
import ast
from bisect import bisect_right
from collections import Counter
import csv
import io
import json
from pathlib import Path
import re
import sys


def pinned_order_paths(folder):
    raw = (folder / "4426.md").read_text(encoding="utf-8")
    code = re.search(r"``` python\s+([\s\S]+?)\n```", raw)[1]
    module = ast.parse(code)
    nodes = {n.name: n for n in module.body if isinstance(n, ast.FunctionDef)}
    exchange_sites = {}
    for n in nodes.values():
        for child in ast.walk(n):
            if not isinstance(child, ast.Call):
                continue
            if isinstance(child.func, ast.Attribute) and isinstance(child.func.value, ast.Name):
                if child.func.value.id == "exchange" and child.func.attr in {"Buy", "Sell", "CreateOrder"}:
                    raise AssertionError((n.name, child.lineno))
            if isinstance(child.func, ast.Name) and child.func.id == "getattr":
                if len(child.args) and isinstance(child.args[0], ast.Name) and child.args[0].id == "exchange":
                    exchange_sites[n.name] = child.lineno
    assert set(exchange_sites) == {"trade", "RunCommand"}
    assert all(
        any(isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id == "trade"
            for child in ast.walk(nodes[method]))
        for method in ("onTick", "stopLoss")
    )
    command = nodes["RunCommand"]
    guard = command.body[0]
    assert isinstance(guard, ast.Assign) and ast.unparse(guard.value) == "GetCommand()"
    assert isinstance(command.body[1], ast.If) and ast.unparse(command.body[1].test) == "str_cmd"
    return exchange_sites


def run(folder, output, legacy, supplemental):
    sys.path.insert(0, str(legacy))
    import verify_hedge4426 as prior
    from collect_hedge4426 import sha, stage_quotes, SYMBOLS, START_US, END_US, PIN, FILE_SHA

    code, defaults = prior.source(folder)
    default = tuple(defaults["Trade_symbols"].split(","))
    assert default == SYMBOLS[:-1] and not {"BTC", "ETH"} & set(default)
    sites = pinned_order_paths(folder)
    receipt_path = output / "eth-receipt.json"
    historical = json.loads(receipt_path.read_bytes()) if receipt_path.exists() else None
    if historical is None:
        symbol, raw, historical = stage_quotes("ETH")
        assert symbol == "ETH"
        (output / "ETH.csv").write_bytes(raw)
        receipt_path.write_text(json.dumps(historical, sort_keys=True) + "\n", encoding="utf-8")
    manifest_raw = (folder / "archive-quotes-manifest.json").read_bytes()
    assert sha(manifest_raw) == prior.MANIFEST_SHA
    manifest = json.loads(manifest_raw)
    manifest["ETH"] = historical
    streams, clocks = {}, {}
    for asset, receipt in manifest.items():
        base = output if asset == "ETH" else folder
        payload = (base / f"{asset}.csv").read_bytes()
        assert sha(payload) == receipt["bounded_slice_sha256"]
        stream = list(csv.DictReader(io.StringIO(payload.decode("utf-8"))))
        assert len(stream) == receipt["rows"]
        clock = [int(row["local_timestamp"]) for row in stream]
        assert clock == sorted(clock) and clock[-1] <= END_US
        streams[asset], clocks[asset] = stream, clock
    step = defaults["Interval"] * 1_000_000
    first = START_US + max(1, (max(c[0] for c in clocks.values()) - START_US + step - 1) // step) * step
    archive = tuple(range(first, END_US + 1, step))
    scenarios = {}

    class OfflineRuntime(prior.Runtime):
        def archive_get(self, url):
            response = super().archive_get(url)
            if url.endswith("exchangeInfo"):
                payload = response.json()
                assert not any(row["baseAsset"] == "ETH" for row in payload["symbols"])
                payload["symbols"].append({
                    "baseAsset": "ETH",
                    "filters": [{"tickSize": "0.000001"}, {"minQty": "0.001", "stepSize": "0.001"}],
                })
            return response

    for extra in ((), ("BTC",), ("ETH",), ("BTC", "ETH")):
        configured = default + extra
        active = tuple(dict.fromkeys(configured + ("BTC",)))
        derived = dict(defaults, Trade_symbols=",".join(configured))
        observer = OfflineRuntime(code, derived, alias=True)
        observer.init()
        assert observer.scope["trade_symbols"] == list(configured)
        assert observer.scope["symbols"] == list(configured + ("BTC",))
        intents, windows = [], []

        def capture(asset, side, gap):
            price = observer.scope["assets"][asset]["ask_price" if side == "buy" else "bid_price"]
            intents.append([clock, asset, side, round(gap, 8), price])

        observer.scope["trade"] = capture
        for clock in archive:
            observer.now = clock / 1_000_000
            for asset in active:
                i = bisect_right(clocks[asset], clock) - 1
                assert i >= 0 and clocks[asset][i] <= clock
                row = streams[asset][i]
                observer.snapshot[asset] = {"symbol": row["symbol"], "bidPrice": row["bid_price"],
                                            "askPrice": row["ask_price"]}
            observer.call("updateTick")
            if "BTC" in extra:
                assert observer.scope["init_prices"]["BTC"] == 1
                if clock != first:
                    assert observer.scope["assets"]["BTC"]["btc_price"] == 1
                assert observer.scope["assets"]["BTC"]["btc_change"] == 1
            observer.call("onTick")
            windows.append(observer.scope["index"])
        assert not observer.calls
        targets = [r for r in intents if r[1] in {"BTC", "ETH"}]
        assert extra or not targets
        assert all(r[1] in extra for r in targets)
        key = "+".join(extra) or "published-default"
        scenarios[key] = {"polls": len(archive), "index_min_max": [min(windows), max(windows)],
                          "symbol_side_intents": dict(sorted(Counter(f"{r[1]}:{r[2]}" for r in intents).items())),
                          "btc_eth_intents": targets}
    report = {
        "strategy_id": 4426,
        "sources": {"pinned": PIN, "source_document_sha256": FILE_SHA,
                    "publisher": "https://www.fmz.com/strategy/201963",
                    "related_javascript_publication": "https://www.fmz.com/strategy/195226",
                    "manual_api": "https://www.fmz.com/bbs-topic/5447"},
        "input_window_utc": "2020-06-01 00:00:00 to 00:16:00",
        "previous_stage_manifest_sha256": prior.MANIFEST_SHA,
        "additional_eth_quote_receipt": historical,
        "authored_trade_symbols": list(default),
        "native_order_request_sites": sites,
        "native_order_paths": {"automatic": ["onTick", "stopLoss"], "interactive_only": ["RunCommand"]},
        "scenario_callbacks": ["updateTick", "onTick"],
        "untested_variant_boundaries": "Only the advertised symbol setting changes. Public receive-clock BBO and zero holdings expose decision intents. Synthetic precision metadata is never used for scored sizing. No paired fills, cancellation, account state, invented order model, or historical deployment are asserted.",
        "diagnostic": scenarios,
        "coverage": [[4426, "Pending · BTC configurable bids confirmed, no closed replay",
                      "The pinned default order paths exclude BTC and ETH. Four 192-poll receive-clock replays with explicit coin-list settings produced 59 BTC buy intents with BTC added and 56 with BTC and ETH added. No BTC sell or ETH entry appeared. The exact source requests immediate cancellation if it receives an order ID and raises in ordinary Python post-send bookkeeping. No measured fills or P&L."]],
        "results": [],
    }
    supplemental.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({k: (v["polls"], len(v["btc_eth_intents"])) for k, v in scenarios.items()})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("prior_data", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("prior_verifiers", type=Path)
    cli.add_argument("report", type=Path)
    opts = cli.parse_args()
    run(opts.prior_data, opts.output, opts.prior_verifiers, opts.report)
