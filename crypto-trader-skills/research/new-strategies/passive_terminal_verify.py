"""Independently recount qualifying prints from hashed raw chunks for every observed window."""
from argparse import ArgumentParser
from collections import defaultdict
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

from passive_terminal import DEFAULT, ROOT
from passive_replay import TICKS


def run(root):
    report = json.loads((ROOT / "passive_terminal_results.json").read_bytes())
    trade, books = defaultdict(list), defaultdict(list)
    for name, metadata in report["tape"].items():
        folder = root / "microtape" / name
        for chunk in metadata["chunk_hashes"]:
            packed = (folder / chunk["file"]).read_bytes()
            assert sha256(packed).hexdigest() == chunk["sha256"]
            for line in gzip.decompress(packed).splitlines():
                row = json.loads(line)
                if row["kind"] == "trade":
                    trade[name, row["symbol"]].append(row)
                if row["kind"] == "book":
                    books[name, row["symbol"]].append(row)
    checked = 0
    for window in report["windows"]:
        if window["result"] == "unknown":
            continue
        for name in window["archives"]:
            a, b = window["activation_us"], window["expiry_us"]
            symbol, side = window["symbol"], window["side"]
            qty = D(0)
            count = 0
            seen = set()
            for r in sorted(trade[name, symbol], key=lambda x:(x["exchange_us"], x["observation_seq"])):
                if not(a < r["received_ms"] * 1000 < b and a < r["exchange_us"] <= r["publish_us"] < b):
                    continue
                if r.get("ambiguous_repeat") or not r["fresh"]:
                    continue
                if r["aggressor"] != ("sell" if side == 1 else "buy"):
                    continue
                if (D(str(window["limit"])) - D(str(r["price"]))) * side < D(str(TICKS[symbol])):
                    continue
                key = r["exchange_id"] if r["exchange_id"] is not None else (
                    r["exchange_us"],D(str(r["price"])),D(str(r["contracts"])),r["buyer_role"])
                if key in seen:
                    continue
                seen.add(key)
                before = qty
                qty += D(str(r["contracts"]))
                count += 1
                if before < 3 <= qty:
                    assert r["exchange_us"] == window["threshold_exchange_us"]
            assert count == window["matching_prints"] and qty == D(str(window["observed_contracts"]))
            assert (qty >= 3) == (window["result"] == "through")
            exit_book = window.get("deadline_book") or {}
            if exit_book.get("coverage") == ["observed"]:
                deadline = window["threshold_exchange_us"] + 600_000_000
                quote = max((q for q in books[name, symbol] if q["received_ms"] * 1000 <= deadline),
                            key=lambda q:(q["received_ms"], q["observation_seq"]))
                assert quote["fresh"] and quote["exchange_us"] == exit_book["exchange_us"]
                assert all(0 <= deadline - x <= 15_000_000 for x in
                           (quote["received_ms"]*1000, quote["exchange_us"], quote["publish_us"]))
                side_name = "bid" if side == 1 else "ask"
                assert D(str(quote[side_name])) == D(str(exit_book["price"]))
                assert D(str(quote[side_name+"_contracts"])) == D(str(exit_book["contracts"]))
            checked += 1
    print("Independently verified observed rule/leg windows:", checked)


if __name__ == "__main__":
    ap = ArgumentParser()
    ap.add_argument("--root",type=Path,default=DEFAULT)
    run(ap.parse_args().root)
