"""Adversarial selector fixtures and independent audit of recorded observations."""
from collections import Counter
from decimal import Decimal as D, ROUND_FLOOR, ROUND_CEILING
from itertools import combinations, product
from pathlib import Path
import gzip,json,sys
from roster_books import FIVE,FIX,SLOTS,SCRATCH,ROOT
from roster_books_replay import PACK,RESULT,restore
from roster_books_funding import establishes

def floors(n,t):return (n/t).to_integral_value(rounding=ROUND_FLOOR)*t
def ceils(n,t):return (n/t).to_integral_value(rounding=ROUND_CEILING)*t
def fixture(p):
    from roster_books import select,phase
    from roster_books_ioc import score
    mids=dict(BTCUSD=62000,ETHUSD=1500,SOLUSD=65,DOGEUSD=.065,XRPUSD=1)
    a={};b={};m={}
    for s in FIVE:
        mid=D(str(mids[s]));tick=D(p[s]['tick_size']);old=floors(mid*D('.97'),tick)
        raw=lambda price,spread:dict(bid=str(price),ask=str(price+spread))
        a[s]={'reasons':[],'books':[raw(old,tick)]}; m[s]=[dict(price=str(mid))]
        width=tick if s!='BTCUSD' else ceils(mid*D('.005'),tick)
        b[s]={'reasons':[],'books':[raw(mid,width)]}
    baseline=select(a,b,p);assert baseline['fixed'] and baseline['selected']
    adv=score(baseline,b,m,p)
    assert adv['selected'] and 'BTCUSD' not in adv['selected']['roster'] and not adv['fixed']
    assert adv['omit_btc']==adv['selected']
    for s in FIVE:
        m[s]=[dict(price='99999999')]
    fail=score(baseline,b,m,p)
    assert not fail['selected'] and all('mark_outside_bracket' in fail['diag'][s]['1']['reasons'] for s in FIVE)
    flat=select(b,b,p);assert not flat['options']
    invalid=phase(0,[],None);assert all(x['reasons']==['clock_unverified'] for x in invalid.values())
    assert not select(invalid,b,p)['selected']
    return 'wide BTC substituted, outside bracket rejected, absent/flat inputs abstained'

def verify_budget(ss,sd,books,p):
    qty={s:D(p[s]['contract_value'])*3 for s in ss}
    if any(D(p[s]['initial_margin'])>20 or D(p[s]['initial_margin_scaling_factor'])!=0 for s in ss):return None
    totals=[]
    for prices in product(*(books[s] for s in ss)):
        m=r=D(0);ok=True
        for s,price in zip(ss,prices):
            d=sd[s];tick=D(p[s]['tick_size'])
            stop=(floors if d==1 else ceils)(price*(1-d*D('.01')),tick)
            target=(ceils if d==1 else floors)(price*(1+d*D('.02')),tick)
            turnover=(price+max(stop,target))*qty[s]
            fee=turnover*max(D('.001'),D(p[s]['taker_commission_rate'])*D('1.18')+D('.0001'))
            loss=abs(stop-price)*qty[s]+fee+turnover*D('.00030')+D('.50')
            ok &= loss<=10
            m+=price*qty[s]/5+fee;r+=loss
        if not ok or m>D('109.44') or r>30:return None
        totals.append((m,r))
    return dict(margin=float(max(x[0] for x in totals)),planned_loss=float(max(x[1] for x in totals)))

def inspect_options(sel,phase,meta,adv=None):
    metrics=sel['legs'];allowed=[]
    for opt in (adv['options'] if adv else sel['options']):
        ss=opt['roster'];d=opt['side'];assert len(set(ss))==4
        assert {s:metrics[s]['side'] for s in ss}==d
        assert D(opt['room'])==sum(D(metrics[s]['room']) for s in ss)
        if adv:
            fails={s:adv['diag'][s][str(d[s])]['reasons'] for s in ss if adv['diag'][s][str(d[s])]['reasons']};assert fails==opt['reasons']
            vals={s:list(map(D,adv['diag'][s][str(d[s])]['caps'])) for s in ss}
            risk=None if fails else verify_budget(ss,d,vals,meta)
            assert risk==opt['cap_budget']
        else:
            vals={s:[D(q['ask' if d[s]>0 else 'bid']) for q in phase[s]] for s in ss}
            risk=verify_budget(ss,d,vals,meta);assert risk==opt['risk']
        if opt['eligible']:
            assert risk and D(opt['room'])>0;allowed.append(opt)
    tagged=adv or sel;ordered=sorted(allowed,key=lambda q:(-D(q['room']),q['roster']))
    assert tagged['selected']==next(iter(ordered),None)
    assert tagged['fixed']==next((q for q in ordered if set(q['roster'])==set(FIX)),None)
    if adv:assert tagged['omit_btc']==next((q for q in ordered if 'BTCUSD' not in q['roster']),None)

def run():
    import hashlib
    from aligned_pair_checks import provider_bounds, options, violations
    data=json.loads(gzip.decompress(PACK.read_bytes()));report=json.loads(RESULT.read_bytes());p=data['meta']['products'];rows=list(map(restore,data['records']));by={q['observation_seq']:q for q in rows}
    assert len(rows)==len(by) and list(by)==sorted(by)
    assert report['source_sha256']==hashlib.sha256(PACK.read_bytes()).hexdigest()
    assert data['source']['symbols']==list((*FIX,'DOGEUSD'))
    assert data['meta']['finish'][0]/1e9<SLOTS[0]-120 and len(data['meta']['inventory'])==17 and sorted(p)==FIVE
    if '--raw' in sys.argv:
        raw=(SCRATCH/'products.raw').read_bytes()
        assert hashlib.sha256(raw).hexdigest()==data['meta']['sha256']
        listed=json.loads(raw)
        assert listed['meta']['after'] is None and listed['meta']['total_count']==17 and sorted(x['symbol'] for x in listed['result'])==sorted(data['meta']['inventory'])
        qualifying={}
        owner=set('BTC ETH SOL XRP DOGE BNB TRX USDT USDC'.split())
        for x in listed['result']:
            underlying=x['underlying_asset']['symbol']
            if underlying in owner and x['contract_type']=='perpetual_futures' and x['symbol']==underlying+'USD' and x['notional_type']=='vanilla' and x['settling_asset']['symbol']==x['quoting_asset']['symbol']=='USD' and x['state']=='live' and x['trading_status']=='operational':qualifying[x['symbol']]=x
        assert set(qualifying)==set(FIVE)
        for s in FIVE:
            assert all(v==qualifying[s][k] for k,v in p[s].items())
            raw=(SCRATCH/f'funding-{s}.json').read_bytes()
            assert hashlib.sha256(raw).hexdigest()==data['funding'][s]['sha256']
            assert sorted([int(q['time']),str(q['close'])] for q in json.loads(raw)['result'])==data['funding'][s]['points']
        local,=SCRATCH.glob('run-*');src=[]
        for c in data['source']['chunks']:
            raw=(local/c['file']).read_bytes();assert hashlib.sha256(raw).hexdigest()==c['sha256']
            unz=gzip.decompress(raw);assert hashlib.sha256(unz).hexdigest()==c['uncompressed_sha256']
            for line in unz.splitlines():
                q=json.loads(line)
                if q['kind'] in ('book','mark','control'):src.append(q)
        assert src==rows
    for t in SLOTS:
        outcome=report['windows'][str(t)]
        books={k:{s:[by[i] for i in q['book_sequences']] for s,q in sym.items()} for k,sym in outcome['phases'].items()}
        for phase_name,at in [('anchor',t-120),('decision',t-10),('entry',t),('exit',t+600)]:
            probe=data['clock'][str(at)]
            if not all('reply' in s for s in probe['samples']):
                assert all('clock_unverified' in x['reasons'] for x in outcome['phases'][phase_name].values());continue
            from fractions import Fraction
            bound=provider_bounds(probe,data['worker']['reference'],at,True)
            before=[q for q in rows if q['received_ms']+bound[0]<=at*1000]
            acked=[q for q in before if q['kind']=='control' and q['event']=='subscribed' and q['received_ms']+1+bound[1]<at*1000]
            assert acked
            active=[q for q in before if q['observation_seq']>acked[-1]['observation_seq']]
            assert not any(q['kind']=='control' and q['event'] in ('connection_end','subscription_error','connection_open') for q in active)
            for s in FIVE:
                interrupt=[q['observation_seq'] for q in active if q['kind']=='control' and q.get('symbol') in (None,s) and (q['event'] in ('book_gap','book_stale') or (q['event']=='invalid_market_message' and q.get('channel')=='ob_l1'))]
                src=[q for q in active if q['kind']=='book' and q['symbol']==s and q['observation_seq']>max(interrupt,default=0)]
                picks=options(src,at,*bound)
                actual=outcome['phases'][phase_name][s]
                assert [q['observation_seq'] for q in picks]==actual['book_sequences']
                names={'no_certain_prior_book':'no_certain_book','publication_after_earliest_receipt':'chronology','exchange_update_after_publication':'chronology','exchange_age_outside_0_to_3s':'book_age','depth_or_spread':'depth_or_spread'}
                problems={names[q] for q in violations(picks,at,bound)}
                if any(a['exchange_us']>b['exchange_us'] or a['publish_us']>b['publish_us'] for a,b in zip(src,src[1:])):problems.add('sequence_regression')
                assert set(actual['reasons'])==problems
        ss=outcome['selection'];legs={}
        for s in FIVE:
            if outcome['phases']['anchor'][s]['reasons'] or outcome['phases']['decision'][s]['reasons']:continue
            aa,dd=books['anchor'][s],books['decision'][s]
            mids=lambda rows:[(D(r['bid'])+D(r['ask']))/2 for r in rows]
            minchange=min(mids(dd))-max(mids(aa));maxchange=max(mids(dd))-min(mids(aa))
            direction=1 if minchange>0 else -1 if maxchange<0 else 0
            if not direction:continue
            gain=minchange if direction==1 else -maxchange
            spread=max(D(q['ask'])-D(q['bid']) for q in dd)
            cost=max(D(q['ask']) for q in dd)*3*(D('.0003')+max(D('.00059'),D(p[s]['taker_commission_rate'])*D('1.18')))
            room=(gain-spread-cost)*D(p[s]['contract_value'])*3
            legs[s]=direction,room
        assert legs=={s:(v['side'],D(v['room'])) for s,v in ss['legs'].items()}
        assert [tuple(q['roster']) for q in ss['options']]==list(combinations(sorted(legs),4))
        inspect_options(ss,books['decision'],p);inspect_options(ss,books['decision'],p,outcome['ioc'])
        for part,at,refdiag in [('ioc',t-10,None),('ioc_entry',t,outcome['ioc']['diag'])]:
            rr=outcome[part]['diag'];rawmark=[r for r in rows if r['kind']=='mark']
            testprobe=data['clock'][str(at)]
            if not all('reply' in packet for packet in testprobe['samples']):continue
            bound=provider_bounds(testprobe,data['worker']['reference'],at,True)
            before=[r for r in rows if r['received_ms']+bound[0]<=at*1000]
            latest_ack=max(r['observation_seq'] for r in before if r['kind']=='control' and r['event']=='subscribed' and r['received_ms']+1+bound[1]<at*1000)
            for s in FIVE:
                resets=[r['observation_seq'] for r in before if r['kind']=='control' and r['event']=='invalid_market_message' and r.get('channel')=='mark_price' and r.get('symbol') in (None,s,'MARK:'+s)]
                marks=options([r for r in rawmark if r['symbol']==s and r['observation_seq']>max([latest_ack,*resets])],at,*bound)
                if any(q['publish_us']!=q['exchange_us'] or q['publish_us']/1000>q['received_ms']+bound[0] or not 0<=at*10**6-q['exchange_us']<=3_000_000 for q in marks):marks=[]
                assert len(marks)==outcome['phases']['decision' if part=='ioc' else 'entry'][s]['mark_count']
                tick=D(p[s]['tick_size'])
                for d in (-1,1):
                    flags=set(outcome['phases']['decision' if part=='ioc' else 'entry'][s]['reasons']);caps=set()
                    if not marks:flags.add('mark_unverified')
                    for q in books['decision' if part=='ioc' else 'entry'][s]:
                        b,a=map(D,(q['bid'],q['ask']))
                        if a/b-D(1)>D('.003'):flags.add('spread_above_30bp')
                        if (b%tick) or (a%tick):flags.add('price_off_tick');continue
                        limit=floors(a*D('1.0003'),tick) if d>0 else ceils(b*D('.9997'),tick)
                        caps.add(limit);stop=(floors if d>0 else ceils)(limit*(1-d*D('.01')),tick)
                        target=(ceils if d>0 else floors)(limit*(1+d*D('.02')),tick)
                        if any(not min(stop,target)<D(m['price'])<max(stop,target) for m in marks):flags.add('mark_outside_bracket')
                        if refdiag and any((limit-D(old))*d>0 for old in refdiag[s][str(d)]['caps']):flags.add('would_chase_original_cap')
                    assert flags==set(rr[s][str(d)]['reasons']) and caps==set(map(D,rr[s][str(d)]['caps']))
        for name,diagnostic in outcome['endpoint_diagnostics'].items():
            assert diagnostic['counted_in_wins'] is False
            perf=diagnostic['hypothetical_quote_markout']
            if perf is None:continue
            assert diagnostic['entry_risk'] and diagnostic['both_endpoint_books']
            for k in ('gross','fee','drag','net','stress'):
                per_leg=[]
                for s in diagnostic['roster']:
                    d=diagnostic['side'][s];qty=3*D(p[s]['contract_value']);outs=[]
                    for q in books['entry'][s]:
                        for e in books['exit'][s]:
                            px=D(q['ask' if d>0 else 'bid']);ex=D(e['bid' if d>0 else 'ask'])
                            gross=d*(ex-px)*qty;turn=qty*(px+ex);fee=turn*max(D('.00059'),D(p[s]['taker_commission_rate'])*D('1.18'));slip=D('.00030')*turn
                            outs.append({'gross':gross,'fee':fee,'drag':slip,'net':gross-fee-slip,'stress':gross-D('1.5')*(fee+slip)}[k])
                    pair=min(outs),max(outs)
                    assert pair==tuple(map(D,perf['legs'][s][k]));per_leg.append(pair)
                assert [sum(a[i] for a in per_leg) for i in (0,1)]==list(map(D,perf['portfolio'][k]))
        for key,path in outcome['paths'].items():
            if not path['decision']:assert path['status']=='no_eligible_witness' and path['public_markout'] is None
            if path['public_markout']:
                rr=path['decision']['roster'];direction=path['decision']['side'];extrema=[]
                for s in rr:
                    d=direction[s];en=books['entry'][s];ex=books['exit'][s];vals=[]
                    for a,b in product(en,ex):
                        open_=D(a['ask'] if d>0 else a['bid']);close=D(b['bid'] if d>0 else b['ask'])
                        vals.append(3*D(p[s]['contract_value'])*(d*(close-open_)-(open_+close)*(D('.00030')+max(D('.00059'),D(p[s]['taker_commission_rate'])*D('1.18')))))
                    extrema.append([min(vals),max(vals)])
                    assert list(map(D,path['public_markout']['legs'][s]['net']))==extrema[-1]
                assert list(map(D,path['public_markout']['portfolio']['net']))==[sum(q[i] for q in extrema) for i in (0,1)]
    return fixture(p)
if __name__=='__main__':
    if '--fixture' in sys.argv:
        print(fixture(json.loads((SCRATCH/'products.json').read_bytes())['products']))
    else:print(run())



