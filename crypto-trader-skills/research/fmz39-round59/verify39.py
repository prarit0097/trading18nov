"""Independently check the native source's no-order window against raw quotes."""
import csv
import gzip
import json
from decimal import Decimal
from hashlib import file_digest, sha256
from itertools import zip_longest
from pathlib import Path

ROOT = Path(__file__).parent
SCALE = 100_000_000
HURDLE = 70_000
SHARED = ROOT.parent.parent / "round57" / "fmz30"


def hash_file(file):
    with file.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def file_for(venue, symbol):
    if venue == "binance" and symbol == "BTCUSDT":
        return SHARED / "binance-quotes.csv.gz"
    return ROOT / f"2021-09-01-{venue}-{symbol}-quotes.csv.gz"


def exact_price(value):
    n = Decimal(value) * SCALE
    assert n == n.to_integral_value()
    return int(n)


def source_quotes(file, venue, symbol, times):
    with gzip.open(file, "rt", encoding="ascii", newline="") as stream:
        source = iter(csv.DictReader(stream))
        upcoming, active = next(source, None), None
        for poll in times:
            while upcoming and int(upcoming["local_timestamp"]) <= poll:
                assert (upcoming["exchange"], upcoming["symbol"]) == (venue, symbol)
                active = upcoming
                upcoming = next(source, None)
            if active and active["bid_price"] and active["ask_price"]:
                received = int(active["local_timestamp"])
                bid, ask = [exact_price(active[field]) for field in ("bid_price", "ask_price")]
                yield [received, bid, ask] if 0 < bid <= ask else None
            else:
                yield None


def main():
    job_file = ROOT / "native39_job.json.gz"
    job = json.loads(gzip.decompress(job_file.read_bytes()))
    first_file = ROOT / "native39-first.json"
    first = first_file.read_bytes()
    assert first == (ROOT / "native39-repeat.json").read_bytes()
    native = json.loads(first)
    assert native["job_sha256"] == hash_file(job_file)
    assert native["host_sha256"] == hash_file(ROOT / "probe39.cjs")
    assert native["source_sha256"] == sha256(job["source"].encode()).hexdigest()
    assert hash_file(ROOT / "author.html") == job["source_provenance"]["html_sha256"]
    assert hash_file(ROOT / "39.md") == job["source_provenance"]["md_sha256"]
    count = 172800 - job["first_index"]
    assert native["source_polls"] == count and native["last_index_exclusive"] == 172800
    assert native["orderIntent"] is None
    assert native["counts"] == {"account": [1, 1, 1], "ticker": [count] * 3,
                                "order": 0, "sleep": count, "logs": 0}
    times = range(job["start_us"], job["start_us"] + 172800 * job["step_us"], job["step_us"])
    raw = []
    for (venue, symbol), meta in zip(job["venue_route"], job["raw_inputs"], strict=True):
        file = file_for(venue, symbol)
        assert meta["sha256"] == hash_file(file)
        raw.append(source_quotes(file, venue, symbol, times))

    checked = [0, 0]
    for i, (independent, staged) in enumerate(zip(zip(*raw, strict=True), zip(*job["tape"], strict=True), strict=True)):
        assert independent == staged
        checked[0] += 1
        if i < job["first_index"]:
            assert not all(staged)
            continue
        (_, a_bid, a_ask), (_, b_bid, b_ask), (_, c_bid, c_ask) = independent
        assert c_bid * (a_bid - HURDLE) <= b_ask * SCALE
        assert b_bid * SCALE <= c_ask * (a_ask + HURDLE)
        checked[1] += 1

    assert checked == [172800, count]
    result = {"raw_files_verified": len(raw), "raw_selected_samples_verified": 3 * checked[0],
              "independent_no_trigger_polls": checked[1], "native_replay_sha256": hash_file(first_file),
              "verifier_sha256": hash_file(Path(__file__))}
    (ROOT / "verified39-native.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8", newline="\n")
    print(result)

if __name__ == "__main__":
    main()
