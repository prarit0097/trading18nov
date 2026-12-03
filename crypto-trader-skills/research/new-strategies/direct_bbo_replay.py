"""Reconstruct direct BBO callback-time possibilities at each frozen clock."""
from bisect import bisect_left
from datetime import datetime
from decimal import Decimal as D
from collections import Counter,defaultdict
from itertools import product
import gzip,json,sys
from direct_bbo_capture import F,ROOT,B,START,END,PIN,blob,sha
from aligned_pair_checks import provider_bounds
from claims_move_sources import freeze,read
PACK=ROOT/'direct_bbo_inputs.json.gz';OUT=ROOT/'direct_bbo_results.json.gz'
KEYS=[e+'_'+c for e in ('coinbase','kraken') for c in ('BTC','ETH')]
def micros(s):
    if not s:return None
    try:return round(datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()*1e6)
    except (ValueError,TypeError):return None
def process(rr):
    events={k:[] for k in KEYS};controls=[];acks=defaultdict(list);bad=defaultdict(list);counts=Counter()
    for r in rr:
        e,k,m=r['e'],r['kind'],r['msg'];counts[e+'_'+k]+=1;ms=r['ms'];seq=r['seq']
        if k!='message':controls.append([ms,seq,e,k,m])
        if k=='message' and (m.get('type') in ('subscriptions','error') or m.get('method')=='subscribe'):
            controls.append([ms,seq,e,'subscription',m])
        if k in ('error','close','parse_error') or k=='message' and (m.get('type')=='error' or m.get('success')==False):bad[e].append([ms,seq])
        if k!='message':continue
        if e=='coinbase' and m.get('type')=='subscriptions':
            for c in m['channels']:
                if c['name']=='ticker':
                    for sym in c.get('product_ids',[]):
                        if sym in ('BTC-USD','ETH-USD'):acks[e+'_'+sym[:3]].append([ms,seq])
        if e=='kraken' and m.get('method')=='subscribe' and m.get('success') and m.get('result',{}).get('channel')=='ticker':
            p=m['result'];symbol=p.get('symbol');symbols=symbol if isinstance(symbol,list) else [symbol]
            for s in symbols:
                if s in ('BTC/USD','ETH/USD') and p.get('event_trigger','bbo')=='bbo':acks[e+'_'+s[:3]].append([ms,seq])
        def add(symbol,row,cols,ts):
            if symbol not in ('BTC-USD','ETH-USD','BTC/USD','ETH/USD'):return
            vals=[str(row[q]) if q in row else None for q in cols];events[e+'_'+symbol[:3]].append([ms,seq,*vals,micros(ts)])
        if e=='coinbase' and m.get('type')=='ticker':add(m.get('product_id'),m,('best_bid','best_ask','best_bid_size','best_ask_size'),m.get('time'))
        if e=='kraken' and m.get('channel')=='ticker':
            for z in m.get('data',[]):add(z.get('symbol'),z,('bid','ask','bid_qty','ask_qty'),z.get('timestamp',m.get('timestamp')))
    return dict(events=events,acks=dict(acks),stops=dict(bad),counts=counts,controls=controls)
def capture():
    raw=(F/'wire.jsonl').read_bytes();term=json.loads((F/'socket-end.json').read_bytes());reg=json.loads((F/'registration.json').read_bytes());rows=[json.loads(v) for v in raw.splitlines()]
    assert term['bytes']==len(raw) and term['records']==len(rows) and rows[-1]['msg']['reason']==term['reason'] and reg['protocol']==PIN and sha((F/'socket.mjs').read_bytes())==reg['script']
    assert all(i==r['seq'] for i,r in enumerate(rows)) and all(a['mono_us']<=b['mono_us'] and a['ms']<=b['ms'] for a,b in zip(rows,rows[1:]))
    probes={str(u):json.loads(p.read_bytes()) for u in range(B,B+300,60) if (p:=F/f'probe-{u}.json').exists()}
    assert START*1000-2200<=rows[0]['ms']<=START*1000 and rows[0]['kind']=='start' and rows[0]['msg']['begin']==START*1000 and rows[0]['msg']['end']==END*1000
    pack=dict(registration=reg,terminal=term,wire_sha256=sha(raw),first_ms=rows[0]['ms'],last_ms=rows[-1]['ms'],probes=probes,source=process(rows))
    # Keep every possibly-selected row and the nearest excluded neighbors for each cut.
    # The exact callback log and a per-stream digest retain linkage to the full recording.
    src=pack['source'];src['origin']={}
    cuts=range(B-11,B+299)
    slots=[(cut,offset(cut,pack)) for cut in cuts]
    for key, quotes in src['events'].items():
        retain=set()
        for cut,bounds in slots:
            if bounds is None:continue
            lower,upper=bounds
            a=bisect_left(quotes,[cut*1000-1-upper])
            b=bisect_left(quotes,[cut*1000-lower])
            retain.update(range(max(0,a-2),min(len(quotes),b+1)))
        ix=sorted(retain)
        src['origin'][key]=dict(rows=len(quotes),sha256=sha(blob(quotes)),retained_indices=ix)
        src['events'][key]=[quotes[i] for i in ix]
    src['wire_end_ms']=pack['last_ms']
    return pack
def offset(cut,pack):
    for u,q in sorted(pack['probes'].items(),reverse=True):
        if int(u)-8>=cut or not q.get('begin') or not int(u)-8.01<=q['begin'][0]/1e9<=int(u)-7:continue
        try:return list(map(float,provider_bounds(q,pack['registration']['reference'],cut,True)))
        except (AssertionError,TypeError,ValueError,KeyError,ZeroDivisionError):continue
    return None
def latest(k,cut,bounds,src):
    if bounds is None:return None,'uncalibrated'
    lo,hi=bounds;g=cut*1000
    if src['wire_end_ms']+lo<=g:return None,'after_recording'
    e=k.split('_')[0];ax=[(ms,i) for ms,i in src['acks'].get(k,[]) if ms+1+hi<g]
    if not ax:return None,'no_confirmed_ack'
    if any(ms+lo<=g for ms,i in src['stops'].get(e,[])):return None,'feed_interrupted'
    z=src['events'][k];low=bisect_left(z,[g-1-hi]);j=low-1
    if j<0 or z[j][1]<=ax[-1][1]:return None,'no_prior_quote'
    high=bisect_left(z,[g-lo]);qs=z[j:high];assert qs
    for m in qs:
        ms,_,bid,ask,nb,na,event_us=m
        if g-(ms+lo)>3000:return None,'stale_callback'
        if None in (bid,ask,nb,na):return None,'incomplete_quote'
        if not 0<D(bid)<D(ask) or min(D(nb),D(na))<=0:return None,'invalid_quote'
    return qs,None
def summary(pack):
    src=pack['source'];out=[];diag={k:Counter() for k in KEYS};source_proofs=Counter();ready=innovation=offers=0
    for t in range(B,B+300):
        cuts=(t-1,t-11);bounds=[offset(x,pack) for x in cuts];v={};past={};reasons={}
        for k in KEYS:
            quotes,why=latest(k,cuts[0],bounds[0],src);v[k]=quotes;diag[k][why or 'ready']+=1;reasons[k]=why
            if quotes:
                times=[r[-1] for r in quotes]
                if all(ts is not None for ts in times):
                    diag[k]['exchange_event_timestamp_present']+=1
                    if all(0<=cuts[0]*1e6-r[-1]<=3e6 and (r[0]+bounds[0][0])*1000>=r[-1] for r in quotes):diag[k]['exchange_event_chronology']+=1
            if k.startswith('coinbase'):past[k]=latest(k,cuts[1],bounds[1],src)[0]
        full=all(v.values());ready+=full;direction=0;passed=False;minroom=None
        if full and all(past.values()):
            anchor=[];gaps={}
            for c in ('BTC','ETH'):
                k='coinbase_'+c;kr='kraken_'+c
                moves=[(D(n[2])+D(n[3]))/(D(p[2])+D(p[3]))-1 for n,p in product(v[k],past[k])]
                anchor.append(1 if min(moves)>D('.00267') else -1 if max(moves)<-D('.00267') else 0)
                need={'BTC':D('.003'),'ETH':D('.03')}[c]
                gaps[c]={1:min((D(n[2])/D(p[3])-1 if min(D(p[5]),D(n[4]))>=need else D('-1')) for n,p in product(v[k],v[kr])),
                        -1:min((D(p[2])/D(n[3])-1 if min(D(p[4]),D(n[5]))>=need else D('-1')) for n,p in product(v[k],v[kr]))}
            direction=anchor[0] if anchor[0]==anchor[1] else 0;innovation+=bool(direction)
            if direction:minroom=min(g[direction] for g in gaps.values());passed=minroom>D('.00267');offers+=passed
        out.append(dict(t=t,ready=bool(full),tested=bool(full and all(past.values())),innovation=direction,opportunity=passed,minimum_room=str(minroom) if minroom is not None else None,reasons=reasons))
    return dict(source_sha256=sha(PACK.read_bytes()),scheduled=len(out),ready=ready,tested=sum(r['tested'] for r in out),innovations=innovation,opportunities=offers,diagnostics=diag,clocks=out,orders=0,account_pnl=None)
if __name__=='__main__':
    if '--seal' in sys.argv:freeze(PACK,capture())
    data=read(PACK);o=summary(data);freeze(OUT,o)
    print('timestamps',data['first_ms'],data['last_ms'],'frames',data['terminal']['records'],'acks',data['source']['acks'].keys(),{k:o[k] for k in ('scheduled','ready','tested','innovations','opportunities')},o['diagnostics'])
