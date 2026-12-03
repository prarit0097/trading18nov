"""Signed reference forecast and protected native roster comparisons on fixed release cohorts."""
import sys
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from claims_move_sources import *
import jump_roster_capture as cap
from jump_roster import series
from fomc_post_delta import stored,replay,TERMS
MKT=ROOT/'claims_move_delta.json.gz';OUT=ROOT/'claims_move_results.json.gz'
def capture(signal):
    cap.CACHE=CACHE/'delta';cap.CACHE.mkdir(exist_ok=True)
    offered=[q for q in signal['events'] if q['day'][:4] in ('2025','2026') and q['side'] and (q['above_stress'] or q['monthly_first'])]
    minutes=defaultdict(set)
    for t in {q['t'] for q in offered}:
        for s in cap.SYMS:
            for k,coin,ts in stored(t,s):
                for m in ts:minutes[k,coin,m//86400].add(m)
    jobs=[(venue,coin,k,v) for venue in cap.j.VENDORS for (k,coin,_),v in sorted(minutes.items())]
    with ThreadPoolExecutor(8) as ex:docs=[dict(receipt=r,rows=p) for r,p in ex.map(cap.job,jobs)]
    freeze(MKT,dict(signals=sha(SIGNALS.read_bytes()),meta=sha(TERMS.read_bytes()),pages=docs))
def refsum(r):
    known=[q for q in r if q['y'] is not None and q['side']];moves=[D(q['y'])*q['side'] for q in known]
    # Two-sided reference cost fraction applied on entry and on the actual index-return leg at exit.
    costs=[(1+(1+D(q['y'])))*D('.00089') for q in known]
    net=[v-c for v,c in zip(moves,costs)];stress=[v-c*D('1.5') for v,c in zip(moves,costs)]
    mean=lambda seq:str(sum(seq)/len(seq)) if seq else None
    return dict(scheduled=len(r),known=len(known),gross_positive=sum(v>0 for v in moves),net_positive=sum(v>0 for v in net),stress_positive=sum(v>0 for v in stress),
                naive_long_gross_positive=sum(D(q['y'])>0 for q in known),reversed_net_positive=sum(-v>c for v,c in zip(moves,costs)),mean_signed_fraction=mean(moves),mean_net_fraction=mean(net),mean_stress_fraction=mean(stress),actual_absolute_over_stress=sum(abs(D(q['y']))>c*D('1.5') for q,c in zip(known,costs)))
def run():
    m=read(SIGNALS)
    if '--capture' in sys.argv and not MKT.exists():capture(m)
    market=read(MKT);docs=read(TERMS)['products'];assert market['signals']==sha(SIGNALS.read_bytes()) and market['meta']==sha(TERMS.read_bytes())
    out=dict(training=m['trained'],beta=m['beta'],signals_sha256=sha(SIGNALS.read_bytes()),market_sha256=sha(MKT.read_bytes()),years={},orders=0)
    for y in ('2025','2026'):
        events=[q for q in m['events'] if q['day'][:4]==y]
        offers={'cost_gate':[q for q in events if q['above_stress']],'first_month':[q for q in events if q['monthly_first']]}
        year=dict(reference_all=refsum(events),explicit_sources=sum(q['document_state']=='verified' for q in events),forecasts=sum(q['side'] is not None for q in events),groups={});out['years'][y]=year
        for name,schedule in offers.items():
            chosen=[dict(event=q['day'],t=q['t'],side=q['side']) for q in schedule if q['side']]
            group=dict(events_in_panel=len(schedule),nonzero_offers=len(chosen),reference=refsum(schedule),venues={});year['groups'][name]=group
            for venue,terms in docs.items():
                meta={s:{**p,**{k:dict(symbol=p[k]) for k in ('underlying_asset','quoting_asset','settling_asset')}} for s,p in terms.items()}
                raw={k:defaultdict(list) for k in ('5m','1m')}
                for page in market['pages']:
                    v=page['receipt']
                    if v['venue']==venue:raw[v['resolution']][v['symbol']].extend(page['rows'])
                for s in cap.SYMS:
                    raw['5m'].setdefault(s,[]);raw['1m'].setdefault(s,[]);raw['1m'].setdefault('MARK:'+s,[])
                tape={k:series(syms) for k,syms in raw.items()}
                group['venues'][venue]=replay(chosen,tape,meta)
    freeze(OUT,out);return out
if __name__=='__main__':
    result=run()
    for year,v in result['years'].items():
        print(year,v['reference_all'])
        for group,info in v['groups'].items():print(group,[(v,q['standalone']['five_candidate']['n'],q['standalone']['five_candidate']['wins'],q['standalone']['five_candidate']['net']) for v,q in info['venues'].items()])

