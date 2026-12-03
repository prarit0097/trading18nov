"""Replay each registered GDP event conditional on magnitude or any nonzero forecast."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from claims_move_sources import sha,read,freeze
from claims_move_delta import refsum
from fomc_post_delta import TERMS,replay,series,stored,cap
ROOT=Path(__file__).resolve().parent
CACHE=Path('F:/Trade-research-scratch/gdp-surprise')
SIGNALS=ROOT/'gdp_surprise_signals.json.gz'
MKT=ROOT/'gdp_surprise_native.json.gz'
OUT=ROOT/'gdp_surprise_results.json.gz'
def capture(offers):
    cap.CACHE=CACHE/'delta';cap.CACHE.mkdir(exist_ok=True)
    requested=defaultdict(set)
    for q in offers:
        for symbol in cap.SYMS:
            for frame,s,minutes in stored(q['t'],symbol):
                requested[frame,s,q['t']//86400].update(minutes)
    jobs=[(venue,s,k,ts) for venue in cap.j.VENDORS for (k,s,_),ts in sorted(requested.items())]
    with ThreadPoolExecutor(8) as p:pages=[dict(receipt=r,rows=b) for r,b in p.map(cap.job,jobs)]
    freeze(MKT,dict(signals_sha256=sha(SIGNALS.read_bytes()),terms_sha256=sha(TERMS.read_bytes()),pages=pages))
def run():
    m=read(SIGNALS);events=[e for e in m['events'] if e['day'] and e['day']>='2025']
    if not MKT.exists() and '--capture' in sys.argv:capture([q for q in events if q['side']])
    market=read(MKT);assert market['signals_sha256']==sha(SIGNALS.read_bytes()) and market['terms_sha256']==sha(TERMS.read_bytes())
    groups={};out=dict(signals=market['signals_sha256'],native=sha(MKT.read_bytes()),years=groups,orders=0)
    for y in ('2025','2026'):
        offers=[q for q in events if q['day'].startswith(y)]
        groups[y]=dict(reference_all=refsum(offers),groups={})
        for name,chosen in [('cost_gate',[q for q in offers if q['above_stress']]),('direction',[q for q in offers if q['side']])]:
            g=groups[y]['groups'][name]=dict(venues={},events_in_panel=len(chosen))
            for venue,docs in read(TERMS)['products'].items():
                meta={s:{**p,**{k:dict(symbol=p[k]) for k in ('underlying_asset','quoting_asset','settling_asset')}} for s,p in docs.items()}
                data={'1m':defaultdict(list),'5m':defaultdict(list)}
                for p in market['pages']:
                    r=p['receipt']
                    if r['venue']==venue:data[r['resolution']][r['symbol']].extend(p['rows'])
                for s in cap.SYMS:
                    data['5m'].setdefault(s,[]);data['1m'].setdefault(s,[]);data['1m'].setdefault('MARK:'+s,[])
                tape={k:series(v) for k,v in data.items()}
                g['venues'][venue]=replay([dict(event=q['day'],t=q['t'],side=q['side']) for q in chosen],tape,meta)
    freeze(OUT,out)
if __name__=='__main__':run()
