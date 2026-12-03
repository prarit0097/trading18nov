"""Independently replay both diagnostic neighborhoods on the sealed public feed."""
import gzip,json
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from aggregate_sweep_nearby import F, ROOT, SLOTS
from aggregate_sweep_forward_audit import WIRE, independent_rosters, native_candidates, verify_pick
from paired_clock import arm
from paired_clock_checks import evidence_index, inspect
from aligned_pair_checks import provider_bounds
from sweep_depletion import FIVE, at, read
def verify_slot(t, ref, terms, prior, lines):
    row=json.loads(gzip.decompress((ROOT/f'aggregate_sweep_nearby_{t}.json.gz').read_bytes()))
    prefix=b''.join(lines[:row['source_records']])
    assert sha256(prefix).hexdigest()==row['source_prefix_sha256']
    data=[json.loads(line) for line in prefix.splitlines()]
    idx=evidence_index(data); counts=Counter(); extra=Counter(); thresholds=[]; cache={}
    def measure(u):
        if u not in cache:
            cache[u]=None
            for p in reversed(prior):
                try: limits=provider_bounds(p,ref,u,True)
                except (AssertionError,KeyError,ValueError): continue
                check=arm(data,terms,u,p,ref)
                assert check['state']=='measured'
                inspect(check,idx,terms,u,limits,extra)
                phase=at(u,data,FIVE,list(map(float,limits)))
                cache[u]=phase,check['per_coin']
                break
        return cache[u]
    for u,case in zip(range(t-30,t+31),row['rows'],strict=True):
        assert case['t']==u
        ante, now, entry=(measure(v) for v in (u-70,u-10,u))
        if None in (ante,now,entry):
            assert case['status']=='missing_causal_probe'
            counts['clock_proof_unavailable']+=1
            continue
        counts['clock_proven']+=1
        ready=lambda rec:{s for s,parts in rec.items() if any(not limit['reasons'] for limit in parts['sides'].values())}
        d,e=(ready(a[1]) for a in (now,entry))
        assert d==set(case['decision_ready']) and e==set(case['entry_ready'])
        counts['four_decision_books']+=len(d)>=4
        counts['four_entry_books']+=len(e)>=4
        counts['both']+=len(d)>=4 and len(e)>=4
        projection=native_candidates(ante[0],now[0],terms)
        for is_strict,key in ((True,'strict'),(False,'aggregate')):
            options=independent_rosters(projection,now[1],terms,is_strict)
            verify_pick(options[0] if options else None,case[key])
            counts[key+'_signal']+=bool(options)
        rooms={s:room for s,(side,room) in projection.items() if not now[1][s]['sides'][str(side)]['reasons']}
        assert rooms=={s:Decimal(room) for s,room in case['rooms'].items()}
        counts['four_viable_signal_projections']+=len(rooms)>=4
        counts['at_least_two_positive_rooms']+=sum(room>0 for _,room in projection.values())>=2
        if len(rooms)>=4: thresholds.append(sum(sorted(rooms.values(),reverse=True)[:4]))
    assert all(counts[k]==v for k,v in row['counts'].items()),(t,counts,row['counts'])
    return dict(counts), dict(extra), str(max(thresholds)) if thresholds else None


def main():
    if WIRE.exists():
        from aggregate_sweep_forward_audit import SOURCE

        source = json.loads(gzip.decompress(SOURCE.read_bytes()))
        report = json.loads(gzip.decompress((ROOT/"aggregate_sweep_forward_results.json.gz").read_bytes()))
        terms, wire = source["products"], gzip.decompress(WIRE.read_bytes())

        def proof(t, u):
            return report["windows"][str(t)]["probes_and_frames"][str(u)]["probe"]
    else:
        source = read(F/"registration.json")
        terms, wire = read(F/"products.json")["products"], (F/"native.jsonl").read_bytes()

        def proof(t, u):
            return read(F/f"frame-{u}.json")["probe"]

    lines = [line for line in wire.splitlines(keepends=True) if line.endswith(b"\n")]
    for t in SLOTS:
        prior = [proof(t,u) for u in (t-70,t-10,t)]
        print(t,verify_slot(t, source["reference"], terms, prior, lines),flush=True)


if __name__ == "__main__":
    main()
