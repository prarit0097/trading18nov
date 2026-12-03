"""Independent ladder integrals, support bounds, chronology and public endpoint audit."""
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from fractions import Fraction as Q
from itertools import product,combinations
from collections import Counter
from aligned_pair_checks import provider_bounds
from roster_books_checks import verify_budget
from sweep_depletion_replay import *
def independent_projection(old,new,p):
    L=lambda book,k:{D(str(px)):D(str(q)) for px,q in book[k]}
    sums=[]
    for k in ('a','b'):
        a,b=L(old,k),L(new,k);bound=min(max(a),max(b)) if k=='a' else max(min(a),min(b))
        points=set(a)|set(b);use=[px for px in points if (px<=bound if k=='a' else px>=bound)]
        sums.append(max(D(0),sum((a.get(px,0)-b.get(px,0) for px in use),D(0))))
    delta=sums[0]-sums[1];d=(delta>0)-(delta<0);A,B=L(new,'a'),L(new,'b');ask,bid=min(A),max(B)
    if not d:return 0,None
    book=A if d>0 else B;start=abs(delta);stop=start+3
    prev=amount=filled=D(0)
    for px,q in sorted(book.items(),reverse=d<0):
        right=prev+q;overlap=max(D(0),min(right,stop)-max(prev,start))
        amount+=overlap*px;filled+=overlap;prev=right
    if filled!=3:return d,None
    estimate=amount/3-d*(ask-bid)
    if estimate<=0:return d,None
    tick=D(p['tick_size']);entry=ask*D('1.0003') if d>0 else bid*D('.9997')
    cap=(entry/tick).to_integral_value(rounding=ROUND_FLOOR if d>0 else ROUND_CEILING)*tick
    c=max(D('.00059'),D(p['taker_commission_rate'])*D('1.18'))+D('.0003')
    return d,3*D(p['contract_value'])*(d*(estimate-cap)-D('1.5')*(estimate+cap)*c)

def fixtures():
    p=dict(taker_commission_rate='0.0005',tick_size='0.01',contract_value='1')
    old={'a':[[101,25],[102,3],[106,3],[110,5]],'b':[[100,5],[99,10]]}
    new={'a':[[101,3],[102,3],[106,20],[110,3]],'b':[[100,5],[99,10]]}
    def check(a,b):
        dd,x=independent_projection(a,b,p);out=project(a,b,p)
        assert dd==out['side'] and x==(D(out['stressed_room']) if out.get('stressed_room') else None)
        return dd,x
    assert check(old,new)[1]>0 and check(new,new)==(0,None)
    assert check({**old,'a':[[101,5000],[102,3],[106,3],[110,5]]},new)==(1,None)
    mirror=lambda x:{'a':[[201-p,q] for p,q in x['b']],'b':[[201-p,q] for p,q in x['a']]}
    assert check(mirror(old),mirror(new))[0]==-1
    # A previously deeper visible tail must not masquerade as vanished interest.
    assert check({**new,'a':new['a']+[[125,999999]]},new)==(0,None)
    return True

def latest_native(rr,coin,channel,epoch,offset):
    lo,hi=offset;g=epoch*1000
    src=[r for r in rr if r['message'].get('type')==channel and r['message'].get('sy')==(coin if channel=='ob_l2' else 'MARK:'+coin)]
    first=[r for r in src if r['wall_ms']+1<g-hi]
    if not first:return []
    n=first[-1]['sequence'];return [r for r in src if r['sequence']>=n and r['wall_ms']<=g-lo]

def check_model(t,source,ph,r,cal,rr,counts):
    p=source;dec=r['decision']
    for u,snapshot in ph.items():
        if rr is None or cal[u] is None:continue
        for sym,v in snapshot.items():
            for channel,field in [('ob_l2','books'),('mark_price','marks')]:
                assert latest_native(rr,sym,channel,u,cal[u])==v[field]
    for sym,leg in dec['legs'].items():
        a,b=ph[t-70][sym],ph[t-10][sym]
        proj=[] if a['books_errors'] or b['books_errors'] or any(x['message']['lts']>=y['message']['lts'] for x,y in product(a['books'],b['books'])) else [independent_projection(x['message'],y['message'],p[sym]) for x,y in product(a['books'],b['books'])]
        signset=set(x[0] for x in proj);d=next(iter(signset)) if len(signset)==1 and 0 not in signset else None
        room=min((x[1] for x in proj),default=None) if all(x[1] is not None for x in proj) else None
        assert leg['side']==d and (D(leg['room']) if leg['room'] is not None else None)==room
        possible=[(x['side'],D(x['stressed_room']) if 'stressed_room' in x else None) for x in leg['possibilities']];assert possible==proj
        counts['leg_offers']+=1
        stat=r['diagnostic'][sym];en,ex=ph[t][sym],ph[t+600][sym]
        if d and room is not None and not stat['entry_issues'] and not stat['exit_issues']:
            vals=[];qty=D(p[sym]['contract_value'])*3;fee=max(D('.00059'),D(p[sym]['taker_commission_rate'])*D('1.18'))
            for first,last in product(en['books'],ex['books']):
                x=D(first['message']['a' if d>0 else 'b'][0][0]);y=D(last['message']['b' if d>0 else 'a'][0][0])
                gross=qty*d*(y-x);turn=qty*(x+y);vals.append((gross,turn*fee,turn*D('.0003'),gross-turn*(fee+D('.0003')),gross-turn*(fee+D('.0003'))*D('1.5')))
            for k,vs in zip(('gross','fee','drag','net','stress'),zip(*vals)):assert list(map(D,stat['net'][k]))==[min(vs),max(vs)]
            counts['priced_sides']+=1
        else:assert stat['net'] is None
    good=[]
    for ss in combinations(sorted(dec['legs']),4):
        if any(dec['legs'][s]['reason'] is not None for s in ss):continue
        sides={s:dec['legs'][s]['side'] for s in ss};caps={s:list(map(D,dec['ioc'][s][str(sides[s])]['caps'])) for s in ss}
        risk=verify_budget(ss,sides,caps,p)
        if risk:good.append((sum(D(dec['legs'][s]['room']) for s in ss),ss))
    good.sort(key=lambda x:(-x[0],x[1]));assert (tuple(dec['selected']['roster']) if dec['selected'] else None)==(good[0][1] if good else None)
    fixed=next((q for _,q in good if set(q)==set(FIX)),None);assert (tuple(dec['fixed']['roster']) if dec['fixed'] else None)==fixed

def verify():
    assert fixtures()
    o=read(OUT);h=json.loads(gzip.decompress(H.read_bytes()));p=json.loads(gzip.decompress(P.read_bytes()));counts=Counter()
    assert o['source_hashes']==[sha(x.read_bytes()) for x in (H,P)]
    raw='--raw' in sys.argv
    a=tape(HP) if raw else None;b=tape(F/'native.jsonl') if raw else None
    if raw:assert sha(HP.read_bytes())==h['source_sha256'] and sha((F/'native.jsonl').read_bytes())==p['source_sha256']
    for t in EARLY:
        ph={int(u):v for u,v in h['phase'][str(t)].items()}
        check_model(t,h['terms'],ph,o['early'][str(t)],{u:(0,0) for u in ph},a,counts)
    for t in T:
        w=p['windows'][str(t)];ph={int(u):v['phase'] for u,v in w['phases'].items()};bounds={}
        for s,v in w['phases'].items():
            u=int(s)
            if v['offset'] is not None:
                bounds[u]=provider_bounds(v['probe'],p['reference'],u,True)
                assert max(abs(float(x)-y) for x,y in zip(bounds[u],v['offset']))<.001
            else:bounds[u]=None
        assert sha(blob(w['witness']))==w['seal']['sha256'] and w['witness']['decision']==o['prospective'][str(t)]['decision']
        if bounds[t]:assert (w['seal']['done'][0]/1e9+float(bounds[t][1])/1000<t)==o['prospective'][str(t)]['witnessed']
        check_model(t,p['meta']['products'],ph,o['prospective'][str(t)],bounds,b,counts)
    return counts
if __name__=='__main__':print(fixtures() if '--fixtures' in sys.argv else verify())
