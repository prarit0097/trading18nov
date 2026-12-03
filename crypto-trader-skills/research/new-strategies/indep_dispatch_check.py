"""Recheck four fixed native books on every calibrated observation of the separate sweep archive."""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import argparse
import gzip
import json

from aggregate_sweep_forward_audit import raw_records, verify
from paired_clock import FIVE, arm
from paired_clock_checks import evidence_index, inspect, provider_bounds
from roster_books_checks import verify_budget
from sweep_depletion import at, public_checks

ROOT=Path(__file__).resolve().parent
FILES=['aggregate_sweep_forward_'+name for name in ('wire.jsonl.gz','source.json.gz','results.json.gz')]
MODES={'simultaneous_1':(1,1,1,1),'serial':(1,2,3,4),'simultaneous_4':(4,4,4,4)}


def run():
    blobs=[(ROOT/name).read_bytes() for name in FILES]
    wire=gzip.decompress(blobs[0])
    source,report=[json.loads(gzip.decompress(b)) for b in blobs[1:]]
    verified=verify(wire,source)
    rows=raw_records(wire,source['terminal'])
    index=evidence_index(rows)
    terms,reference=source['products'],source['reference']
    counters=Counter()
    cases=[]
    for slot in source['slots']:
        witness=report['windows'][str(slot)]['probes_and_frames']
        for instant in (slot-70,slot-10,slot,slot+600):
            case={'original_window':slot,'t':instant,'initial':'unknown'}
            cases.append(case)
            probe=witness[str(instant)]['probe']
            base=arm(rows,terms,instant,probe,reference)
            if base['state']!='measured':
                continue
            offsets=provider_bounds(probe,reference,instant,True)
            inspect(base,index,terms,instant,offsets,counters)
            candidates=sorted(tuple(sorted(opt['sides'])) for opt in base['options'] if all(v==1 for v in opt['sides'].values()))
            case['feasible_any_side']=bool(base['options'])
            case['buy_qualified_symbols']=[s for s in FIVE if not base['per_coin'][s]['sides']['1']['reasons']]
            case['buy_reasons']={s:base['per_coin'][s]['sides']['1']['reasons'] for s in FIVE}
            case['book_clock_failure']={s:[k for k in ('older_than_3s','unproven_publication','future_update','bad_native_order') if base['per_coin'][s]['books'][k]] for s in FIVE}
            case['n_fresh_dual_channel']=sum(not base['per_coin'][s]['books']['issues'] and not base['per_coin'][s]['marks']['issues'] for s in FIVE)
            if not candidates:
                case['initial']='ineligible'
                continue
            roster=candidates[0]
            case.update(initial='eligible',roster=roster)
            old={s:base['per_coin'][s]['sides'] for s in FIVE}
            case['original_caps']={s:old[s]['1']['caps'] for s in roster}
            follow={}
            for delay in (1,2,3,4):
                t=instant+delay
                phase=arm(rows,terms,t,probe,reference)
                if phase['state']!='measured' or rows[-1]['wall_ms']+phase['offset'][0]<=t*1000:
                    continue
                bounds=provider_bounds(probe,reference,t,True)
                inspect(phase,index,terms,t,bounds,counters)
                scored=public_checks(at(t,rows,FIVE,phase['offset']),terms,old)
                follow[delay]={}
                for s in roster:
                    native=phase['per_coin'][s]['sides']['1']
                    reasons=set(native['reasons'])
                    if any(Decimal(c)>Decimal(o) for c in native['caps'] for o in old[s]['1']['caps']):
                        reasons.add('would_chase_original_cap')
                    assert sorted(reasons)==scored[s]['1']['reasons'] and native['caps']==scored[s]['1']['caps']
                    follow[delay][s]={'flags':sorted(reasons),'caps':native['caps']}
            for mode,delays in MODES.items():
                legs={s:follow.get(d,{}).get(s) for s,d in zip(roster,delays)}
                status='fail' if any(v and v['flags'] for v in legs.values()) else 'unknown' if None in legs.values() else 'pass'
                if status=='pass':
                    assert verify_budget(roster,dict.fromkeys(roster,1),{s:list(map(Decimal,v['caps'])) for s,v in legs.items()},terms)
                case[mode]={'status':status,'legs':legs}
    def summarize(sub):
        pre=Counter(e['initial'] for e in sub)
        ok=[e for e in sub if e['initial']=='eligible']
        a=Counter('/'.join(r[m]['status'] for m in MODES) for r in ok)
        return dict(scheduled=len(sub),initial=dict(pre),matched=dict(a),flags={
            mode:dict(Counter(y for r in ok for i in r[mode]['legs'].values() if i for y in i['flags'])) for mode in MODES})
    return {'ALL':summarize(cases),'windows':{str(u):summarize([e for e in cases if e['original_window']==u]) for u in source['slots']},
            'cases':cases,'source':{name:sha256(b).hexdigest() for name,b in zip(FILES,blobs)},
            'registration_lf':sha256((ROOT/'indep_dispatch_protocol.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest(),
            'wire_records':len(rows),'original_verification':dict(verified),'new_quote_checks':dict(counters)}

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--publish',action='store_true')
    args=cli.parse_args()
    path=ROOT/'indep_dispatch_results.json.gz'
    result=json.loads(json.dumps(run(),sort_keys=True))
    if args.publish and not path.exists():
        with path.open('xb') as f:
            f.write(gzip.compress(json.dumps(result,sort_keys=True,separators=(',',':')).encode(),mtime=0))
    assert json.loads(gzip.decompress(path.read_bytes()))==result
    print(result['ALL'],result['windows'],result['wire_records'],result['new_quote_checks'])
