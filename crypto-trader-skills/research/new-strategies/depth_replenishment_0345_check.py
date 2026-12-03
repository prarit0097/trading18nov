"""Independently replay a contiguous public tape slice from the 03:45 decision."""
from argparse import ArgumentParser
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import gzip
import json
import zlib

HERE = Path(__file__).resolve().parent
T = 1796269500000
SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
EVIDENCE = HERE / "depth_replenishment_0345_evidence.json.gz"


def freeze(tape, destination):
    raw = tape.read_bytes()
    rows = [json.loads(line) for line in zlib.decompressobj(31).decompress(raw).split(b"\n")[:-1]]
    assert all(r["sequence"] == i for i, r in enumerate(rows))
    assert all(a["wall_ms"] <= b["wall_ms"] and a["mono_us"] <= b["mono_us"] for a,b in zip(rows, rows[1:]))
    beginning = max(i for i,r in enumerate(rows) if r["wall_ms"] < T-22000)
    stop = next((i for i,r in enumerate(rows) if r["wall_ms"] > T+2000), None)
    if stop is None:
        raise SystemExit("Complete entry-window watermark pending: " + str(rows[-1]["wall_ms"]))
    data = {"source_prefix_sha256":sha256(raw).hexdigest(), "source_prefix_bytes":len(raw),
            "source_prefix_rows":len(rows), "start":rows[0], "rows":rows[beginning:stop+1]}
    with destination.open("xb") as handle:
        handle.write(gzip.compress(json.dumps(data,separators=(",",":")).encode(),mtime=0))


def read_book(r, strict):
    if r is None:
        return None
    m = r["message"]
    if not (0 <= m["ts"]-m["lts"] <= 3000000) or (strict and m["ts"] > 1000*r["wall_ms"]):
        return None
    asks,bids = [[(Decimal(p), Decimal(q)) for p,q in m[side]] for side in ("a","b")]
    if min(len(asks),len(bids)) < 8 or min(asks[0][1],bids[0][1]) < 3 or bids[0][0]>=asks[0][0]:
        return None
    for levels,sign in [(bids,-1),(asks,1)]:
        if any(min(p,q)<=0 for p,q in levels) or any(sign*(v[0]-u[0])<=0 for u,v in zip(levels,levels[1:])):
            return None
    result = {"mid":(asks[0][0]+bids[0][0])/2, "spread":asks[0][0]-bids[0][0]}
    for lo,hi,name in ((0,2,"near"),(2,8,"deep")):
        buy = sum(v[1] for v in bids[lo:hi])
        sell = sum(v[1] for v in asks[lo:hi])
        result[name] = (buy-sell)/(buy+sell)
    return result


def assess(evidence):
    data = json.loads(gzip.decompress(evidence.read_bytes()))
    r = data["rows"]
    assert data["start"]["message"]["type"] == "capture_start"
    assert data["start"]["wall_ms"] < r[0]["wall_ms"] < T-22000
    assert r[-2]["wall_ms"] <= T+2000 < r[-1]["wall_ms"] < T+600000
    assert all(b["sequence"] == a["sequence"]+1 and a["wall_ms"]<=b["wall_ms"] and
               a["mono_us"]<=b["mono_us"] for a,b in zip(r,r[1:]))
    result = {"source_rows":len(r),"watermark_ms":r[-1]["wall_ms"],"models":{}}
    for strict,name in ((False,"relative"),(True,"strict")):
        coins={}
        for symbol in SYMBOLS:
            tape=[row for row in r if row["message"].get("type")=="ob_l2" and row["message"].get("sy")==symbol]
            points=[]
            for boundary in (T-20000,T-10000,T):
                points.append(next((v for v in reversed(tape) if boundary-2000 <= v["wall_ms"] < boundary), None))
            entry=next((v for v in tape if T < v["wall_ms"] <= T+2000),None)
            parsed = [read_book(v,strict) for v in points]
            reasons=[]
            if None in parsed:
                reasons.append("ineligible snapshot")
            elif any(x["message"]["lts"]>=y["message"]["lts"] for x,y in zip(points,points[1:])):
                reasons.append("repeated update")
            else:
                a,b,c=parsed
                delta=c["near"]-a["near"]
                direction=(delta>0)-(delta<0)
                if abs(delta)<Decimal(".20"): reasons.append("shift below 0.20")
                if direction*(b["near"]-a["near"])<0 or direction*(c["near"]-b["near"])<0: reasons.append("non-monotonic")
                if direction*c["near"]<=0: reasons.append("near imbalance sign")
                if direction*c["deep"]>=0: reasons.append("deeper imbalance sign")
                if abs(c["mid"]-a["mid"])>a["spread"]: reasons.append("midpoint drift")
            coins[symbol]={"decision_receipts":[v["sequence"] if v else None for v in points],
                           "pattern_failures":reasons,"usable_entry":read_book(entry,strict) is not None,
                           "entry_receipt":entry["sequence"] if entry else None}
        result["models"][name]=coins
    selected={v["sequence"]:v for v in r}
    assert all(v["pattern_failures"] and v["usable_entry"] for v in result["models"]["relative"].values())
    assert all(v["pattern_failures"] and not v["usable_entry"] for v in result["models"]["strict"].values())
    deltas=[]
    for symbol, item in result["models"]["relative"].items():
        rows=[selected[n] for n in item["decision_receipts"]+[item["entry_receipt"]]]
        deltas.extend(row["message"]["ts"]-row["wall_ms"]*1000 for row in rows)
        item["smallest_top_size_contracts"]=int(min(Decimal(row["message"][side][0][1]) for row in rows for side in ("a","b")))
    result["publication_minus_receipt_us"]=[min(deltas),max(deltas)]
    assert result["publication_minus_receipt_us"]==[112748,117678]
    return result


if __name__ == "__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--source-tape", type=Path)
    parser.add_argument("--evidence",type=Path,default=EVIDENCE)
    args=parser.parse_args()
    if args.source_tape:
        freeze(args.source_tape,args.evidence)
    print(json.dumps(assess(args.evidence),indent=2))
