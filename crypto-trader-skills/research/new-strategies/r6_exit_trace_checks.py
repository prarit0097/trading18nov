"""Validate exit evidence independently of the trace collector and simulation module."""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import gzip
import json
from pathlib import Path

here = Path(__file__).resolve().parent


def read(name, compressed=False):
    raw = (here / name).read_bytes()
    return json.loads(gzip.decompress(raw) if compressed else raw, parse_float=Decimal)


def check():
    history = read("r6_clock_history_results.json")
    inputs = read("r6_clock_history_inputs.json.gz", True)
    trace = read("r6_exit_trace_results.json")
    raw_market = read("r6_exit_trace_market.json.gz", True)["receipts"]
    reports = {r["entry_clock"]: r for r in trace["events"]}
    missing = Counter()
    known_count = 0
    fee = Decimal("0.00089")
    for receipt in raw_market.values():
        assert sha256(receipt["raw"].encode()).hexdigest() == receipt["sha256"]
    for row in history["signals"]:
        if row["standalone"]["status"] != "unknown_exit":
            continue
        observed = reports.pop(row["t"])
        timeout = row["t"] + 600
        result = row["standalone"]["models"]["candidate"]["legs"]
        partial = Decimal(0)
        one_sided = Decimal(0)
        unknown_sides = set()
        for symbol, leg in result.items():
            q = 3 * Decimal(inputs["products"][symbol]["contract_value"])
            side = row["sides"][symbol]
            if leg["status"] == "modeled":
                partial += q * (side * (leg["exit"] - leg["entry"]) - fee * (leg["entry"] + leg["exit"]))
                known_count += 1
                continue
            missing[symbol] += 1
            day = inputs["dates"][row["day"]]["minute"][symbol]
            index = {bar[0]: bar for bar in day}
            end = index[timeout]
            assert leg["clock"] == timeout
            source = {}
            for resolution in ["1m", "5s", "trades"]:
                receipt = raw_market[f"{timeout}-{symbol}-{resolution}"]
                assert ("start=" + str(timeout)) in receipt["url"]
                assert ("end=" + str(timeout + 59)) in receipt["url"]
                source[resolution] = json.loads(receipt["raw"], parse_float=Decimal)
            minute = source["1m"]["result"]
            assert (not minute and end[5] == 0) or (
                len(minute) == 1 and end[5] == minute[0]["volume"] == 1
                and minute[0]["time"] == timeout and minute[0]["open"] == Decimal("69.461"))
            assert "only for BTCUSD, ETHUSD" in str(source["5s"]["error"])
            assert all(p["symbol"] == symbol and p["timestamp"] // 1000000 > timeout + 59 for p in source["trades"]["result"])
            unknown_sides.add(side)
            one_sided -= q * (side + fee) * index[row["t"]][1]
        assert partial == Decimal(observed["known_net"])
        low, high = (observed["hypothetical_if_filled"][k] for k in ("lower", "upper"))
        assert (low is None) != (high is None)
        assert Decimal(low if low is not None else high) == partial + one_sided
        assert (low is not None and Decimal(low) < 0 and unknown_sides == {1}) or (high is not None and Decimal(high) > 0 and unknown_sides == {-1})
        assert observed["basket_realized_net"] is None
    assert known_count == 26 and missing == {"SOLUSD": 3, "XRPUSD": 7} and not reports
    btc = json.loads(raw_market["positive-BTCUSD"]["raw"])["result"]
    assert sorted(b["time"] for b in btc) == list(range(1795442700,1795442760,5))
    assert all(b["volume"] >= 3 for b in btc)
    for rec in read("r6_exit_trace_archive.json"):
        assert rec["status"] == 401 and json.loads(rec["raw"]) == {"error":"unauthorized", "success":False}
        assert sha256(rec["raw"].encode()).hexdigest() == rec["sha256"]
    print("9 baskets, 26 known legs, 3 SOL and 7 XRP unknown, 0 new baskets; archive 401 and BTC positive control verified.")


if __name__ == "__main__":
    check()
