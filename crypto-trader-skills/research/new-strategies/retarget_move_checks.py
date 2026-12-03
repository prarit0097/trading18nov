"""Independent target, event-time and protected portfolio audit on the registered cohorts."""
import sys, json, gzip
from datetime import datetime,timezone
from fractions import Fraction as F
from decimal import Decimal as D
from collections import defaultdict
from hashlib import sha256
from retarget_move_sources import PROTOCOL,DOC,BARS,SIGNALS,CACHE,read,sha
from retarget_move_delta import MKT,OUT,TERMS
from fomc_post_checks import COINS,EQ,budget,summary,match
from jump_roster_checks import signed,leg
def work(bits):
    e,mantissa=divmod(bits,2**24);return mantissa*256**(e-3)
def verify_path(t,side,chosen,leverage,parts,meta,tape,cash,loss,out):
    assert chosen==out['roster'] and leverage==out['leverages'] and side==out['direction']
    for label,price in [('pre_reserve',{s:parts[s][1] for s in chosen}),('opening_reserve',{s:D(str(tape[s][t][1])) for s in chosen if t in tape[s] and tape[s][t][5]>=3})]:
        if len(price)!=4:assert out['status']=='entry_insufficient';return
        check=signed(price,leverage,side,meta,cash,loss)
        if check is None:assert out['status']==('signed_plan_veto' if label=='pre_reserve' else 'opening_reserve_veto');return
        match(check[0],out[label]['planned_loss']);match(check[1],out[label]['margin'])
    closed=[]
    for s in chosen:
        status,q=leg(tape,meta[s],s,t,side);z=out['legs'][s]
        if status=='less_than_three_exit_minute_contracts':status='less_than_three_exit_contracts'
        assert status==z['status']
        if q:
            when=q['exit_evidence_clock'];assert t<when<=t+600 and t//28800==when//28800
            assert when==z['exit_evidence_clock'] and q['reason']==z['reason']
            for k in ('entry','exit','gross','fee','drag','net'):match(q[k],z[k])
            closed.append(q)
    if len(closed)<4:assert out['status']=='unknown_exit';return
    assert out['status']=='settled'
    for k in ('gross','fee','drag','net'):match(sum(q[k] for q in closed),out[k])
    match(out['gross']-1.5*(out['fee']+out['drag']),out['stress'])
def audit(raw):
    docs,sig,prices,market,out=map(read,(DOC,SIGNALS,BARS,MKT,OUT))
    assert docs['protocol']==sha(PROTOCOL.read_bytes()) and sig['docs']==sha(DOC.read_bytes()) and sig['bars']==sha(BARS.read_bytes())
    assert market['signals']==out['signals']==sha(SIGNALS.read_bytes()) and out['market']==sha(MKT.read_bytes()) and market['terms']==sha(TERMS.read_bytes())
    if raw:
        original=(CACHE/(sha(docs['url'].encode())+'.raw')).read_bytes();assert sha(original)==docs['index_sha'];index={r[1]:r for r in json.loads(original)}
    chain={}
    for n in docs['rows']:
        h=n['height'];assert h%2016==0 and (not chain or max(chain)+2016==h);chain[h]=n
        if n.get('bits'):
            hdr=bytes.fromhex(n['raw_header']);assert len(hdr)==80 and int.from_bytes(hdr[72:76],'little')==n['bits']
            digest=sha256(sha256(hdr).digest()).digest()[::-1]
            assert digest.hex()==n['hash'] and int.from_bytes(digest,'big')<=work(n['bits'])
            if raw:
                h2=(CACHE/(sha(n['second_url'].encode())+'.raw')).read_bytes()
                assert sha(h2)==n['second_sha'] and h2.decode().strip()==n['hash']
                if n.get('node_sha'):
                    a=(CACHE/(sha(n['node_url'].encode())+'.raw')).read_bytes()
                    assert sha(a)==n['node_sha'] and json.loads(a)['height']==h
                    if n.get('received'):assert json.loads(a)['received_time']==n['received']
                else:
                    u=(CACHE/(sha(n['fallback_url'].encode())+'.raw')).read_bytes()
                    assert sha(u)==n['fallback_sha'] and u.decode().strip()==n['raw_header'] and n['state']=='unknown'
            if raw:assert index[h][0]==n['index_time'] and abs(index[h][2]/float(F(work(0x1d00ffff),work(n['bits'])))-1)<1e-8
    ys=defaultdict(dict)
    for r in prices['rows']:
        if r['state']!='verified':continue
        b=r['raw'].encode();assert sha(b)==r['sha256'];rows=json.loads(b)
        assert len(rows)==11 and all(z[0]==1000*(r['t']+i*60) and F(z[5])>0 for i,z in enumerate(rows))
        if raw:assert b==(CACHE/(r['day']+'-'+r['symbol']+'.json')).read_bytes()
        ys[r['day']][r['symbol']]=F(rows[-1][1])/F(rows[0][1])-1
    seen=set();model={}
    for e in sig['events']:
        n=chain[e['height']];quarter=(e['day'][:4],(int(e['day'][5:7])-1)//3+1);assert e['first_quarter']==(quarter not in seen);seen.add(quarter)
        if n['state']!='verified':assert not e['above_stress'] and e['side'] is None;continue
        t=n['t'];received=datetime.fromisoformat(n['received'].replace('Z','+00:00')).timestamp();assert t%300==60 and t-360<received<=t-60 and e['day']==datetime.fromtimestamp(received,timezone.utc).date().isoformat()
        assert e['funding_clear']==all(q%28800 for q in range(t,t+601,60))
        if not e['funding_clear'] or n.get('x') is None:continue
        prior=chain[n['height']-2016]
        x=F(work(prior['bits']),work(n['bits']))-1;assert abs(float(x)-float(e['x']))<1e-14
        y=sum(ys[e['day']].values())/2 if len(ys[e['day']])==2 else None
        model[e['day']]=(x,y);assert (y is None)==(e['y'] is None)
        if y is not None:assert abs(float(y)-float(e['y']))<1e-14
    training=[(x,y) for day,(x,y) in model.items() if day<'2025' and y is not None];b=sum(x*y for x,y in training)/sum(x*x for x,y in training)
    assert len(training)==sig['trained'] and abs(float(b)-float(sig['beta']))<1e-14
    for e in sig['events']:
        if e['day'] not in model:continue
        f=b*model[e['day']][0];assert (abs(f)>F(267,100000))==e['above_stress'] and (f>0)-(f<0)==e['side']
    for venue,meta in read(TERMS)['products'].items():
        tape=defaultdict(lambda:defaultdict(dict))
        for p in market['pages']:
            r=p['receipt']
            if r['venue']!=venue:continue
            vals={v[0]:v for v in p['rows']};assert len(vals)==r['returned_count']
            if raw:
                o=gzip.decompress((CACHE/'delta'/(sha(r['url'].encode())+'.gz')).read_bytes());assert sha(o)==r['sha256']
                orig={v['time']:[v[k] for k in ('time','open','high','low','close')]+[v.get('volume')] for v in json.loads(o)['result'] if v['time'] in vals};assert vals==orig
            tape[r['resolution']][r['symbol']].update(vals)
        for yr,yrout in out['years'].items():
            for group,g in yrout['groups'].items():
                v=g['venues'][venue];off=[q for q in sig['events'] if q['day'].startswith(yr) and q['side'] and q['above_stress' if group=='cost_gate' else 'first_quarter']]
                assert [(q['t'],q['side']) for q in off]==[(q['t'],q['side']) for q in v['events']]
                for arm in v['standalone']:
                    scope,policy=arm.split('_');cash=peak=EQ;dd=D(0);unknown=False;byday=defaultdict(D)
                    for event in v['events']:
                        t=event['t'];active={};di={'candidate':event['side'],'reverse':-event['side'],'long':1}[policy]
                        for s in COINS:
                            bars=[tape['5m'][s].get(t-60-i*300) for i in range(1,25)];prev=tape['1m'][s].get(t-60)
                            if all(bars) and prev and prev[5] and meta[s]['state']=='live' and meta[s]['trading_status']=='operational':
                                turn=sum(D(str(z[4]))*D(str(z[5]))*D(str(meta[s]['contract_value'])) for z in bars)
                                if turn:active[s]=(turn,D(str(prev[4])))
                        for mode,c in [('standalone',EQ),('accounts',cash)]:
                            z=event[mode][arm];loss=byday[(t+19800)//86400] if mode=='accounts' else D(0)
                            if mode=='accounts' and unknown:assert z['status']=='suspended';continue
                            ranked,rejected,chosen,lev,parts,why=budget(active,meta,c,loss,COINS if scope=='five' else COINS[:4]);assert ranked==z['ranked'] and why==z['planner'] and rejected==set(z['rejected'])
                            if chosen:verify_path(t,di,chosen,lev,parts,meta,tape['1m'],c,loss,z)
                            else:assert why==z['status']
                            if mode=='accounts' and z['status']=='unknown_exit':unknown=True
                            if mode=='accounts' and z['status']=='settled':
                                cash+=D(str(z['net']));peak=max(peak,cash);dd=max(dd,peak-cash)
                                for leg in z['legs'].values():byday[(leg['exit_evidence_clock']+19800)//86400]+=max(D(0),-D(str(leg['net'])))
                    for mode in ('standalone','accounts'):summary([e[mode][arm] for e in v['events']],v[mode][arm])
                    match(None if unknown else float(cash-EQ),v['accounts'][arm]['terminal_net']);match(None if unknown else float(dd),v['accounts'][arm]['terminal_drawdown'])
    print('verified',len(sig['events']),'retargets,',len(prices['rows']),'spot receipts,',len(market['pages']),'native pages, all arms')
if __name__=='__main__':audit('--raw' in sys.argv)
