from concurrent.futures import ThreadPoolExecutor
from datetime import UTC,datetime
from decimal import Decimal as D,ROUND_DOWN
from hashlib import file_digest,sha256
import json
from pathlib import Path
import sys
from urllib.request import Request,urlopen
from zipfile import ZipFile

root,storage,*cache = map(Path,sys.argv[1:])
raw=(root/'gap-archive-plan.json').read_bytes()
plan=json.loads(raw)
headers={
    'aggTrades':b'agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker',
    'bookTicker':b'update_id,best_bid_price,best_bid_qty,best_ask_price,best_ask_qty,transaction_time,event_time',
}
def sha(p):
    with p.open('rb') as fd:
        return file_digest(fd,'sha256').hexdigest()

def get(receipt):
    path=next((d/receipt['name'] for d in [storage,*cache]
              if (d/receipt['name']).is_file()),storage/receipt['name'])
    if not path.exists():
        tmp=path.with_suffix('.part')
        request=Request(receipt['url'],headers={'Accept-Encoding':'identity','Range':f"bytes=0-{receipt['bytes']-1}"})
        with urlopen(request,timeout=45) as remote,tmp.open('wb') as dest:
            while part:=remote.read(1048576):
                dest.write(part)
                assert dest.tell()<=receipt['bytes']
        assert tmp.stat().st_size==receipt['bytes'] and sha(tmp)==receipt['sha256']
        tmp.replace(path)
    assert path.stat().st_size==receipt['bytes'] and sha(path)==receipt['sha256']
    print('archive verified',receipt['date'],receipt['kind'],receipt['bytes'],flush=True)
    return receipt['name'],path

def rows(path,kind):
    with ZipFile(path) as archive,archive.open(archive.namelist()[0]) as source:
        assert source.readline().strip()==headers[kind]
        for line in source:
            yield line.strip().split(b',')

def utc(ms):
    return datetime.fromtimestamp(ms/1000,UTC).isoformat()

def check(candidate,which,paths):
    day=candidate[which]
    by_kind={r['kind']:r for r in candidate['files'] if r['date']==day}
    trade=paths[by_kind['aggTrades']['name']]
    quotes=paths[by_kind['bookTicker']['name']]
    first=next(rows(trade,'aggTrades'))
    cutoff=int(first[5])+40
    result={'day':day,'leg':which,'first_print':{'id':int(first[0]),'price':first[1].decode(),'qty':first[2].decode(),
                                                'utc':utc(int(first[5])),'ms':int(first[5])},
            'cutoff_ms':cutoff,'cutoff_utc':utc(cutoff),'archive_receipts':by_kind}
    if which=='entry' and D(first[1].decode())<D(candidate['entry_threshold']):
        return {**result,'error':'First native print below opening-gap threshold'}
    last=None
    following=None
    prior_event=-1
    for rec in rows(quotes,'bookTicker'):
        u,T,E=int(rec[0]),int(rec[5]),int(rec[6])
        assert E>=prior_event
        prior_event=E
        if E>cutoff:
            following=[u,T,E]
            break
        if max(T,E)<=cutoff and (last is None or int(last[0])<u):
            last=rec
    if last is None:
        return {**result,'error':'No earlier same-day book ticker before cutoff','next_quote':following}
    uid,bid,bid_size,ask,ask_size,T,E=(v.decode() for v in last)
    assert 0<D(bid)<D(ask) and max(int(T),int(E))<=cutoff
    initial_qty=D(ask_size if which=='entry' else bid_size)
    touch=D(ask if which=='entry' else bid)
    depleted=D(0)
    count,through=0,0
    tape_previous=(-1,-1)
    for rec in rows(trade,'aggTrades'):
        at,ident=int(rec[5]),int(rec[0])
        assert (at,ident)>tape_previous
        tape_previous=(at,ident)
        if at<max(int(T),int(E)):continue
        if at>cutoff:break
        if (rec[6]==b'true')!=(which=='exit'):continue
        count+=1
        px,q=D(rec[1].decode()),D(rec[2].decode())
        if px==touch:
            depleted+=q
        elif (which=='entry' and px>touch) or (which=='exit' and px<touch):
            through+=1
    capacity=max(D(0),initial_qty-depleted) if not through else D(0)
    return {**result,'touch':str(touch),'initial_qty':str(initial_qty),'eligibility_qty':str(capacity),
            'signed_aggressors':count,'through_touch_prints':through,'depletion_on_touch':str(depleted),
            'quote':{'update_id':int(uid),'bid':bid,'bid_qty':bid_size,'ask':ask,'ask_qty':ask_size,
                     'transaction_ms':int(T),'event_ms':int(E)},'next_quote':following}

with ThreadPoolExecutor(max_workers=4) as pool:
    paths=dict(pool.map(get,(f for scenario in plan['planned'] for f in scenario['files'])))
results=[]
for scenario in plan['planned']:
    entry,exit_=[check(scenario,stage,paths) for stage in ('entry','exit')]
    size=(D('50000')/D(entry['touch'])).quantize(D('.001'),rounding=ROUND_DOWN) if 'touch' in entry else D(0)
    full=size>0 and min(D(x.get('eligibility_qty','0')) for x in [entry,exit_])>=size
    results.append({'candidate':{k:v for k,v in scenario.items() if k!='files'},
                    'entry':entry,'exit':exit_,'size_btc':str(size),'full_pair':full})
    print(scenario['entry'],size,entry.get('eligibility_qty'),exit_.get('eligibility_qty'),full,flush=True)
(root/'opening-gap-causal-books.json').write_text(json.dumps(
    {'plan_sha256':sha256(raw).hexdigest(),'observations':results},indent=2)+'\n',encoding='utf-8')
