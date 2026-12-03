"""Fixed retrospective +/-30s sweep opportunity census around a registered public clock."""
from argparse import ArgumentParser
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json

from aggregate_sweep_forward import F, ROOT, SLOTS
from aggregate_sweep import select
from aligned_pair_checks import provider_bounds
from sweep_depletion import FIVE, at, decide, public_checks, read


def bounded(probes, ref, second):
    for clock in reversed(probes):
        try:
            bounds=provider_bounds(clock,ref,second,True)
        except (AssertionError, KeyError, ValueError):
            continue
        if bounds is not None:
            return list(map(float,bounds))
    return None


def window(t):
    source=read(F/"registration.json")
    terms=read(F/"products.json")["products"]
    assert source["slots"]==list(SLOTS)
    prior=[read(F/f"frame-{u}.json")["probe"] for u in (t-70,t-10,t)]
    end=(t+33)*1000
    raw=(F/"native.jsonl").read_bytes()
    data=[]; sig=sha256()
    for line in raw.splitlines(keepends=True):
        if not line.endswith(b"\n"):
            break
        row=json.loads(line)
        if row["wall_ms"]>end:
            break
        assert row["sequence"]==len(data)
        data.append(row);sig.update(line)
    else:
        raise AssertionError("Full original neighborhood unavailable")
    assert data and data[-1]["wall_ms"]>=(t+31)*1000
    assert all(a["wall_ms"]<=b["wall_ms"] and a["mono_us"]<=b["mono_us"] for a,b in zip(data,data[1:]))
    counts=Counter()
    rows=[]
    for clock in range(t-30,t+31):
        ref=source["reference"]
        bounds=[bounded(prior,ref,sec) for sec in (clock-70,clock-10,clock)]
        if any(b is None for b in bounds):
            counts["clock_proof_unavailable"]+=1
            rows.append(dict(t=clock,status="missing_causal_probe"))
            continue
        first,last,entry=(at(sec,data,FIVE,off) for sec,off in zip((clock-70,clock-10,clock),bounds))
        candidate=decide(first,last,terms)
        relaxed=select(candidate,terms)
        positive=sum(D(v["room"])>0 for v in candidate["legs"].values() if v["room"] is not None)
        base_ready=list(s for s,d in candidate["ioc"].items() if any(not a["reasons"] for a in d.values()))
        entry_ready=list(s for s,d in public_checks(entry,terms).items() if any(not a["reasons"] for a in d.values()))
        rooms={s:candidate["legs"][s]["room"] for s in relaxed["viable"]}
        totals=sorted((D(x) for x in rooms.values()),reverse=True)
        best_aggregate=str(sum(totals[:4])) if len(totals)>=4 else None
        counts["clock_proven"]+=1
        counts["four_decision_books"]+=len(base_ready)>=4
        counts["four_entry_books"]+=len(entry_ready)>=4
        counts["four_viable_signal_projections"]+=len(rooms)>=4
        counts["at_least_two_positive_rooms"]+=positive>=2
        counts["aggregate_signal"]+=relaxed["flexible"] is not None
        counts["strict_signal"]+=candidate["selected"] is not None
        rows.append(dict(t=clock,status="scored",positive_legs=positive,decision_ready=base_ready,entry_ready=entry_ready,
                         rooms=rooms,best_four_cost_room=best_aggregate,
                         aggregate=relaxed["flexible"],strict=candidate["selected"],
                         reasons={s:v["reason"] for s,v in candidate["legs"].items()}))
    assert len(rows)==61 and counts["clock_proven"]+counts["clock_proof_unavailable"]==61
    return dict(slot=t,counts=dict(counts),source_prefix_sha256=sig.hexdigest(),source_records=len(data),rows=rows,
                diagnostic="retrospective all clocks, unchanged live schedule, no probability inference",orders=0)


if __name__=="__main__":
    cli=ArgumentParser()
    cli.add_argument("slot",type=int,choices=SLOTS)
    cli.add_argument("--write",action="store_true")
    args=cli.parse_args()
    r=window(args.slot)
    p=ROOT/f"aggregate_sweep_nearby_{args.slot}.json.gz"
    body=json.dumps(r,sort_keys=True,separators=(",",":")).encode()
    if args.write:
        p.write_bytes(gzip.compress(body,mtime=0))
    assert gzip.decompress(p.read_bytes())==body
    print(r["counts"])
