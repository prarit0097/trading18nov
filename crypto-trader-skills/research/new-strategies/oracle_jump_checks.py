"""Independent arithmetic/census replay and optional original public receipt verification."""
from collections import defaultdict,Counter
from fractions import Fraction as F
from bisect import bisect_right
from pathlib import Path
import json,sys
from oracle_jump import DOC,QUOTE,OUT,P,CACHE,LO,HI,PROXIES,TOPIC,read,sha
from collateral_resale import canonical
def raw(r):
    p=CACHE/(sha(canonical([r['url'],r.get('request')]))+'.raw')
    b=p.read_bytes();assert sha(b)==r['sha256'];return json.loads(b)
def audit(checkraw):
    a,h,o=map(read,(DOC,QUOTE,OUT));assert a['registration']==sha(P.read_bytes()) and h['source']==sha(DOC.read_bytes()) and o['admission_source']==sha(QUOTE.read_bytes())
    coords={}
    for s,addr in PROXIES.items():
        m=a['meta'][s];assert m['proxy']==addr and m['decimals']==8
        for sources in m['terms'].values():
            if checkraw:
                for q in sources.values():assert raw(q['source'])['result']==q['value']
            assert int(sources['phase']['value'],16)==m['phase'] and int(sources['agg']['value'],16)==int(m['aggregator'],16)
        data=[]
        for src in ('node','index'):
            rr=sorted([v for v in a['pages'] if v['provider']==src and v['symbol']==s],key=lambda z:z['start'])
            assert rr[0]['start']==a['bounds'][0]['at']['n'] and rr[-1]['end']==a['bounds'][-1]['before']['n'] and all(p['end']+1==n['start'] for p,n in zip(rr,rr[1:]))
            vv=[]
            for v in rr:
                if checkraw:
                    logs=raw(v['source'])['result'];assert all(z['address'].lower()==m['aggregator'] and z['topics'][0]==TOPIC for z in logs)
                    oo=sorted([int(z['blockNumber'],16),int(z['logIndex'],16),z['transactionHash'],z['blockHash'],z['topics'],z['data']] for z in logs);assert vv is not None and oo==v['logs']
                vv.extend(v['logs'])
            data.append(vv)
        assert data[0]==data[1]
        pos={}
        for n,i,tx,bh,topics,val in data[0]:
            block=a['headers'][str(n)];late=a['headers'][str(n+12)]
            if checkraw:
                for q in (block,late):
                    rd=raw(q['source'])['result'];assert q['hash']==rd['hash'] and q['ts']==int(rd['timestamp'],16)
            assert block['hash']==bh and block['ts']<late['ts'];pos[(n,i)]=dict(r=int(topics[2],16),val=int(topics[1],16),confirmed=late['ts'],origin=block['ts'])
        coords[s]=[pos[k] for k in sorted(pos)]
    clocks=sorted({r['confirmed'] for v in coords.values() for r in v if LO<=r['origin']<HI})
    candidates=defaultdict(list)
    for u in clocks:
        slopes=[];last={}
        for s in coords:
            rows=[v for v in coords[s] if v['confirmed']<=u]
            if len(rows)<2:continue
            p,q=rows[-2:];last[s]=q
            if u-q['confirmed']<=300 and q['r']-p['r']==1:slopes.append(F(q['val'],p['val'])-1)
        if len(slopes)!=2:continue
        sign=int(min(slopes)>F(267,100000))-int(max(slopes)<-F(267,100000))
        if not sign:continue
        t=u-u%300+360
        if t%28800!=0 and t//28800==(t+600)//28800:candidates[t].append((u,sign,last))
    x0=[(t,v[-1]) for t,v in sorted(candidates.items()) if len({a[1] for a in v})==1];assert len(x0)==len(h['proposals'])
    lastt=None;off=[]
    for (t,(u,d,latest)),q in zip(x0,h['proposals']):
        assert t==q['signal']['t'] and d==q['signal']['side'] and u==q['signal']['ts']
        ss=[]
        for s,z in q['features'].items():
            if checkraw:assert [r for r in raw(z) if r[0]==t-120]==z['rows']
            if z['ok']:
                assert len(z['rows'])==1 and z['rows'][0][0]==t-120 and z['rows'][0][5]>0
                px=F(latest[s]['val'],10**8);assert px==F(q['signal']['prices'][s])
                ss.append(d*(px/F(str(z['rows'][0][4]))-1))
        st='missing_feature' if len(ss)<2 else 'gap_absent' if min(ss)<=F(267,100000) else 'cooldown' if lastt is not None and t<lastt+600 else 'admit'
        assert st==q['status']
        if st=='admit':lastt=t;off.append(t)
    assert off==[q['t'] for q in o['outcomes']]
    for q in o['outcomes']:
        if q['state']!='measured':continue
        r=[F(str(z['rows'][-1][3]))/F(str(z['rows'][0][3]))-1 for z in q['ex'].values()];ret=sum(r)/2;cost=F(1335,1000000)*(2+ret)
        assert abs(float(q['stress'])-float(ret*q['side']-cost))<1e-14
    n=sum(q['state']=='measured' for q in o['outcomes']);assert o['qualifies']==(n==len(off) and n>=5 and len({v//86400 for v in off})>=2 and sum(F(q['stress']) for q in o['outcomes'])>0)
    print('verified rounds', {s:len(v) for s,v in coords.items()},'origin confirmations',len(clocks),'signed clocks',len(x0),'after independent spot-gap',len(off),'eligible for followup',o['qualifies'])
if __name__=='__main__':audit('--raw' in sys.argv)
