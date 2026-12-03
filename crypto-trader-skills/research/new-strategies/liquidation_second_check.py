"""Independent reconciliation for the terminal December 2 timing comparison."""
from collections import Counter
import json
from pathlib import Path
import sys

from liquidation_joint import SYMS, index_delta, quote_asof, rows

HERE = Path(__file__).resolve().parent


def check(root):
    original = json.loads((HERE / "event_clock-final.json").read_bytes())
    observed = json.loads((HERE / "liquidation_second.json").read_bytes())
    items = original["enrolled_items"]
    assert len(items) == 290 and sum(row["issue"] is None for row in items) == 1
    times = sorted({1000 * (item["receipt_ms"] // 1000 + 1) for item in items})
    assert min(times) >= original["enrollment_ms"] + 60000 and max(times) <= original["end_ms"]
    assert all(0 <= ((i["receipt_ms"] // 1000 + 1) * 1000) - i["event_ms"] <= 3000 and
               i["event_ms"] <= i["publish_ms"] <= (i["receipt_ms"] // 1000 + 1) * 1000 for i in items)
    expected = []
    for t in times:
        seen = [i for i in items if t - 60000 <= i["receipt_ms"] < t]
        coins = sorted({i["symbol"] for i in seen})
        sides = {i["side"] for i in seen}
        if len(sides) == 1 and len(coins) >= 2:
            expected.append((t, coins, 1 if sides == {"Buy"} else -1))
    decisions = observed["decisions"]
    assert expected == [(d["clock_ms"], d["coins"], d["direction"]) for d in decisions]
    directory = root / "microtape" / observed["delta_run"]
    manifest = json.loads((directory / "status.json").read_bytes())
    books = index_delta(rows(directory, manifest, manifest["chunks"]))
    free = 0
    for row in decisions:
        clock = row["clock_ms"]
        if clock < free:
            assert row["status"] == "cooldown"
            continue
        free = clock + 600000
        assert row["status"] == "entry_book_veto"
        for t in (clock, clock + 250):
            failed = [(symbol, quote_asof(books, symbol, t)["reason"]) for symbol in SYMS
                      if quote_asof(books, symbol, t)["reason"]]
            if failed:
                assert failed[0] == (row["symbol"], row["reason"])
                print(clock, "veto after", t - clock, "ms", failed)
                break
        else:
            raise AssertionError("Four usable quotes found at both clocks")
    assert Counter(d["status"] for d in decisions) == observed["counts"]
    assert observed["orders"] == observed["settled"] == 0
    assert observed["net_usd"] is None and observed["win_rate"] is None
    print(len(items), "items;", len(expected), "coherent clocks;", observed["counts"])


if __name__ == "__main__":
    check(Path(sys.argv[1]))
