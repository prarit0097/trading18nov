"""Independent clock, Binance, pricing, qualification, and witness audit."""
from fractions import Fraction as Q
from itertools import combinations
from decimal import Decimal as D
from collections import Counter
import gzip,json,sys
from hashlib import sha256
from aligned_pair_checks import provider_bounds,options,violations
from roster_books_replay import restore
from roster_books_checks import verify_budget,ceils,floors
from lead_roster_socket import F,T
from lead_roster import ROOT,FIVE,FIX,blob
from lead_roster_replay import PACK,RESULT

def sign(x):return (x>0)-(x<0)
def independent_feature(raw,t,bounds,ref):
    rec=raw['receipt']
    if bounds is None or 'raw' not in raw or rec[0]+Q(bounds[1])*10**6>=(t-10)*10**9 or abs((rec[0]-ref[0])-(rec[1]-ref[1]))>10_000_000:return None
    assert sha256(raw['raw'].encode()).hexdigest()==raw['sha256']
    bars=json.loads(raw['raw']);first=(t//60*60-300)*1000
    assert len(bars)==4 and all(len(r)>=11 and r[0]==first+i*60000 and r[6]==r[0]+59999 for i,r in enumerate(bars))
    assert all(0<D(v[3])<=min(D(v[1]),D(v[4]))<=max(D(v[1]),D(v[4]))<=D(v[2]) and D(v[5])>0 and D(v[7])>D(v[10])>0 for v in bars)
    tags=[]
    for i in (0,2):
        two=bars[i:i+2]
        # A majority of buy-initiated quote notional, independently of the computed imbalance ratio.
        tags+=[sign(D(two[1][4])-D(two[0][1])),sign(sum(2*D(r[10])-D(r[7]) for r in two))]
    return (tags[0] if len(set(tags))==1 else 0,D(bars[-1][4])/D(bars[0][1])-1)

def observations(raw,by_symbol,s,at,bound,kind):
    if bound is None:return [],{'clock_unverified'}
    lo,hi=bound
    latest_ms=int((at*1000-lo).__floor__())
    active=[r for r in raw if r['kind']=='control' and r['received_ms']<=latest_ms]
    channel='ob_l1' if kind=='book' else 'mark_price'
    ack=[r for r in active if r['event']=='subscribed' and r['received_ms']+1+hi<at*1000 and any(a['name']==channel and set(a['symbols'])=={x if kind=='book' else 'MARK:'+x for x in FIVE} for a in r['channels'])]
    if not ack:return [],{'missing_subscription'}
    seq=ack[-1]['observation_seq'];controls=[c for c in active if c['observation_seq']>seq]
    if any(c['event'] in ('connection_open','connection_end','subscription_error') for c in controls):return [],{'connection_interrupted'}
    resets=[c['observation_seq'] for c in controls if c.get('symbol') in (s,'MARK:'+s,None) and ((kind=='book' and c['event'] in ('book_stale','book_gap')) or (c['event']=='invalid_market_message' and c.get('channel')==channel))]
    floor=max([seq,*resets]);tape=[r for r in by_symbol if r['kind']==kind and r['observation_seq']>floor and r['received_ms']<=latest_ms]
    selected=options(tape,at,*bound)
    regress=any(a['publish_us']>b['publish_us'] or a['exchange_us']>b['exchange_us'] for a,b in zip(tape,tape[1:]))
    if kind=='mark':
        if regress or any(not 0<=at*10**6-x['publish_us']<=3_000_000 or Q(x['publish_us'],1000)>x['received_ms']+lo for x in selected):return [],{'invalid_mark'}
        return selected,set()
    rename={'no_certain_prior_book':'no_certain_book','publication_after_earliest_receipt':'chronology','exchange_update_after_publication':'chronology','exchange_age_outside_0_to_3s':'book_age','depth_or_spread':'depth_or_spread'}
    errs={rename[k] for k in violations(selected,at,bound)}
    if regress:errs.add('sequence_regression')
    return selected,errs

def independently_ioc(d,qs,marks,tick,errs,prior=()):
    flag=set(errs);vals=set()
    if not marks:flag.add('mark_unverified')
    for q in qs:
        bid,ask=D(q['bid']),D(q['ask'])
        if ask>bid*D('1.003'):flag.add('spread_above_30bp')
        if ask%tick or bid%tick:flag.add('price_off_tick');continue
        cap=floors(ask*D('1.0003'),tick) if d==1 else ceils(bid*D('.9997'),tick)
        stop=(floors if d>0 else ceils)(cap*(1-d*D('.01')),tick)
        target=(ceils if d>0 else floors)(cap*(1+d*D('.02')),tick)
        if any(not min(stop,target)<D(m['price'])<max(stop,target) for m in marks):flag.add('mark_outside_bracket')
        if any(d*(cap-x)>0 for x in prior):flag.add('would_chase_original_cap')
        vals.add(cap)
    return flag,vals

def verify(infile=PACK,outfile=RESULT,clocks=T):
    z=json.loads(gzip.decompress(infile.read_bytes()));o=json.loads(outfile.read_bytes())
    raw=list(map(restore,z['records']));by={s:[r for r in raw if r.get('symbol')==s] for s in FIVE};p=z['products']['products'];ref=z['source']['reference']
    assert z['source']['workbooks']=={'trade1.xlsx':'e929537728f08b5dfd7ada145cb994a7d42ed86cd642573d0cc6f4ac791c4bba','stratergies.xlsx':'01e035a2dcba1a23ca2d25c987faa98eb0d708b68dc3ca419d332889f0cfe8be'}
    assert o['evidence_sha256']==sha256(infile.read_bytes()).hexdigest() and list(by)==FIVE
    if '--raw' in sys.argv:
        product_blob=(F/'products.raw').read_bytes();assert sha256(product_blob).hexdigest()==z['products']['sha256']
        catalogue=json.loads(product_blob);assert len(catalogue['result'])==catalogue['meta']['total_count']==17 and catalogue['meta']['after'] is None
        for s in FIVE:
            terms=next(r for r in catalogue['result'] if r['symbol']==s);assert all(terms[k]==v for k,v in p[s].items()) and terms['notional_type']=='vanilla' and terms['contract_type']=='perpetual_futures'
        run,=F.glob('run-*');full=[]
        for ck in z['market']['chunks']:
            buf=(run/ck['file']).read_bytes();assert sha256(buf).hexdigest()==ck['sha256']
            payload=gzip.decompress(buf);assert sha256(payload).hexdigest()==ck['uncompressed_sha256'];records=[json.loads(l) for l in payload.splitlines()];assert len(records)==ck['rows'];full+=records
        assert len(full)==z['total_rows'] and [r for r in full if r['kind'] in ('mark','control','book')]==raw
        assert list(range(1,len(full)+1))==[r['observation_seq'] for r in full]
    counts=Counter()
    for t in clocks:
        w=z['windows'][str(t)];res=o['windows'][str(t)];cal={};book={};mark={};err={}
        for at in (t-10,t,t+600):
            probe=w['phases'][str(at)]['probe']
            bounds=provider_bounds(probe,ref,at,True) if probe and all('reply' in s for s in probe['samples']) else None
            cal[at]=bounds;book[at]={};mark[at]={};err[at]={}
            for s in FIVE:
                b,e=observations(raw,by[s],s,at,bounds,'book');m,_=observations(raw,by[s],s,at,bounds,'mark')
                saved=w['phases'][str(at)]['native']
                assert saved and saved['books'][s]['books']==b and saved['marks'][s]==m and set(saved['books'][s]['reasons'])==e
                book[at][s]=b;mark[at][s]=m;err[at][s]=e;counts['symbol_phases']+=1
        f=w['binance'];dec=res['decision'];signed={}
        for s in FIVE:
            from urllib.parse import urlsplit,parse_qs
            unit=t//60*60-60
            for venue,expected_path,host in [('spot','/api/v3/klines','api.binance.com'),('futures','/fapi/v1/klines','fapi.binance.com')]:
                source=f[s][venue];request=urlsplit(source['url']);assert request.scheme=='https' and request.netloc==host and request.path==expected_path
                assert parse_qs(request.query)=={'symbol':[s+'T'],'interval':['1m'],'startTime':[str((unit-240)*1000)],'endTime':[str(unit*1000-1)],'limit':['4']}
                assert source['receipt'][0]>=source['begin'][0] and source['receipt'][1]>=source['begin'][1]
                assert abs((source['receipt'][0]-source['begin'][0])-(source['receipt'][1]-source['begin'][1]))<10_000_000
                assert unit*10**9<source['begin'][0]
            inputs=[independent_feature(f[s][venue],t,cal[t-10],ref) for venue in ('spot','futures')]
            row=dec['per_coin'][s];counts['signals_checked']+=1
            for venue,source in zip(('spot','futures'),inputs):
                if source is None:assert not row['venues'][venue]['available'];continue
                assert (row['venues'][venue]['side'],D(row['venues'][venue]['return4']))==source
            if not all(inputs) or not inputs[0][0] or inputs[0][0]!=inputs[1][0]:
                assert row['side'] is None and row['room'] is None
            else:
                d=inputs[0][0];assert d==row['side']
                if not err[t-10][s]:
                    qs=book[t-10][s];delta=min(abs(q[1]) for q in inputs);mid=min((D(q['bid'])+D(q['ask']))/2 for q in qs)
                    width=max(D(q['ask'])-D(q['bid']) for q in qs);carry=max(D(q['ask']) for q in qs)*3*(D('.0003')+max(D('.00059'),D(p[s]['taker_commission_rate'])*D('1.18')))
                    room=3*D(p[s]['contract_value'])*(delta*mid-width-carry);assert room==D(row['room'])
                    if room>0:signed[s]=d,room
            for d,name in [(1,'long'),(-1,'short')]:
                pp=res['coin_endpoints'][s][name]
                if err[t][s] or err[t+600][s]:assert pp is None;continue
                vals=[];qty=D(p[s]['contract_value'])*3
                for q in book[t][s]:
                    for ex in book[t+600][s]:
                        x=D(q['ask' if d>0 else 'bid']);y=D(ex['bid' if d>0 else 'ask'])
                        gross=qty*d*(y-x);fee=qty*(x+y)*max(D('.00059'),D(p[s]['taker_commission_rate'])*D('1.18'));slip=qty*(x+y)*D('.00030')
                        vals.append((gross,fee,slip,gross-fee-slip,gross-D('1.5')*(fee+slip)))
                for (k,vs) in zip(('gross','fee','drag','net','stress'),zip(*vals)):assert list(map(D,pp[k]))==[min(vs),max(vs)]
                counts['side_endpoints']+=1
        good=[];before_caps={}
        for at,phase_name in [(t-10,'ioc'),(t,'entry_plan')]:
            diagnostic=dec[phase_name] if at==t-10 else res[phase_name]
            caps={};flags={}
            for s in FIVE:
                for d in (-1,1):
                    e,c=independently_ioc(d,book[at][s],mark[at][s],D(p[s]['tick_size']),err[at][s],before_caps.get((s,d),()) if at==t else ())
                    rr=diagnostic['diag'][s][str(d)];assert e==set(rr['reasons']) and c==set(map(D,rr['caps']));caps[s,d]=c;flags[s,d]=e
            if at==t-10:before_caps=caps
            assert {tuple(x['roster']) for x in diagnostic['options']}==set(combinations(sorted(signed),4))
            for ss in combinations(sorted(signed),4):
                sd={s:signed[s][0] for s in ss};candidate=next(x for x in diagnostic['options'] if x['roster']==list(ss))
                risk=None if any(flags[s,sd[s]] for s in ss) else verify_budget(ss,sd,{s:caps[s,sd[s]] for s in ss},p)
                assert candidate['cap_budget']==risk
                if at==t-10 and risk:good.append((sum(signed[s][1] for s in ss),ss))
        good.sort(key=lambda x:(-x[0],x[1]));assert (tuple(dec['selected']['roster']) if dec['selected'] else None)==(good[0][1] if good else None)
        fixed=next((g for _,g in good if set(g)==set(FIX)),None);assert (tuple(dec['fixed']['roster']) if dec['fixed'] else None)==fixed
        assert sha256(blob(w['witness'])).hexdigest()==w['seal']['sha256']
        assert res['witnessed']==bool(cal[t] and w['seal']['finished'][0]/10**9+float(cal[t][1])/1000<t)
        for kind in ('selected','fixed'):
            if not dec[kind]:assert res['paths'][kind]['state']=='abstained'
    return dict(counts)
def fixtures():
    from lead_roster import choose
    t=T[0];ref=[(t-120)*10**9,0];finish=[(t-40)*10**9,80*10**9]
    p=json.loads((F/'products.json').read_bytes())['products'] if (F/'products.json').exists() else json.loads(gzip.decompress(PACK.read_bytes()))['products']['products']
    starts=(t//60*60-300)*1000
    def series(signed):
        bars=[]
        for i in range(4):
            px=100+i
            bars.append([starts+i*60000,str(px),str(px+1),str(px),str(px+1),'3',starts+(i+1)*60000-1,'300',4,'2','200' if signed else '100','0'])
        raw=json.dumps(bars);return dict(raw=raw,sha256=sha256(raw.encode()).hexdigest(),receipt=finish)
    src={s:{venue:series(True) for venue in ('spot','futures')} for s in FIVE}
    quotes={};marks={}
    for s,px in dict(BTCUSD=62000,ETHUSD=1500,SOLUSD=65,DOGEUSD=.065,XRPUSD=1).items():
        tick=D(p[s]['tick_size']);bid=floors(D(str(px)),tick);ask=bid+tick
        if s=='BTCUSD':ask=ceils(bid*D('1.005'),tick)
        quotes[s]={'reasons':[],'books':[dict(bid=str(bid),ask=str(ask))]};marks[s]=[dict(price=str(bid))]
    qualified=choose(t,src,quotes,marks,p,[-1,1],ref)
    assert set(qualified['selected']['roster'])==set(FIVE)-{'BTCUSD'} and not qualified['fixed']
    src['DOGEUSD']['futures']=series(False)
    rejected=choose(t,src,quotes,marks,p,[-1,1],ref)
    assert rejected['per_coin']['DOGEUSD']['veto']=='two_venue_direction_or_aggression' and not rejected['selected']
    src['BTCUSD']['spot']=dict(src['BTCUSD']['spot'],receipt=[t*10**9,120*10**9])
    late=choose(t,src,quotes,marks,p,[-1,1],ref)
    assert late['per_coin']['BTCUSD']['veto']=='source_unavailable'
    return 'positive substitution, conflicting flow and late-receipt cases passed'

if __name__=='__main__':print(fixtures() if '--fixtures' in sys.argv else (verify(),fixtures()))




