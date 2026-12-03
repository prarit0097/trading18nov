"""Independent UTC-bound, order-book, bracket and signed-budget verification."""
from bisect import bisect_left,bisect_right
from collections import Counter
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from fractions import Fraction as Q
from itertools import combinations,product
from aligned_pair_checks import provider_bounds
from roster_books_checks import verify_budget
from paired_clock import F,T,BASE,FIVE,FIX,ROOT,WIRE,INPUT,OUT,sha
import gzip,json

def readz(path):return json.loads(gzip.decompress(path.read_bytes()))
def evidence_index(rr):
    series={}
    for s in FIVE:
        for name,channel,sy in [('books','ob_l2',s),('marks','mark_price','MARK:'+s)]:
            eligible=[r for r in rr if r['message'].get('type')==channel and r['message'].get('sy')==sy]
            series[s,name]=([r['wall_ms'] for r in eligible],eligible)
    return series

def inspect(e,idx,meta,t,offs,counts):
    if e['state']!='measured':return
    low,high=offs;ms=t*1000
    latest=ms-low;earliest=ms-high
    acceptable={};caps={}
    for s,info in e['per_coin'].items():
        picks={};flags={}
        for field in ('books','marks'):
            times,data=idx[s,field]
            # A complete local millisecond must end strictly before the earliest UTC cut.
            i=bisect_left(times,earliest-1)-1;j=bisect_right(times,latest)
            ts=data[i:j] if i>=0 else [];picks[field]=ts
            part=info[field];assert [r['sequence'] for r in ts]==part['observations']
            upd=lambda m:m.get('lts',m['ts'])
            oldest=any(t*10**6-upd(q['message'])>3_000_000 for q in ts)
            futur=any(t*10**6<upd(q['message']) for q in ts)
            unproven=any(Q(q['message']['ts'],1000)>q['wall_ms']+low for q in ts)
            invalid=any(upd(q['message'])>q['message']['ts'] for q in ts)
            assert (oldest,futur,unproven,invalid)==tuple(part[k] for k in ('older_than_3s','future_update','unproven_publication','bad_native_order'))
            prior=data[:j]
            regressed=any(a['message']['ts']>b['message']['ts'] or upd(a['message'])>upd(b['message']) for a,b in zip(prior,prior[1:]))
            good=bool(ts) and not (oldest or futur or unproven or invalid or regressed)
            flags[field]=good
            # Wire sequence order is separately asserted. Negative/crossed/unsorted levels
            # would be reported in the source's own reasons below.
            if field=='books':
                for q in ts:
                    b,a=q['message']['b'],q['message']['a']
                    assert b and a and D(b[0][0])<D(a[0][0])
                    assert all(D(p)>0 and D(n)>0 for p,n in b+a)
                    assert all(D(x[0])>D(y[0]) for x,y in zip(b,b[1:])) and all(D(x[0])<D(y[0]) for x,y in zip(a,a[1:]))
            assert good==(not part['issues'])
            counts['checked_coin_channel_arm']+=1
        sides=[];tick=D(meta[s]['tick_size'])
        for sd in (-1,1):
            values=set();pass_=flags['books'] and flags['marks']
            for q in picks['books']:
                b,bs=q['message']['b'][0];a,aas=q['message']['a'][0];a,b,bs,aas=map(D,(a,b,bs,aas))
                if min(bs,aas)<3 or a-b>b*D('.003') or a%tick or b%tick:pass_=False
                cap=(((a*D('1.0003') if sd==1 else b*D('.9997'))/tick).to_integral_value(rounding=ROUND_FLOOR if sd==1 else ROUND_CEILING))*tick
                values.add(cap)
                lower=cap*(1-D('.01')*sd);upper=cap*(1+D('.02')*sd)
                sl=(lower/tick).to_integral_value(rounding=ROUND_FLOOR if sd==1 else ROUND_CEILING)*tick
                tg=(upper/tick).to_integral_value(rounding=ROUND_CEILING if sd==1 else ROUND_FLOOR)*tick
                if any(not min(sl,tg)<D(r['message']['p'])<max(sl,tg) for r in picks['marks']):pass_=False
            assert pass_==(not info['sides'][str(sd)]['reasons']);assert values==set(map(D,info['sides'][str(sd)]['caps']))
            caps[s,sd]=values
            if pass_:sides.append(sd)
        if sides:acceptable[s]=sides
    feasible={}
    for roster in combinations(sorted(acceptable),4):
        for sides in product(*(acceptable[s] for s in roster)):
            sd=dict(zip(roster,sides));r=verify_budget(roster,sd,{s:list(caps[s,sd[s]]) for s in roster},meta)
            if r:feasible[tuple(zip(roster,sides))]=r
    actual={tuple(sorted(row['sides'].items())):row['risk'] for row in e['options']}
    assert feasible==actual and bool(feasible)==e['flexible'] and any(set(k for k,_ in combo)==set(FIX) for combo in feasible)==e['fixed']

def run():
    z=readz(INPUT);res=readz(OUT);r=z['source'];tt=[T[0]+21*k for k in range(30)]
    assert T==tt and r['clocks']==T and r['common']==BASE and r['registered'][0]/1e9<BASE
    assert res['inputs_sha256']==sha(INPUT.read_bytes()) and res['wire_sha256']==z['wire_sha256']==sha(WIRE.read_bytes())
    raw=gzip.decompress(WIRE.read_bytes());assert sha(raw)==z['original_sha256']
    rr=[json.loads(s) for s in raw.splitlines()];assert len(rr)==z['terminal']['records']
    assert list(range(len(rr)))==[j['sequence'] for j in rr]
    assert all(a['wall_ms']<=b['wall_ms'] and a['mono_us']<=b['mono_us'] for a,b in zip(rr,rr[1:]))
    acked=[a for a in rr if a['message']['type']=='subscriptions'];assert acked and acked[0]['wall_ms']<T[0]*1000
    assert not any(a['message']['type'] in ('error','stop') for a in rr[:-1])
    idx=evidence_index(rr);counts=Counter();fresh=Counter();paired=Counter()
    for i,evt in enumerate(res['cases']):
        t=tt[i];assert evt['t']==t
        group='phase34' if t%5 in (3,4) else 'phase012';block=i//10+1
        for mode,inst in [('fresh',t),('aging',BASE)]:
            state=evt[mode];probe=z['probes'][str(inst)]
            if state['state']=='measured':
                bounds=provider_bounds(probe,r['reference'],t,True)
                assert max(abs(float(x)-y) for x,y in zip(bounds,state['offset']))<.001
                assert probe['begin'][0]/1e9>= (t-8 if mode=='fresh' else BASE)-.01
                inspect(state,idx,z['products']['products'],t,bounds,counts)
                if mode=='fresh':
                    fresh[block,group,'n']+=1;fresh[block,group,'pass']+=int(state['flexible'])
            else:
                if probe is not None:
                    bad=not all('reply' in q for q in probe['samples'])
                    if not bad:
                        try:provider_bounds(probe,r['reference'],t,True)
                        except (AssertionError,KeyError,ValueError):bad=True
                    assert bad
        key='unavailable' if any(evt[k]['state']!='measured' for k in ('fresh','aging')) else ('both_pass' if evt['fresh']['flexible'] and evt['aging']['flexible'] else 'fresh_only' if evt['fresh']['flexible'] else 'aging_only' if evt['aging']['flexible'] else 'both_fail')
        paired[block,group,key]+=1
    for block in (1,2,3):
        for group in ('phase34','phase012'):
            reported=res['summary'][str(block)][group]['counts']
            assert reported['scheduled']==(4 if group=='phase34' else 6)
            for k in ('both_pass','fresh_only','aging_only','both_fail','unavailable'):assert reported.get(k,0)==paired[block,group,k]
    n=lambda g,k:sum(fresh[b,g,k] for b in (1,2,3))
    assert res['within_session_benchmark']==(all(fresh[b,'phase34','pass']>0 for b in (1,2,3)) and n('phase34','pass')*n('phase012','n')>n('phase012','pass')*n('phase34','n'))
    return dict(counts)
if __name__=='__main__':print(run())

