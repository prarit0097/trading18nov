"""Historical displayed depth remaining after bids strictly above a hypothetical stop are removed."""
import argparse
from collections import Counter
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from fractions import Fraction as Q
from hashlib import sha256
from itertools import product
import gzip
import json
from pathlib import Path

from paired_clock_checks import evidence_index, inspect, provider_bounds
from basket_replay import levels

ROOT=Path(__file__).resolve().parent
SOURCES=('dispatch_clock_results.json.gz','paired_clock_inputs.json.gz','paired_clock_results.json.gz','paired_clock_wire.jsonl.gz')
def digest(x):return sha256(x).hexdigest()
def verified_leg(bids,cap,meta):
    tick=D(meta['tick_size']);cap=D(cap);quantity=D(3)*D(meta['contract_value'])
    stop,target=levels(cap,tick,1)
    assert Q(stop)==(Q(cap)*99/100//Q(tick))*Q(tick)
    actual=[(D(p),D(n)) for p,n in bids]
    assert all(p>0 and n>0 for p,n in actual)
    assert all(l[0]>r[0] for l,r in zip(actual,actual[1:]))
    sample=[(p,n) for p,n in actual if p<=stop]
    stranded=actual[-1][0]-stop
    state='no_price_at_stop_or_below' if not sample else 'incomplete_three_contracts' if sum(n for p,n in sample)<3 else 'priced'
    out=dict(status=state,displayed_levels=len(actual),lowest_bid_minus_stop_bp=str(stranded/stop*10000))
    eligible_sizes=[Q(n) for p,n in bids if Q(p)<=Q(stop)]
    independent_state='no_price_at_stop_or_below' if not eligible_sizes else 'incomplete_three_contracts' if sum(eligible_sizes)<3 else 'priced'
    assert state==independent_state
    if state!='priced':return out
    left=D(3);notional=D(0)
    for px,n in sample:
        size=min(left,n);notional+=size*px;left-=size
        if not left:break
    assert left==0
    # Independent cumulative-quantity method represents first-three notional as a sum over clipped ranks.
    here=Q(0);independent=Q(0)
    for p,n in bids:
        if Q(p)>Q(stop):continue
        after=here+Q(n)
        independent+=Q(p)*(min(Q(3),after)-min(Q(3),here))
        here=after
    assert here>=3 and Q(notional)==independent
    avg=notional/3
    fee_rate=max(D('.001'),D(meta['taker_commission_rate'])*D('1.18')+D('.0001'))
    buffer=(cap+target)*quantity*(fee_rate+D('.0003'))+D('.50')
    nominal=(cap-stop)*quantity+buffer
    # Dollar gross and shortfall are exact even when dividing by three produces a recurring VWAP.
    slip=(D(3)*stop-notional)*D(meta['contract_value']);risk=nominal+slip
    out.update(mean_exit=str(avg),shortfall_usd=str(slip),stress_risk=str(risk),nominal_risk=str(nominal))
    return out

def run():
    raw={f:(ROOT/f).read_bytes() for f in SOURCES}
    scored,snap,base=[json.loads(gzip.decompress(raw[f])) for f in SOURCES[:3]]
    text=gzip.decompress(raw[SOURCES[-1]])
    assert sha256(text).hexdigest()==snap['original_sha256'] and base['wire_sha256']==digest(raw[SOURCES[-1]])
    rows=[json.loads(r) for r in text.splitlines()]
    assert len(rows)==snap['terminal']['records'] and list(range(len(rows)))==[r['sequence'] for r in rows]
    idx=evidence_index(rows);checks=Counter();cohorts=[]
    for e,b in zip(scored['cases'],base['cases'],strict=True):
        assert e['t']==b['t']
        if e['roster'] is None:continue
        t=e['t'];a=b['fresh'];bounds=provider_bounds(snap['probes'][str(t)],snap['source']['reference'],t,True)
        inspect(a,idx,snap['products']['products'],t,bounds,checks)
        legs={}
        for s in e['roster']:
            caps=e['original_caps'][s];info=a['per_coin'][s]
            assert caps==info['sides']['1']['caps'] and not info['sides']['1']['reasons']
            possibilities=[verified_leg(rows[n]['message']['b'],cap,snap['products']['products'][s]) for n,cap in product(info['books']['observations'],caps)]
            states={x['status'] for x in possibilities}
            eligible=states=={'priced'}
            legs[s]={'possibilities':possibilities,'state':next(iter(states)) if len(states)==1 else 'mixed',
                     'risk':str(max(D(x['stress_risk']) for x in possibilities)) if eligible else None}
        risks=[D(v['risk']) for v in legs.values() if v['risk'] is not None]
        cohorts.append({'clock':t,'legs':legs,'basket_risk':str(sum(risks)) if len(risks)==4 else None,
                        'within_limits':(max(risks)<=10 and sum(risks)<=30) if len(risks)==4 else None})
    cs={s:dict(Counter(row['legs'][s]['state'] for row in cohorts if s in row['legs'])) for s in sorted({s for c in cohorts for s in c['legs']})}
    return dict(scheduled=len(scored['cases']),registered_rosters=len(cohorts),cohorts=cohorts,per_symbol=cs,priced_baskets=sum(c['basket_risk'] is not None for c in cohorts),
                protocol_lf_sha256=digest((ROOT/'stop_ladder_protocol.md').read_bytes().replace(b'\r\n',b'\n')),
                inputs={k:digest(v) for k,v in raw.items()},checked_frames=dict(checks))

if __name__=='__main__':
    cli=argparse.ArgumentParser();cli.add_argument('--publish',action='store_true');args=cli.parse_args()
    result=run();save=ROOT/'stop_ladder_results.json.gz'
    if args.publish and not save.exists():
        with save.open('xb') as out:out.write(gzip.compress(json.dumps(result,sort_keys=True,separators=(',',':')).encode(),mtime=0))
    assert json.loads(gzip.decompress(save.read_bytes()))==result
    print(result['per_symbol'],result['priced_baskets'],result['registered_rosters'],result['checked_frames'])
