from datetime import UTC,datetime
from decimal import Decimal as D
from hashlib import sha256
import json,sys
from pathlib import Path
from zipfile import ZipFile

folder=Path(sys.argv[1])
source=folder/(sys.argv[2] if len(sys.argv)>2 else 'round130-4426-stateful-diagnostic.json')
packed=json.loads(source.read_bytes())
fills=packed['modeled_replay']['fills']
manifest=json.loads((folder/'official-print-receipts.json').read_bytes())
epoch=datetime(1970,1,1,tzinfo=UTC)
def micros(t):
    delta=datetime.fromisoformat(t)-epoch
    return delta.days*86400000000+delta.seconds*1000000+delta.microseconds

def audit(r):
    path=folder/r['file']
    assert sha256(path.read_bytes()).hexdigest()==r['sha256'] and path.stat().st_size==r['bytes']
    cases=[]
    for o in fills:
        if o['symbol']!=r['asset']:
            continue
        entry=micros(o['exchange_utc'])
        end=micros(o['arrival_utc'])
        assert entry<=end and end-entry<=500000
        cases.append({'order':o['order'],'from':entry,'to':end,'side':o['side'],
            'book_px':D(o['book_price']),'displayed':D(o['book_capacity']),
            'qty':D(o['quantity']),'at_touch':D(0),'through':0,'witnesses':[]})
    cases.sort(key=lambda c:c['from'])
    active=[]
    cursor=0
    previous=(-1,-1)
    with ZipFile(path) as z,z.open(z.namelist()[0]) as f:
        for row in f:
            v=row.strip().split(b',')
            if not v[0].isdigit():
                assert v[0]==b'agg_trade_id'
                continue
            assert len(v)==7
            t,ident=int(v[5])*1000,int(v[0])
            assert (t,ident)>previous
            previous=t,ident
            active=[c for c in active if c['to']>=t]
            while cursor<len(cases) and cases[cursor]['from']<=t:
                c=cases[cursor]
                if c['to']>=t:
                    active.append(c)
                cursor+=1
            if not active:
                if cursor==len(cases):
                    break
                continue
            p,q=D(v[1].decode()),D(v[2].decode())
            maker=v[6].lower()==b'true'
            for c in active:
                if maker!=(c['side']=='sell'):continue
                through=p>c['book_px'] if not maker else p<c['book_px']
                if p==c['book_px']:
                    c['at_touch']+=q
                if through:
                    c['through']+=1
                if (through or p==c['book_px']) and len(c['witnesses'])<3:
                    c['witnesses'].append({'time_us':t,'aggregate_id':ident,'price':str(p),'qty':str(q),'through':through})
    assert cursor==len(cases) or not cases
    for c in cases:
        residual=D(0) if c['through'] else max(D(0),c['displayed']-c['at_touch'])
        c['remaining_level_qty']=residual
        c['full_size_consistent']=residual>=c['qty']
    good=sum(c['full_size_consistent'] for c in cases)
    return {'asset':r['asset'],'trade_archive':r,'modeled_fills':len(cases),'full_size_consistent':good,
            'inconsistent':len(cases)-good,'checked_legs':cases}

details=list(map(audit,manifest))
assert sum(r['modeled_fills'] for r in details)==len(fills)
out={'id':4426,'diagnostic_sha256':sha256(source.read_bytes()).hexdigest(),'market_data_crosscheck':details,
     'scope':'Subtract signed same-price consumption and reject trade-through from the last quoted exchange time through modeled arrival. This does not prove order placement, queue position or actual fills.'}
name='round130-4426-final-tape-check.json' if len(sys.argv)>2 else 'round130-4426-signed-depletion.json'
(folder/name).write_text(json.dumps(out,default=str,indent=2)+'\n',encoding='utf-8')
for r in details:
    print(r['asset'],r['modeled_fills'],r['full_size_consistent'],r['inconsistent'],flush=True)

