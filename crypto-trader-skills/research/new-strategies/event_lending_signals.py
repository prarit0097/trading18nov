"""Enroll unique, funding-clear Delta minutes using confirmed Aave events only."""
from collections import deque
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

from seasonal_room import read

ROOT = Path(__file__).resolve().parent
SPEC = "d9c05e7deab86bd14cde0737aa46a9f7710a3b4f57032483a8483f975ddf6e66"
HURDLE = 100_000 * 10**6


def enroll(events, start, end):
    ordered = sorted(events, key=lambda e: (e["confirmed"],e["block"],e["index"]))
    assert len(events) == len({(e["block_hash"],e["index"]) for e in events})
    window = deque()
    debt = 0
    triggers = []
    for timestamp, group in groupby(ordered,key=lambda e:e["confirmed"]):
        while window and window[0][0] <= timestamp - 900:
            debt -= window.popleft()[1]
        new = list(group)
        assert all(e["asset"] in ("USDC","USDT") and isinstance(e["debt"],int) and e["debt"] >= 0 for e in new)
        delta = sum(e["debt"] for e in new)
        prior = debt
        debt += delta
        window.append((timestamp,delta))
        entry = (timestamp // 60 + 2) * 60
        if start <= entry < end and prior < HURDLE <= debt:
            triggers.append(dict(confirmed=timestamp,entry=entry,prior_units_e6=prior,
                                 added_units_e6=delta,total_units_e6=debt,
                                 group=[[e["block"],e["index"]] for e in new]))
    minutes = sorted({r["entry"] for r in triggers})
    denied = [t for t in minutes if not 0 < t%3600 < 3000]
    return dict(state="verified",all_triggers=triggers,unique_entries=minutes,
                funding_veto=denied,tradable=sorted(set(minutes)-set(denied)))


def verify_coverage(block):
    first = block["first"]["at"]["n"]
    last = block["last"]["before"]["n"]
    lower,upper = block["period_start"],block["period_end"]
    assert block["first"]["before"]["ts"] < block["collection_start"] <= block["first"]["at"]["ts"]
    assert block["collection_start"] <= lower - 3600
    assert block["last"]["before"]["ts"] < upper <= block["last"]["at"]["ts"]
    proof = block["prefix_proof"]
    assert proof["last_omitted"] == block["first"]["before"]
    assert proof["latest_omitted_confirmation"]["n"] == first + 11
    assert proof["latest_omitted_confirmation"]["ts"] <= lower - 1020
    assert set(block["ranges"]) == {"mev","routescan"}
    for pages in block["ranges"].values():
        assert pages[0]["start"] == first and pages[-1]["end"] == last
        assert all(a["end"] + 1 == b["start"] for a,b in zip(pages,pages[1:]))
        assert all("error" not in p and p["start"] <= p["end"] and 0 <= p["count"] < 1000 for p in pages)
        assert sum(p["count"] for p in pages) == block["all_logs"]
    assert len(block["events"]) + block["nonqualifying_assets"] == block["all_logs"]
    assert all(first <= e["block"] <= last and e["at"] < e["confirmed"] for e in block["events"])


def run():
    assert sha256((ROOT/"event_lending_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    source = ROOT/"event_lending_chain.json.gz"
    chain = read(source)
    assert chain["protocol"] == SPEC and set(chain["blocks"]) == {"september","october"}
    blocks = {}
    for name,block in chain["blocks"].items():
        verify_coverage(block)
        blocks[name] = enroll(block["events"],block["period_start"],block["period_end"])
    out = dict(protocol=SPEC,source_sha256=sha256(source.read_bytes()).hexdigest(),blocks=blocks,orders=0)
    dest = ROOT/"event_lending_signals.json"
    if dest.exists():
        assert json.loads(dest.read_bytes()) == out
    else:
        dest.write_text(json.dumps(out,sort_keys=True,indent=2)+"\n",encoding="utf8",newline="\n")
    return out


if __name__=="__main__":
    for name,block in run()["blocks"].items():
        print(name,len(block["all_triggers"]),len(block["funding_veto"]),block["tradable"])
