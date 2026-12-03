"""Independently reconcile both terminal Delta tapes to the December 3 public study."""
from bisect import bisect_left
from collections import defaultdict
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


HERE = Path(__file__).resolve().parent
SCRATCH = Path("F:/Trade-research-scratch/triad-forward")
REST = Path("F:/codex-temp/resumed-forward-20261203-window2")
SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")


def read(path):
    return json.loads(path.read_bytes())


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def tape(folder, cutoffs):
    state = read(folder / "status.json")
    assert state["terminal"] == "duration_reached"
    assert state["source"] == "wss://socket-ind-pub.testnet.deltaex.org"
    assert state["program_sha256"] == hash_file(HERE / "passive_microtape.mjs")
    assert state["start_ms"] <= min(cutoffs) // 1000 <= max(cutoffs) // 1000 <= state["nominal_end_ms"]
    result = defaultdict(dict)
    keys = defaultdict(dict)
    seq = 0
    times = sorted(cutoffs)
    for chunk in state["chunks"]:
        packed = (folder / chunk["file"]).read_bytes()
        raw = gzip.decompress(packed)
        assert sha256(packed).hexdigest() == chunk["sha256"]
        assert sha256(raw).hexdigest() == chunk["uncompressed_sha256"]
        lines = raw.splitlines()
        assert len(lines) == chunk["rows"]
        for line in lines:
            record = json.loads(line)
            seq += 1
            assert record["observation_seq"] == seq
            if record["kind"] != "book":
                continue
            symbol = record["symbol"]
            receipt = record["received_ms"] * 1000
            for t in times[bisect_left(times, receipt):]:
                if t - receipt >= 15_000_000:
                    break
                key = receipt, seq
                if key > keys[t].get(symbol, (-1,-1)):
                    keys[t][symbol] = key
                    result[t][symbol] = record
    return result, len(state["chunks"]), seq


def main():
    saved = read(HERE / "resumed_forward_final.json")
    gates = read(HERE / "resumed_forward_final_gates.json")
    study = read(HERE / "book_transport_results.json")["replication"]
    micro = read(HERE / "microrep_final.json")
    registered = read(REST / "schedule.json")
    assert registered == read(HERE / "resumed_forward_schedule.json")
    assert hash_file(REST / "schedule.json") == study["schedule_sha256"]
    for name, expected in registered["versions"].items():
        assert sha256((HERE / name).read_bytes().replace(b"\r\n",b"\n")).hexdigest() == expected
    slots = list(range(registered["first"],registered["last"] + 1,300))
    assert len(slots) == registered["slots"] == 18 == saved["receipts"] == study["matched"]
    windows = defaultdict(list)
    for i, slot in enumerate(slots):
        row = study["rows"][i]
        raw = read(REST / f"{slot}.json")
        assert row["rest_sha256"] == hash_file(REST / f"{slot}.json") == saved["slots"][i]["receipt_sha256"]
        assert row["rest_sha256"] == gates["rows"][i]["receipt_sha256"]
        assert raw["external"]["finished"] <= slot <= raw["observed_at"]
        assert row["decision_us"] == int(Decimal(str(raw["observed_at"]))*1_000_000)
        positive = row["original_divergence_signal"]
        assert positive == bool(raw["findings"]["large_trader_divergence"]["sides"])
        for s,q in raw["books"].items():
            assert slot <= q["received_at"] <= raw["observed_at"]
            valid = (0 < q["bid"] < q["ask"] and min(q["bid_contracts"],q["ask_contracts"]) >= 3
                     and q["exchange_at"] <= q["received_at"] and raw["observed_at"]-q["exchange_at"] <= 3)
            assert valid == row["symbols"][s]["rest"]["eligible"]
        windows[row["archive"]].append(row["decision_us"])
    fail_times = [r["first_failed_sample_ms"] * 1000 for r in micro["outcomes"]]
    windows[micro["run"]].extend(fail_times)
    all_books = {}
    for run, clocks in windows.items():
        home = "microrep_20261203" if run == micro["run"] else "book_transport_extension"
        books, chunks, seq = tape(SCRATCH / home / run, clocks)
        all_books.update(books)
        print(run, chunks, "verified chunks;", seq, "verified rows")
    differences = []
    for row in study["rows"]:
        t = row["decision_us"]
        for s in SYMBOLS:
            r = all_books[t][s]
            difference = r["publish_us"] - r["received_ms"]*1000
            saved_quote = row["symbols"][s]["ws"]
            assert r["received_ms"] < t//1000 and r["exchange_us"] <= r["publish_us"]
            assert saved_quote["eligible"] is False and saved_quote["publication_after_local_receipt_us"] == difference > 0
            differences.append(difference)
    print("Native publish minus receipt, microseconds:", min(differences), median(differences),max(differences))
    for outcome, t in zip(micro["outcomes"],fail_times,strict=True):
        assert t//1000 == outcome["decision_ms"]-2000
        failed = []
        for s in SYMBOLS:
            r = all_books[t][s]
            ages = [(t-r["received_ms"]*1000)/1000,(t-r["exchange_us"])/1000,(t-r["publish_us"])/1000]
            if not r["fresh"] or any(age < 0 or age > 3000 for age in ages):
                print("Depth-rank veto", t//1000, s, "receipt, exchange and publication ages, ms:", ages)
                failed.append(s)
        assert set(failed) == set(outcome["issues"]) and outcome["net_usd"] is None
    assert not micro["actual_orders"] and not micro["actual_fills"]
    print("Two depth-rank decision vetoes and 18 public positioning decisions reconciled")


if __name__ == "__main__":
    main()
