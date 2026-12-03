"""Protected four-name retarget replay. All source state and receipts are local to this study."""
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import sys
from retarget_move_sources import CACHE,ROOT,SIGNALS,sha,read,freeze
from claims_move_delta import refsum
from fomc_post_delta import TERMS,replay,stored,series,cap
MKT=ROOT/'retarget_move_native.json.gz';OUT=ROOT/'retarget_move_results.json.gz'
def load_native(offer,fetch):
    if not MKT.exists() and fetch:
        cap.CACHE=CACHE/'delta';cap.CACHE.mkdir(exist_ok=True)
        minutes=defaultdict(set)
        for e in offer:
            for sym in cap.SYMS:
                for k,s,ms in stored(e['t'],sym):
                    for t in ms:minutes[k,s,t//86400].add(t)
        jobs=[(v,s,k,m) for v in cap.j.VENDORS for (k,s,d),m in sorted(minutes.items())]
        with ThreadPoolExecutor(8) as ex:pages=[dict(receipt=a,rows=b) for a,b in ex.map(cap.job,jobs)]
        freeze(MKT,dict(terms=sha(TERMS.read_bytes()),signals=sha(SIGNALS.read_bytes()),pages=pages))
    d=read(MKT);assert d['signals']==sha(SIGNALS.read_bytes()) and d['terms']==sha(TERMS.read_bytes());return d
def run(fetch):
    sig=read(SIGNALS);hold=[q for q in sig['events'] if q['day']>='2025']
    market=load_native([q for q in hold if q['side'] and (q['above_stress'] or q['first_quarter'])],fetch)
    result=dict(orders=0,signals=sha(SIGNALS.read_bytes()),market=sha(MKT.read_bytes()),years={})
    for y in ('2025','2026'):
        yy=[q for q in hold if q['day'].startswith(y)];year=result['years'][y]=dict(reference=refsum(yy),groups={})
        for group,flag in [('cost_gate','above_stress'),('first_quarter','first_quarter')]:
            sched=[q for q in yy if q[flag]];events=[dict(event=q['day'],t=q['t'],side=q['side']) for q in sched if q['side']]
            g=year['groups'][group]=dict(scheduled=len(sched),n=len(events),venues={})
            for venue,info in read(TERMS)['products'].items():
                raw={k:defaultdict(list) for k in ('1m','5m')};meta={s:{**p,**{c:dict(symbol=p[c]) for c in ('underlying_asset','quoting_asset','settling_asset')}} for s,p in info.items()}
                for p in market['pages']:
                    r=p['receipt']
                    if r['venue']==venue:raw[r['resolution']][r['symbol']].extend(p['rows'])
                for s in cap.SYMS:raw['5m'].setdefault(s,[]);raw['1m'].setdefault(s,[]);raw['1m'].setdefault('MARK:'+s,[])
                g['venues'][venue]=replay(events,{f:series(v) for f,v in raw.items()},meta)
    freeze(OUT,result)
if __name__=='__main__':run('--capture' in sys.argv)
