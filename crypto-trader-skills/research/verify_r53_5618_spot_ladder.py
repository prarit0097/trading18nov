"""Verify the authored BTCUSDT ladder, the documented timing variant and market witnesses."""

import gzip
import json
import math
import re
import sys
from bisect import bisect_left, bisect_right
from collections import Counter
from decimal import Decimal
from pathlib import Path

import verify_r52_1527_marketmake as spot
from verify_r45_5094_spot import BTC, check_official, close, sha

FEE = Decimal("0.0025")
STEP = 200_000
PARAMETERS = {
    "Spread": 50,
    "OrderSize": 0.1,
    "SpreadTimes": True,
    "TotalBuy": 3,
    "TotalSell": 3,
    "Interval": 300,
    "fee": 0.25,
}


def spot_ladder(case, book, archive):
    reads = case["reads"]
    ticks = [i for i, row in enumerate(reads) if row[0] == "ticker"]
    timestamps = [row[1] for row in book]
    order_values = list(archive.values())
    ordered_times = [value[3] for value in order_values]
    count = 0
    for idx, nxt in zip(ticks, ticks[1:] + [len(reads)], strict=True):
        _, now, seen, ask, bid = reads[idx]
        reference = book[bisect_right(timestamps, now) - 1]
        assert (seen, ask, bid) == (reference[1], reference[4][0], reference[4][2])
        _, wallet_time, cash, stock = reads[idx + 1]
        assert wallet_time == now + STEP
        next_get = reads[idx + 2] if idx + 2 < len(reads) else None
        if next_get is None:
            cutoff = case["end"]
        else:
            assert next_get[0] == "orders"
            cutoff = next_get[1]
        actual = order_values[bisect_right(ordered_times, wallet_time):bisect_left(ordered_times, cutoff)]
        balance, coins = cash, stock / BTC
        mid = (ask + bid) / 200
        expected = []
        for buy in (True, False):
            amount = PARAMETERS["OrderSize"]
            price = mid + (-1 if buy else 1) * PARAMETERS["Spread"]
            total = 0
            while total < 3 and ((balance > price * amount and price > 0) if buy else (coins * (1 - float(FEE)) > amount)):
                expected.append((int(buy), price, amount))
                if buy:
                    balance -= price * amount
                    price -= PARAMETERS["Spread"]
                else:
                    coins -= amount
                    price += PARAMETERS["Spread"]
                total += amount
                amount *= PARAMETERS["SpreadTimes"]
        if next_get is not None:
            assert len(actual) == len(expected), (idx, actual, expected)
        else:
            assert len(actual) <= len(expected)
        for index, (current, planned) in enumerate(zip(actual, expected)):
            side, _, _, placed, requested, quantity = current
            assert side == planned[0]
            close(requested, planned[1])
            close(quantity, planned[2])
            assert placed == wallet_time + STEP + index * 700_000
        count += len(actual)
        if nxt != len(reads):
            next_orders = reads[idx + 3]
            assert next_orders[0] == "orders"
            assert next_orders[1] - next_get[1] == round(case["style"]["interval"] * 1_000_000) + STEP
    assert count == len(archive)
    return len(ticks)


def strict_tick_control(case, book):
    assert case["style"]["interval"] == 300
    assert case["style"]["strictTick"]
    assert not case["pending"] and case["counts"]["GetTicker"] == 1
    assert case["counts"]["Buy"] == len(case["trace"]) == 84_000
    _, quote_time, seen, ask, bid = case["reads"][1]
    reference = book[bisect_right([row[1] for row in book], quote_time) - 1]
    assert (seen, ask, bid) == (reference[1], reference[4][0], reference[4][2])
    assert (ask + bid) % 2 == 1
    desired = (ask + bid) / 200 - PARAMETERS["Spread"]
    first_time = case["trace"][0][1]
    for index, (kind, timestamp, side, tick, size, raw, amount) in enumerate(case["trace"]):
        assert kind == "reject" and side == 1 and size == 10_000_000
        assert timestamp == first_time + index * 900_000
        assert raw == desired and amount == 0.1 and tick == round(desired * 100)
    assert case["cash"] == 10_000 and case["inventory"] == 160_000_000


def main(root, output):
    first = (root / "r53-5618-first.json.gz").read_bytes()
    repeat = (root / "r53-5618-repeat.json.gz").read_bytes()
    assert first == repeat
    payload = (root / "r53-5618-input.json").read_bytes()
    recorded = (root / "round45-5094-input.json.gz").read_bytes()
    spec, receipt, data = json.loads(payload), json.loads(gzip.decompress(first)), json.loads(gzip.decompress(recorded))
    assert receipt["recorded_sha256"] == spec["tape_sha256"] == sha(recorded)
    assert receipt["input_sha256"] == sha(payload)
    assert receipt["engine_sha256"] == sha((root / "fmz-wasm-engine.cjs").read_bytes())
    assert receipt["worker_sha256"] == sha((root / "replay.cjs").read_bytes())
    for id in ("5618", "4697"):
        doc = spec[id]
        raw = (root / f"publisher-{id}.html").read_bytes()
        assert "fmz.com" in doc["publisher_url"] and sha(raw) == doc["publisher_capture_sha256"]
        assert sha(doc["source"].encode()) == doc["source_sha256"]
        for name, value in doc["parameters"].items():
            match = re.search(rf'for="scriptArgList_{name}".{{0,1550}}?aria-valuenow="([^"]+)"', raw.decode())
            assert match and float(match.group(1)) == value
    assert spec["5618"]["parameters"] == PARAMETERS
    assert re.search(r"Sleep\(Interval\*1000\)", spec["5618"]["source"])
    assert "是300毫秒" in (root / "publisher-5618.html").read_text(encoding="utf-8")
    assert "LTC_USDT" in (root / "publisher-4697.html").read_text(encoding="utf-8")
    assert "autoSellCet(ex2)" in spec["4697"]["source"] and "e.Sell(-1, 1)" in spec["4697"]["source"]
    assert "初始LTC" in spec["4697"]["source"] and "初始CET" in spec["4697"]["source"]
    resolution = (root / "precision.json").read_bytes()
    assert resolution == (root / "precision-repeat.json").read_bytes()
    precision = json.loads(resolution)
    prices = [order["Price"] for order in precision["orders"]]
    assert prices == [9566.24, 9516.24, 9466.24, 9516.24, 9516.23, 9566.22, 9566.24, 9566.26, 9566.26]
    assert all(o["DealAmount"] == 0 for o in precision["orders"])
    assert [row[1] for row in precision["submissions"]] == [row["Id"] for row in precision["orders"]]

    baseline, strict, comment = receipt["results"]
    strict_tick_control(strict, data["book"])
    ids = {k for run in (baseline, comment) for row in run["trace"] if row[0] == "fill" for k, _ in row[-2]}
    tape = {row[3]: row for row in data["tape"] if row[3] in ids}
    assert set(tape) == ids
    official = check_official(tape)
    spot.FEE = FEE
    results, sources = [], []
    for case in (baseline, comment):
        seed = int(case["style"]["base"] * BTC)
        archive, _, fills, unsettled, cash, held, witnessed = spot.checked_orders(case, tape, data["book"], seed, ids)
        ticks = spot_ladder(case, data["book"], archive)
        row = spot.funds(case, data["book"], fills, unsettled, cash, held, seed)
        row.update(id=5618, name="Flash-crash ladder",
                   source=spec["5618"]["archive_url"],
                   interval=f"{case['style']['interval']:g}s source sleep after quote ladder, 200ms modeled API latency")
        results.append(row)
        events = Counter(action[0] for action in case["trace"])
        sources.append({"ticks": ticks, "order_lifecycle": dict(events), "witnesses": witnessed,
                        "pending_at_end": len(case["pending"]), "model": case["style"]})
    assert [row["trades"] for row in results] == [3, 1]
    assert all(math.isfinite(float(row["marked_dd"])) for row in results)
    isolation = json.loads((root / "round3-isolation-js.json").read_bytes())
    assert isolation["privateRead"] == "ERR_ACCESS_DENIED" and isolation["network"] in ("EACCES", "EPERM")
    report = {
        "schema": "Original FMZ BTC spot flash-crash ladder and publisher market-scope audit",
        "coverage": [[5618, "Tested · recorded BTC spot ladder with timing sensitivity",
                      "Source runs unchanged. The native backtester resolves fractional ticks and recorded Binance trades bound the modeled fills. Raw 300-second sleep and author-clarified 300ms are reported separately."],
                     [4697, "Excluded · authored LTC and CET scope outside BTC/ETH",
                      "The only published deployment is CoinEx LTC/USDT with a second CET profit account and automatic CET sell logic. No authored BTC or ETH variant is supplied."]],
        "results": results,
        "source": {key: {k: v for k, v in spec[key].items() if k != "source"} for key in ("5618", "4697")},
        "audit": sources,
        "precision_probe": {"native_buy_request_to_rounded_resting_order": list(zip([q[0] for q in precision["submissions"]], prices, strict=True)),
                            "strict_tick_control_rejections": 84_000, "strict_tick_control_fills": 0},
        "scope": {
            "calendar": "Shared historical Binance BTCUSDT market feed for 2019-09-01 01:00–22:00 UTC. Study selection with 10,000 USDT and 1.6 BTC initial holding.",
            "matching": "Nearest-cent ties-to-even venue prices measured in an isolated FMZ backtester. The modeled maker order fills at its limit after confirmed opposite signed trade quantity strictly through that limit. Resting queue position and unobserved live fills remain unknown.",
            "fees": "0.25% quote-equivalent modeled on each side as suggested by the source fee parameter. Results count closes of opening marked inventory as FIFO reductions. Portfolio marks include existing BTC exposure.",
            "timing": "Archived Interval=300 produces 300 seconds of sleep. The publisher replied that 300ms was intended. The extra result row passes Interval=0.3 without editing the executable. Cancellation, sizing and API delays retain the same modeling in both.",
        },
        "official_print_archive": official,
        "proof": {"scope_receipt_sha256": sha(first), "tick_probe_receipt_sha256": sha(resolution),
                  "tick_probe_worker_sha256": sha((root / "precision.cjs").read_bytes()),
                  "stage_sha256": sha((root / "stage.py").read_bytes()),
                  "verifier_sha256": sha(Path(__file__).read_bytes()), "isolation": isolation,
                  **{k: v for k, v in receipt.items() if k != "results"}},
    }
    output.write_bytes((json.dumps(report, ensure_ascii=False, indent=2, default=float) + "\n").encode())
    print(sha(output.read_bytes()), [(x["trades"], x["gross"], x["fees"], x["net"]) for x in results])


if __name__ == "__main__":
    main(*map(Path, sys.argv[2:]))
