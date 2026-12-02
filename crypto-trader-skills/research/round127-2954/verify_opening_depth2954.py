from decimal import Decimal as D
from hashlib import sha256
import gzip,json,sys
from pathlib import Path

root=Path(sys.argv[1])
baseline=json.loads((root/'opening-gap-causal-books.json').read_bytes())
receipts=json.loads((root/'opening-depth-receipts.json').read_bytes())
def pair(c):
    return c.get('E',0),c.get('T',0)

def audit(receipt):
    day=receipt['day']
    item=next(x for x in baseline['observations'] if x['entry']['day']==day)
    leg=item['entry']
    l1=leg['quote']
    minimum=D(item['size_btc'])
    cut=leg['cutoff_ms']
    raw=(root/receipt['file']).read_bytes()
    assert sha256(raw).hexdigest()==receipt['sha256']
    decoded=gzip.decompress(raw)
    assert sha256(decoded).hexdigest()==receipt['decoded_sha256']
    snapshot=None
    native_touch=None
    before,after=[],[]
    for row in decoded.splitlines():
        if not row:
            raise ValueError('Collector disconnect inside opening-minute archive')
        local,packet=row.split(b' ',1)
        event=json.loads(packet)
        name,body=event['stream'],event['data']
        if name.endswith('Snapshot'):
            assert snapshot is None
            snapshot=(local.decode(),body)
        elif body.get('e')=='bookTicker' and body['u']==l1['update_id']:
            assert native_touch is None
            native_touch={'u':body['u'],'E':body['E'],'T':body['T'],'receipt':local.decode(),
                          'b':body['b'],'B':body['B'],'a':body['a'],'A':body['A']}
        elif body.get('e')=='depthUpdate':
            (before if max(pair(body))<=cut else after).append((local.decode(),body))
    assert snapshot and native_touch and before and after
    recv,base=snapshot
    assert max(pair(base))<=cut
    assert native_touch['T']==l1['transaction_ms']
    assert max(native_touch['E'],native_touch['T'])<=cut
    assert all(D(native_touch[k])==D(l1[v]) for k,v in zip(
        ['b','B','a','A'],['bid','bid_qty','ask','ask_qty'],strict=True))
    book={k:{D(p):D(q) for p,q in base[key]} for k,key in [('b','bids'),('a','asks')]}
    anchor=base['lastUpdateId']
    u=anchor
    started=False
    messages=0
    last=None
    for local,depth in before:
        if not started:
            if depth['u']<anchor:
                continue
            assert depth['U']<=anchor<=depth['u'],(day,anchor,depth['U'],depth['u'])
            started=True
        elif depth['pu']!=u:
            raise ValueError(('untied native depth',day,u,depth['pu']))
        u=depth['u']
        for side,prices in book.items():
            for price,qty in depth[side]:
                p,q=D(price),D(qty)
                if q:prices[p]=q
                else:prices.pop(p,None)
        assert max(book['b'])<min(book['a'])
        last={'u':u,'E':depth['E'],'T':depth['T'],'receipt':local}
        messages+=1
    assert messages and last
    call_clock,following=after[0]
    cross_link=following['pu']==u
    levels=sorted(book['a'].items())[:6]
    match=min(book['a'])==D(l1['ask']) and book['a'][min(book['a'])]==D(l1['ask_qty'])
    extra_qualified=bool(u>=l1['update_id'] and match and cross_link and
        leg['signed_aggressors']==0 and sum((q for _,q in levels),D(0))>=minimum)
    report={'day':day,'cutoff_ms':cut,'snapshot_id':anchor,'snapshot_exchange_clocks':list(pair(base)),
            'snapshot_receipt':recv,'linked_messages':messages,'last_causal_depth':last,
            'first_following_depth':{k:following[k] for k in ('U','u','pu','E','T')}|{'receipt':call_clock},
            'following_update_native_link':cross_link,'touch_matched_to_full_archive':native_touch,
            'top_asks_from_latest_depth':[[str(p),str(q)] for p,q in levels],
            'l2_reaches_latest_touch_update_id':bool(u>=l1['update_id']),
            'l2_same_best_ask_and_quantity':match,'signed_aggressors_after_touch':leg['signed_aggressors'],
            'requested_btc':str(minimum),'scored_depth_extension':extra_qualified}
    print({k:report[k] for k in ['day','linked_messages','last_causal_depth','first_following_depth',
          'top_asks_from_latest_depth','l2_reaches_latest_touch_update_id','l2_same_best_ask_and_quantity',
          'scored_depth_extension']},flush=True)
    return report
result=list(map(audit,receipts))
(root/'opening-depth-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
