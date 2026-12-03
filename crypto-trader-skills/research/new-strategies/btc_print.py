"""Replay the preregistered BTC print-size disagreement on two Delta venues."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import sys

import alt_public_capture as public
from basket_replay import SYMBOLS
from btc_print_capture import ROOT, OUTPUT, PROTOCOL
from crosslead_v2 import load
from lag_response import clocks
from peer_public_capture import source_job
from shock_recovery import BLOCKS, cut, evaluate, indexed

MARKETS = ROOT/"btc_print_markets.json.gz"
RESULT = ROOT/"btc_print_results.json.gz"


def flag(t, minutes):
    rows = [minutes.get(k) for k in range(t-300,t-60,60)]
    if not all(rows):
        return "missing_minutes",None
    halves = [rows[:2],rows[2:]]
    if any(sum(r[k] for r in half)==0 for half in halves for k in (5,6)):
        return "missing_size_group",None
    large = [sum(r[3] for r in half) for half in halves]
    small = [sum(r[4] for r in half) for half in halves]
    if large[0]*large[1]<=0:
        return "large_not_persistent",None
    if any(a*b>=0 for a,b in zip(large,small)):
        return "small_not_opposing",None
    if (rows[-1][2]-rows[0][1])*large[0]<=0:
        return "price_disagrees",None
    return "signal",1 if large[0]>0 else -1


def capture(selected):
    manifest = json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    market_specs = json.loads(gzip.decompress((ROOT/"shock_recovery_inputs.json.gz").read_bytes()))
    public.CACHE = Path("F:/Trade-research-scratch/btc-prints/delta")
    public.CACHE.mkdir(parents=True,exist_ok=True)
    doc = {k:market_specs[k] for k in ("demo_products","production_products","production_product_receipts")}
    doc["flow_sha256"] = public.digest(OUTPUT.read_bytes())
    doc["periods"] = {}
    names = [*SYMBOLS,*("MARK:"+s for s in SYMBOLS)]
    for label,candidates in selected.items():
        by_date = defaultdict(set)
        for t,_ in candidates:
            for u in range(t-60,t+601,60):
                by_date[u//86400].add(u)
        keep = {u for group in by_date.values() for u in group}
        demo = load(label,manifest)
        tasks = [(s,"1m",group) for group in by_date.values() for s in names]
        with ThreadPoolExecutor(4) as workers:
            production = list(workers.map(source_job,tasks))
        doc["periods"][label] = dict(demo={s:cut(demo[s],keep) for s in names},
            demo_manifest=manifest[label],production=production)
    buf = gzip.compress(json.dumps(doc,sort_keys=True,separators=(",",":")).encode(),mtime=0)
    if MARKETS.exists():
        assert MARKETS.read_bytes()==buf
    else:
        MARKETS.write_bytes(buf)


def main():
    assert public.digest((ROOT/"btc_print_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==PROTOCOL
    flow = OUTPUT.read_bytes()
    inputs = json.loads(gzip.decompress(flow))
    assert inputs["protocol"]==PROTOCOL
    rows = [row for day in inputs["days"] for row in day["minutes"]]
    minutes = {r[0]:r for r in rows}
    assert len(minutes)==len(rows)
    selected, counts = {},{}
    for label in BLOCKS:
        events = []
        reasons = Counter()
        for t in clocks(label):
            reason,side = flag(t,minutes)
            reasons[reason]+=1
            if side:
                events.append((t,dict.fromkeys(SYMBOLS,side)))
        selected[label],counts[label] = events,dict(reasons)
    if "--capture" in sys.argv:
        capture(selected)
    market_data = MARKETS.read_bytes()
    markets = json.loads(gzip.decompress(market_data))
    assert markets["flow_sha256"]==public.digest(flow)
    result = dict(flow_sha256=public.digest(flow),markets_sha256=public.digest(market_data),blocks={},new_orders=0)
    for label,events in selected.items():
        block=markets["periods"][label]
        prod=defaultdict(list)
        for receipt in block["production"]:
            prod[receipt["symbol"]].extend(receipt["rows"])
        assert all(len({r[0] for r in records})==len(records) for records in prod.values())
        val=dict(reasons=counts[label],long_signals=sum(s[SYMBOLS[0]]>0 for _,s in events))
        for venue, data in (("demo",block["demo"]),("production",prod)):
            val[venue] = evaluate(indexed(data),markets[venue+"_products"],events)
            summary=val[venue]["standalone"]
            print(label,venue,val["reasons"],summary["wins"],"/",summary["n"],summary["totals"],val[venue]["account"]["terminal_net"])
        result["blocks"][label]=val
    encoded=gzip.compress(json.dumps(result,separators=(",",":"),allow_nan=False).encode(),mtime=0)
    if "--write" in sys.argv:
        RESULT.write_bytes(encoded)
    assert json.loads(gzip.decompress(RESULT.read_bytes()))==result


if __name__=="__main__":
    main()
