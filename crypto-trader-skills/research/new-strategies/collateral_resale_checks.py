"""Rebuild the complete two-source census, the original receipt and development gates."""
from collections import Counter
from datetime import datetime,timezone
from fractions import Fraction as F
from collateral_resale import CACHE,PROTO,DOC,OUT,BOUNDS,USDC,WETH,COMET,POOL,SWAP,BUY,PAD,canonical,sha,read
import json,sys
def payload(receipt):
    raw=(CACHE/(sha(canonical([receipt['url'],receipt.get('request')]))+'.raw')).read_bytes()
    assert sha(raw)==receipt['sha256'];return json.loads(raw)['result']
def verify(withraw):
    d,o=read(DOC),read(OUT);assert d['registration']==sha(PROTO.read_bytes()) and o['chain']==sha(DOC.read_bytes()) and d['bound_source']==sha(BOUNDS.read_bytes())
    assert [int(d['terms'][k]['value'],16) for k in ('base','token0','token1','fee')]==[int(USDC,16),int(USDC,16),int(WETH,16),500]
    if withraw:
        for v in d['terms'].values():assert payload(v['source'])==v['value']
        for v in d['headers']:
            h=payload(v['source']);assert h['hash']==v['h'] and int(h['timestamp'],16)==v['ts']
    timelines={}
    for api in ('node','index'):
        rr=sorted((q for q in d['pages'] if q['provider']==api),key=lambda v:v['start']);assert rr[0]['start']==d['range_start'] and rr[-1]['end']==d['range_end'];seen=set()
        for i,r in enumerate(rr):
            if i:assert rr[i-1]['end']+1==r['start']
            if withraw:
                z=payload(r['source']);expected=sorted([int(v['blockNumber'],16),int(v['logIndex'],16),v['transactionHash'],v['blockHash'],v['topics'],v['data']] for v in z)
                assert expected==r['logs'] and all(v['address'].lower()==COMET for v in z)
            for a in r['logs']:
                assert r['start']<=a[0]<=r['end'] and a[4][0]==BUY and a[4][2]==PAD
                ident=(a[0],a[1],a[2],a[3],tuple(a[4]),a[5]);assert ident not in seen;seen.add(ident)
        timelines[api]=seen
    assert timelines['node']==timelines['index']
    rows=d['purchases'];assert len({x[2] for x in timelines['node']})==len(rows)+d['prefix_count'];counts=Counter();calls=set()
    for q in rows:
        assert d['period_start']<=q['origin']['ts']<d['period_end'] and q['confirmation']['n']==q['origin']['n']+12
        assert 60<q['t']-q['confirmation']['ts']<=360 and q['t']%300==60
        if withraw:
            orig=payload(q['receipt']);assert orig['status']=='0x1' and orig['blockHash']==q['origin']['h']
            swaps=[v for v in orig['logs'] if v['address'].lower()==POOL and v['topics'][0]==SWAP]
            assert [(int(z['logIndex'],16),z['data']) for z in swaps]==[(z[1],z[5]) for z in q['swaps']]
            for tag in ('origin','confirmation'):
                h=payload(q[tag]['source']);assert int(h['number'],16)==q[tag]['n'] and h['hash']==q[tag]['h'] and int(h['timestamp'],16)==q[tag]['ts']
        paid=sum(int(s[5][2:66],16) for s in q['buys']);bought=sum(int(s[5][66:130],16) for s in q['buys'])
        assert paid==q['usdc_paid'] and bought==q['weth_bought']
        swapdata=[bytes.fromhex(z[5][2:]) for z in q['swaps']]
        a0=sum(int.from_bytes(z[:32],'big',signed=True) for z in swapdata);a1=sum(int.from_bytes(z[32:64],'big',signed=True) for z in swapdata)
        rejects=set()
        if not a0<0<a1:rejects.add('no_signed_sale')
        if abs(F(a1,bought)-1)>F(1,100):rejects.add('weth_amount_mismatch')
        if paid<10**11:rejects.add('below_USDC_100k')
        if a1<=0 or F(-a0*bought,a1*paid)<=F(100267,100000):rejects.add('no_26_7bp_resale_premium')
        assert q['t']//28800==(q['t']+600)//28800 and q['t']%28800!=0
        assert datetime.fromtimestamp(q['t'],timezone.utc).date().isoformat()!='2026-09-25'
        assert set(q['veto'])==rejects;counts.update(rejects)
        if not rejects:calls.add(q['t'])
    r=o['development'];assert not calls and r['calls']==[] and r['market']==[] and not r['admit'] and dict(counts)==r['veto_counts']
    print('two complete sources,',len(d['pages']),'ranges,',len(rows),'purchases, 0 qualifying clocks; no market or October outcomes requested')
if __name__=='__main__':verify('--raw' in sys.argv)
