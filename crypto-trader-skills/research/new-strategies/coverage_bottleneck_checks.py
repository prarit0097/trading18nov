"""Independent raw-message verification of the fine-grid sensitivity at the sole R6 signal."""
from collections import defaultdict
from decimal import Decimal
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path

from book_transport_audit import DECEMBER_3, candidate_run


HERE = Path(__file__).resolve().parent


def main():
    evidence = json.loads((HERE/"coverage_bottleneck_results.json").read_bytes())
    symbols = evidence["symbol_bit_order"]
    signal, = (r for r in evidence["windows"]["replication"]["rows"] if r.get("signal"))
    clock = signal["clock_us"]
    start, end = clock-3_000_000, clock+2_000_000
    tape = candidate_run(DECEMBER_3,signal["slot"])
    status = json.loads((tape/"status.json").read_bytes())
    active = set()
    books = defaultdict(list)
    last_seq = 0
    for chunk in status["chunks"]:
        packed = (tape/chunk["file"]).read_bytes()
        raw = decompress(packed)
        assert sha256(packed).hexdigest() == chunk["sha256"]
        assert sha256(raw).hexdigest() == chunk["uncompressed_sha256"]
        for line in raw.splitlines():
            event = json.loads(line)
            last_seq += 1
            assert event["observation_seq"] == last_seq
            when = event["received_ms"]*1000
            if event["kind"] == "control":
                ch = event["event"]
                if when <= start:
                    if ch == "connection_end":
                        active.clear()
                    if ch == "subscribed":
                        for item in event["channels"]:
                            if item["name"] == "ob_l1":
                                active.update(item["symbols"])
                elif when <= end:
                    assert ch not in {"connection_end", "book_gap", "invalid_market_message"}
                if ch == "book_gap" and when > end:
                    assert event["after_ms"]*1000 > end
            if start <= when <= end and event["kind"] == "book":
                books[event["symbol"]].append(event)
    assert set(symbols) <= active
    for name, tolerance in (("strict", 0), ("bounded_clock_difference", 100_000)):
        passes = []
        for delay in range(2001):
            now = clock + delay*1000
            passed = set()
            for symbol in symbols:
                seen = [q for q in books[symbol] if q["received_ms"] <= now//1000]
                highest = max(q["received_ms"] for q in seen)
                latest = [q for q in seen if q["received_ms"] == highest]
                if highest == now//1000 or len(latest) != 1:
                    continue
                q = latest[0]
                received = highest*1000
                update, published = q["exchange_us"], q["publish_us"]
                if (0 < update <= published <= now and published <= received+tolerance
                        and min(received,update,published) >= now-3_000_000 and q["fresh"]
                        and 0 < Decimal(q["bid"]) < Decimal(q["ask"])
                        and min(Decimal(q["bid_contracts"]), Decimal(q["ask_contracts"])) >= 3):
                    passed.add(symbol)
            passes.append(passed)
        full = [i for i, coins in enumerate(passes) if coins == set(symbols)]
        expected = signal[name]["signal_1ms_sensitivity"]
        assert len(full) == expected["shared_milliseconds"]
        assert min(full, default=None) == expected["first_shared_delay_ms"]
        assert max(full, default=None) == expected["last_shared_delay_ms"]
        assert {s:sum(s in coins for coins in passes) for s in symbols} == expected["individual_milliseconds"]
        if full:
            assert passes[full[0]+250] == {s for s,v in expected["first_activation_errors"].items() if v is None}
        print(name, len(full), "joint observations verified directly against raw messages")


if __name__ == "__main__":
    main()
