"""Independently check the fixed 80-second tape using integer NTP wire arithmetic."""
from collections import Counter
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import gzip
import json

BASE = Path(__file__).resolve().parent
SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")


def ntp_interval(row):
    wire = bytes.fromhex(row["reply"])
    assert wire[0] & 7 == 4 and wire[0] >> 6 != 3 and (wire[0] >> 3) & 7 in (3, 4)
    assert 0 < wire[1] < 16 and wire[24:32].hex() == row["origin"]
    assert sha256(wire).hexdigest() == row["response_sha256"]
    tx, remote_rx, remote_tx = [
        F(int.from_bytes(wire[i:i + 8], "big"), 1 << 32) - 2208988800 for i in (24, 32, 40)
    ]
    rx = F.from_float(row["received"])
    # For these sealed replies, the reference timestamp predates the transmission.
    # The providers' last synchronization times do not set an expiry for future clocks.
    reference = F(int.from_bytes(wire[16:24], "big"), 1 << 32) - 2208988800
    assert 0 < reference <= remote_tx
    assert abs(tx - F.from_float(row["sent"])) < F(1, 1_000_000)
    assert 0 <= remote_tx - remote_rx <= rx - tx
    assert abs(rx - tx - F.from_float(row["elapsed"])) <= F(1,100)
    root_half = F(int.from_bytes(wire[4:8], "big", signed=True), 2 * 65536)
    dispersion = F(int.from_bytes(wire[8:12], "big"), 65536)
    margin = max(0,root_half) + dispersion
    return 1000 * (remote_tx - rx - margin), 1000 * (remote_rx - tx + margin)


def intersection(bounds):
    assert bounds
    lo, hi = max(p[0] for p in bounds), min(p[1] for p in bounds)
    assert lo <= hi
    return lo, hi


def approx(a,b):
    # NTP packet stamps are fixed-point; the reference code converts to UNIX double.
    return abs(float(a)-float(b)) <= .001


def bracket(c, rec):
    assert c["returncode"] == 0
    duration = F.from_float(c["t1"]) - F.from_float(c["t0"])
    assert abs(duration - F.from_float(c["elapsed"])) <= F(1,100)
    assert all(F.from_float(r["received"])*1000 <= rec["start_ms"] for r in c["before"])
    assert all(F.from_float(r["sent"])*1000 >= rec["nominal_end_ms"] for r in c["after"])
    endpoints = []
    for phase in ("before", "after"):
        assert {r["server"] for r in c[phase]} == {"time.google.com", "time.windows.com"}
        endpoints.append(intersection([ntp_interval(r) for r in c[phase]]))
    padding = 1 + max(duration,F.from_float(c["elapsed"]))/2
    return min(i[0] for i in endpoints)-padding, max(i[1] for i in endpoints)+padding


def select(epoch, snapshots):
    # A decision cannot order a receipt in the same coarse clock bucket.
    if any(row["received_ms"] == epoch for row in snapshots):
        return None
    earlier = [row for row in snapshots if row["received_ms"] < epoch]
    return max(earlier,key=lambda r:r["observation_seq"]) if earlier else None


def valid(row, epoch, lo, hi):
    if row is None:
        return False
    # Both inequalities use the endpoint least favourable to the claim.
    return (0 < float(row["bid"]) < float(row["ask"]) and
            min(float(row["bid_contracts"]),float(row["ask_contracts"])) >= 3 and
            row["exchange_us"] <= row["publish_us"] <= (row["received_ms"] + lo)*1000 and
            (epoch+hi)*1000 - row["exchange_us"] <= 3_000_000)


def negative_fixtures():
    q = dict(bid=1, ask=2, bid_contracts=3, ask_contracts=3, observation_seq=1,
             received_ms=999, exchange_us=1_199_000, publish_us=1_199_000)
    assert not valid(q, 1000, 0, 0) and valid(q, 1000, 200, 210)
    assert not valid(q, 1000, 199, 210)
    assert not valid(q, 4000, 200, 210)
    assert not valid(dict(q, exchange_us=q["publish_us"]+1),1000,200,210)
    assert select(1000,[q,dict(q,observation_seq=2,received_ms=1000)]) is None
    assert select(1000,[q,dict(q,observation_seq=2,received_ms=1001)]) == q


def check():
    negative_fixtures()
    initial = json.loads((BASE/"observer_clock_results.json").read_bytes())
    previous = intersection([ntp_interval(s) for triplet in initial["rounds"] for s in triplet if "reply" in s])
    assert all(approx(x,y) for x,y in zip(previous,initial["results"]["overlap_ms"]))
    pack = (BASE/"aligned_books_evidence.json.gz").read_bytes()
    doc = json.loads(gzip.decompress(pack))
    replay = json.loads((BASE/"aligned_books_results.json").read_bytes())
    assert replay["evidence_sha256"] == sha256(pack).hexdigest()
    rec, c, raw = doc["recorder"],doc["calibration"],doc["quotes_and_controls"]
    assert rec["source"] == "wss://socket-ind-pub.testnet.deltaex.org"
    assert rec["terminal"] == "duration_reached" and rec["connection"] == 1
    assert sha256((BASE/"passive_microtape.mjs").read_bytes()).hexdigest() == rec["program_sha256"] == c["recorder_sha256"]
    assert sha256((BASE/"aligned_books_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest() == c["protocol"]
    central = bracket(c,rec)
    assert all(approx(x,y) for x,y in zip(central,replay["calibration"]["offset_ms"]))
    controls = [r for r in raw if r["kind"] == "control"]
    assert [q["event"] for q in controls] == ["connection_open","subscribed","connection_end"]
    assert rec["start_ms"] <= controls[0]["received_ms"] <= controls[1]["received_ms"] < rec["start_ms"] + 10000
    assert controls[-1]["received_ms"] >= rec["nominal_end_ms"]
    assert any(ch["name"] == "ob_l1" and set(ch["symbols"]) == set(SYMBOLS) for ch in controls[1]["channels"])
    books = {s:[r for r in raw if r.get("symbol")==s and r["kind"]=="book"] for s in SYMBOLS}
    for s, rows in books.items():
        assert len(rows)==rec["counts"][s]["book"]
        assert all(l["received_ms"] <= r["received_ms"] and l["observation_seq"] < r["observation_seq"]
                   and l["exchange_us"] <= r["exchange_us"] and l["publish_us"] <= r["publish_us"]
                   for l,r in zip(rows,rows[1:]))
    start = ((rec["start_ms"]+10000+999)//1000)*1000
    clock_list = list(range(start,rec["nominal_end_ms"],1000))
    assert [r["local_ms"] for r in replay["clocks"]] == clock_list
    counts = Counter()
    for epoch, ref in zip(clock_list,replay["clocks"]):
        assert not any(a["received_ms"]==epoch for a in controls)
        for arm, (lo,hi) in (("uncorrected",(0,0)),("corrected", central)):
            accepted = 0
            for s, quotes in books.items():
                quote = select(epoch,quotes)
                passed = valid(quote,epoch,lo,hi)
                got = ref["symbols"][s]
                assert got["seq"] == quote["observation_seq"] and passed == (not got["outcomes"][arm])
                counts[arm,s] += passed
                accepted += passed
            counts[arm,"four"] += accepted==4
            assert ref["all_pass"][arm] == (accepted==4)
    assert len(clock_list) == 70
    print("Initial NTP bounds ms:",[float(i) for i in previous])
    print("Bracketing bounds ms:",[float(i) for i in central])
    for arm in ("uncorrected","corrected"):
        print(arm, [counts[arm,s] for s in (*SYMBOLS,"four")])


if __name__ == "__main__":
    check()
