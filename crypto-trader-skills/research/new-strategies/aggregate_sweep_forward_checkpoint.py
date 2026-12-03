"""Save independently verified public evidence while later clocks run."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import gzip
import json

from aggregate_sweep_forward import BENCHMARK, F, REG, ROOT, SLOTS, blob, digest, endpoint, read
from aggregate_sweep_forward_audit import evidence_index, verify_window
from aligned_pair_checks import provider_bounds


def run(t, terminal=False):
    source=read(F/"registration.json")
    assert source["protocol_sha256"]==digest(REG)
    assert source["benchmark_sha256"]==digest(BENCHMARK)
    assert source["slots"]==list(SLOTS)
    terms=read(F/"products.json")["products"]
    witness=F/f"witness-{t}.json"
    proposal=read(witness)
    seal=read(F/f"seal-{t}.json")
    assert seal["sha256"]==digest(witness) and seal["valid"] and proposal["entry"]==t
    clocks = (t-70,t-10,t,t+600) if terminal else (t-70,t-10,t)
    frames={str(u):read(F/f"frame-{u}.json") for u in clocks}
    raw=(F/"native.jsonl").read_bytes()
    rows=[];pin=sha256()
    crossed=False
    for line in raw.splitlines(keepends=True):
        if not line.endswith(b"\n"):
            break
        row=json.loads(line)
        if row["wall_ms"]>(clocks[-1]+3)*1000:
            crossed=True
            break
        assert row["sequence"]==len(rows)
        rows.append(row);pin.update(line)
    assert crossed
    assert all(a["wall_ms"]<=b["wall_ms"] and a["mono_us"]<=b["mono_us"] for a,b in zip(rows,rows[1:]))
    assert all(f["bounds"] is not None for f in frames.values())
    _, upper=provider_bounds(frames[str(t-10)]["probe"],source["reference"],t,True)
    saved=seal["saved"]
    wall,mono=source["reference"]
    assert abs(saved[0]-wall-saved[1]+mono)<=10**7
    assert seal["lead_s"]==t-saved[0]/1e9-float(upper)/1000>0

    choices=proposal["choices"]
    # This checkpoint is specifically for a no-offer window; return evidence only after its deadline otherwise.
    assert choices["aggregate"]["flexible"] is None and choices["strict"]["selected"] is None
    raw_frames={int(u):r["phase"] for u,r in frames.items()}
    diagnostics={arm:endpoint(t,raw_frames,None,choices["strict"],terms) for arm in ("aggregate","strict")}
    observation=dict(probes_and_frames=frames,proposal=proposal,seal=seal,comparison=diagnostics)
    counters=Counter()
    verify_window(t,observation,rows,evidence_index(rows),source["reference"],terms,counters)
    status = "terminal_no_candidate" if terminal else "sealed_no_candidate"
    return dict(slot=t,status=status,wire_prefix_sha256=pin.hexdigest(),wire_records=len(rows),
                terminal_endpoint_pending_at_saved_checkpoint=not terminal,reference=source["reference"],terms=terms,
                protocol_sha256=source["protocol_sha256"],benchmark_sha256=source["benchmark_sha256"],
                verification=dict(counters),observation=observation,account_orders=0)


if __name__=="__main__":
    cli=ArgumentParser()
    cli.add_argument("slot",type=int,choices=SLOTS)
    cli.add_argument("--write",action="store_true")
    cli.add_argument("--terminal",action="store_true")
    args=cli.parse_args()
    data=run(args.slot,terminal=args.terminal)
    artifact = "terminal" if args.terminal else "witness"
    out=ROOT/f"aggregate_sweep_forward_{args.slot}_{artifact}.json.gz"
    if args.write:
        with out.open("xb") as f:f.write(gzip.compress(blob(data),mtime=0))
    assert gzip.decompress(out.read_bytes())==blob(data)
    print(out.name,digest(out),data["verification"],data["observation"]["seal"]["lead_s"])
