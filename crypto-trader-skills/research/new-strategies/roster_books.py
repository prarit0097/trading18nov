"""Predeclared portfolio selector and conservative native public L1 phase reconstruction."""
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from itertools import combinations, product
import gzip
import json
from pathlib import Path

from aligned_pair import calibrated
from basket_replay import CASH, DRAG, FEE, reserve

ROOT=Path(__file__).resolve().parent
SCRATCH=Path('F:/Trade-research-scratch/roster-books-dec03')
FIX=('BTCUSD','ETHUSD','SOLUSD','XRPUSD')
FIVE=sorted((*FIX,'DOGEUSD'))
OWNER='BTC ETH SOL XRP DOGE BNB TRX USDT USDC'.split()
SLOTS=[int(datetime(2026,12,3,15,m,tzinfo=timezone.utc).timestamp()) for m in (33,45)]
PROTOCOL=ROOT/'roster_books_protocol.md'

def sha(b): return sha256(b).hexdigest()
def blob(value): return json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
def read(path): return json.loads(path.read_bytes())
def save(path,value):
    tmp=path.with_suffix('.tmp');tmp.write_bytes(blob(value));tmp.replace(path)

def rows(directory):
    p,=directory.glob('run-*');out=[]
    for file in sorted([*p.glob('*.jsonl.gz'),*p.glob('*.open.jsonl')]):
        raw=gzip.decompress(file.read_bytes()) if file.suffix=='.gz' else file.read_bytes()
        if not raw.endswith(b'\n'):raw=raw.rsplit(b'\n',1)[0]
        for line in raw.splitlines():
            if b'"kind":"book"' in line or b'"kind":"control"' in line:out.append(json.loads(line))
    return out

def phase(epoch,records,offset):
    empty=lambda why:{s:dict(reasons=[why],books=[]) for s in FIVE}
    if not offset:return empty('clock_unverified')
    g=epoch*1000;lo,hi=offset
    certain=lambda r:r['received_ms']+1-g+hi<0
    prior=[r for r in records if r['received_ms']-g+lo<=0]
    certain_ack=[r for r in prior if r['kind']=='control' and r['event']=='subscribed' and certain(r) and any(c['name']=='ob_l1' and sorted(c['symbols'])==FIVE for c in r['channels'])]
    if not certain_ack:return empty('missing_subscription')
    ack=certain_ack[-1]
    latest={};base=[r for r in prior if r['observation_seq']>ack['observation_seq']]
    if any(r['kind']=='control' and r['event'] in ('connection_open','connection_end','subscription_error') for r in base):return empty('connection_interrupted')
    for s in FIVE:
        records=[r for r in base if r.get('symbol')==s or (r['kind']=='control' and r.get('symbol') is None)]
        cut=max((r['observation_seq'] for r in records if r['kind']=='control' and (r['event'] in ('book_gap','book_stale') or (r['event']=='invalid_market_message' and r.get('channel')=='ob_l1'))),default=0)
        books=[r for r in records if r['kind']=='book' and r['observation_seq']>cut]
        ix=next((i for i in range(len(books)-1,-1,-1) if certain(books[i])),None)
        cand=[] if ix is None else books[ix:];reasons=set()
        if not cand:reasons.add('no_certain_book')
        if any(a['publish_us']>b['publish_us'] or a['exchange_us']>b['exchange_us'] for a,b in zip(books,books[1:])):reasons.add('sequence_regression')
        for q in cand:
            if q['exchange_us']>q['publish_us'] or (q['received_ms']*1000-q['publish_us'])/1000+lo<0:reasons.add('chronology')
            if not 0<=epoch*10**6-q['exchange_us']<=3_000_000:reasons.add('book_age')
            if not 0<D(q['bid'])<D(q['ask']) or min(D(q[k]) for k in ('bid_contracts','ask_contracts'))<3:reasons.add('depth_or_spread')
        latest[s]=dict(reasons=sorted(reasons),books=cand)
    return latest

def fee(p):return max(FEE,D(p['taker_commission_rate'])*D('1.18'))
def terms(s,products):return D(products[s]['contract_value'])*3

def budget(roster,side,ph,products):
    if any(D(products[s]['initial_margin'])>20 or products[s]['initial_margin_scaling_factor'] not in ('0',0) for s in roster):return None
    orders=[dict(symbol=s,quantity=str(terms(s,products)),leverage=5) for s in roster]
    choices=[[D(q['ask' if side[s]>0 else 'bid']) for q in ph[s]['books']] for s in roster]
    values=[reserve(orders,dict(zip(roster,p)),side,products,CASH,D(0)) for p in product(*choices)]
    if not values or any(x is None for x in values):return None
    return {k:max(x[k] for x in values) for k in ('planned_loss','margin')}

def select(anchor,decision,products):
    metrics={}
    for s in FIVE:
        if anchor[s]['reasons'] or decision[s]['reasons']:continue
        old=anchor[s]['books'];new=decision[s]['books'];mid=lambda x:(D(x['ask'])+D(x['bid']))/2
        moves=[mid(b)-mid(a) for a,b in product(old,new)]
        side=1 if min(moves)>0 else -1 if max(moves)<0 else 0
        if not side:continue
        best=min(abs(x) for x in moves);spread=max(D(b['ask'])-D(b['bid']) for b in new)
        stresscost=spread+max(D(b['ask']) for b in new)*2*(fee(products[s])+DRAG)*D('1.5')
        metrics[s]=dict(side=side,room=str(terms(s,products)*(best-stresscost)))
    options=[]
    for roster in combinations(sorted(metrics),4):
        side={s:metrics[s]['side'] for s in roster}
        risk=budget(roster,side,decision,products)
        room=sum(D(metrics[s]['room']) for s in roster)
        options.append(dict(roster=list(roster),side=side,room=str(room),risk=risk,eligible=risk is not None and room>0))
    good=sorted([o for o in options if o['eligible']],key=lambda o:(-D(o['room']),o['roster']))
    return dict(legs=metrics,options=options,selected=next(iter(good),None),fixed=next((o for o in good if set(o['roster'])==set(FIX)),None))
