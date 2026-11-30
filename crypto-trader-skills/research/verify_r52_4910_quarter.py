"""Check source trace and market provenance without certifying the native fills."""

import csv
import gzip
import hashlib
import json
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def tape_witness(root, actions):
    orders = {action[5]: action for action in actions if action[5] is not None}
    windows = {
        i: {"submit_ms": orders[i][1], "next_order_ms": orders[i + 1][1],
            "side": orders[i][2], "limit_usd": orders[i][4][0],
            "contracts": orders[i][4][1], "prints": 0, "at_or_through_contracts": 0}
        for i in (9, 10, 18)
    }
    archive = root / "ETH-USD-futureschain-trades-2026-09.zip"
    assert sha(archive.read_bytes()) == "0922e29f1d2f6fc370047f54bbae5ece8688402c86b630ead489635021c009df"
    with ZipFile(archive) as data, data.open(data.namelist()[0]) as file:
        for row in csv.DictReader(line.decode("utf-8-sig") for line in file):
            if row["instrument_name"] != "ETH-USD-260925":
                continue
            time = int(row["created_time"])
            for order in windows.values():
                if order["submit_ms"] <= time < order["next_order_ms"]:
                    price = Decimal(row["price"])
                    limit = Decimal(str(order["limit_usd"]))
                    matched = price <= limit if order["side"] == "Buy" else price >= limit
                    order["prints"] += 1
                    if matched:
                        order["at_or_through_contracts"] += int(Decimal(row["size"]))
    assert all(order["at_or_through_contracts"] == 0 for order in windows.values())
    return windows


def verify(root, output):
    box = root / "sandbox"
    archive = box / "r52-4910-quarter-input.json.gz"
    market = unpack(archive)
    first = unpack(box / "third.json.gz")
    second = unpack(box / "fourth.json.gz")
    for run in (first, second):
        assert run["input_sha256"] == sha(archive.read_bytes())
        assert run["worker_sha256"] == sha((box / "replay.cjs").read_bytes())
        for field in ("Elapsed", "LoadElapsed", "Memory"):
            run["result"].pop(field, None)
    assert first == second and first["stop"] == "EOF"
    status = first["result"]
    assert status["Finished"] and status["Progress"] == 100 and status["Time"] == market["end"]
    assert len(status["Snapshots"]) == 169
    assert first["bindings"] == [
        {"InstrumentID": "ETH-USD-260925", "LotTick": 1, "PriceTick": 0.01, "VolumeMultiple": 10}
    ]
    isolation = json.loads((box / "round3-isolation-js.json").read_bytes())
    assert isolation["privateRead"] == "ERR_ACCESS_DENIED"
    assert isolation["network"] in ("EACCES", "EPERM")
    published = (root / "171038.html").read_bytes()
    defaults = {"Interval": 10, "dnum": 5, "mnum": 20, "initRatio": 0.5}
    for name, amount in defaults.items():
        match = re.search(
            rf'for="scriptArgList_{name}".{{0,1800}}?aria-valuenow="([^"]+)"',
            published.decode(),
        )
        assert match and float(match.group(1)) == amount, name

    mode = 10
    for clock, actual, day_high, day_low, half_high, half_low, day, half in first["conditions"]:
        assert day[0] > defaults["dnum"] and half[0] > defaults["mnum"]
        assert day[1] <= clock and half[1] <= clock
        assert (day_high, day_low) == tuple(day[2:])
        assert (half_high, half_low) == tuple(half[2:])
        if half_high > day_high and half_low < day_low:
            combined = half_high + half_low
            daily = day_high + day_low
            regime = 30 if combined < daily * 0.97 else 20 if combined > daily * 1.03 else 10
        elif half_high > day_high:
            regime = 20
        elif half_low < day_low:
            regime = 30
        else:
            regime = 10
        mode = regime + int(mode == regime)
        assert mode == actual

    actions = first["actions"]
    assert len(actions) == 20 and sum(a[5] is not None for a in actions) == 19
    assert all(action in ("Buy", "Sell") for _, _, action, *_ in actions)
    terminal = status["Snapshots"][-1][1][0]["Symbols"]["ETH_USD.quarter"]
    assert (terminal["Long"]["Amount"], terminal["Short"]["Amount"]) == (0, 340)
    result = {
        "schema": "FMZ native ETH dated-quarter chronology and execution provenance",
        "coverage": [[4910, "Pending · FMZ recorded ETH quarterly fill provenance",
                      "Publisher defaults and all causal source decisions reproduce on a dated 10 USD inverse ETH quarterly contract. The native matcher manufactures bid/ask and counterfactual fills from minute data. Matched book or equivalent per-order fill provenance is still needed."]],
        "results": [],
        "publisher_url": market["publisher"],
        "market_source_url": "https://www.okx.com/en-us/historical-data",
        "contract_specification_url": "https://www.okx.com/en-us/help/expiry-futures",
        "settings": {
            "range_utc": ["2026-09-09 00:00", "2026-09-16 00:00"],
            "warm_start_utc": "2026-08-18 00:00",
            "initial_eth": 1.6, "native_leverage": 5, "contract_usd_face": 10,
            "maker_rate": 0.0002, "taker_rate": 0.0005,
            "engine_adapter": "The native engine consumed exact preaggregated warm bars and original minute OHLCV. Clock and exchange details were isolated. The code remained unchanged.",
            "archived_scope_difference": "The embedded 2019 metadata declares spot ETH/USDT, while executable source selects a quarterly future and the author specifies inverse ETH at 10 USD per contract. This diagnostic uses a dated inverse ETH quarter of the same face value with an explicit study wallet and calendar.",
            "author_defaults": defaults,
        },
        "proof": {
            "raw_source_sha256": market["raw_source_sha256"],
            "input_sha256": first["input_sha256"],
            "worker_sha256": first["worker_sha256"],
            "stage_sha256": sha((root / "stage.py").read_bytes()),
            "engine_sha256": sha((box / "fmz-wasm-engine.cjs").read_bytes()),
            "verifier_sha256": sha(Path(__file__).read_bytes()),
            "publisher_html_sha256": sha(published),
            "both_traces_sha256": sha(canonical(first)),
            "excluded_trace_fields": ["Elapsed", "LoadElapsed", "Memory"],
            "sandbox": isolation,
        },
        "archive_audit": market["proof"],
        "decisions": dict(sorted(Counter(row[1] for row in first["conditions"]).items())),
        "native_actions": dict(sorted(Counter(row[3] for row in actions).items())),
        "accepted_orders": 19,
        "source_cancellations": 0,
        "venue_fill_metrics": None,
        "print_windows_without_compatible_quantity": tape_witness(root, actions),
    }
    output.write_bytes(json.dumps(result, ensure_ascii=False, indent=2).encode() + b"\n")


if __name__ == "__main__":
    verify(*map(Path, sys.argv[1:]))
