"""Compare fresh ETH hedge receipts with top-five depth on both original dated venues."""
import csv,gzip,hashlib,json
from bisect import bisect_left,bisect_right
from decimal import Decimal as D
from pathlib import Path
from datetime import datetime,timezone
p=Path(__file__).parent
d=p/'2021-07-01'
data=json.load(gzip.open(p/'replay-July-fresh.json.gz','rt'))
r=next(r for r in data['results'] if r['delay']==225)
assert r['metrics']['trades']==1
def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def stamp(row): return max(int(row['timestamp']),int(row['local_timestamp']))
def clock(ms): return datetime.fromtimestamp(ms/1000,tz=timezone.utc).isoformat()
out=[]
for sym in ('ETH-USDT-SWAP','ETH-USDT-210924'):
    files={k:d/f'{sym}-{k}.csv.gz' for k in ('book_snapshot_5','trades')}
    quote_rows={}
    fills=[x for x in r['fills'] if x['instId']==sym]
    expected=iter(fills); f=next(expected,None)
    prior=None
    with gzip.open(files['book_snapshot_5'],'rt',newline='') as src:
        for row in csv.DictReader(src):
            assert row['symbol']==sym
            t=stamp(row)
            while f is not None and t>f['at_ms']*1000:
                assert prior is not None
                tprior=stamp(prior)
                side='asks' if f['side']=='buy' else 'bids'
                px=prior[f'{side}[0].price']; cap=prior[f'{side}[0].amount']
                assert D(px)==D(str(f['price'])) and D(cap)==D(str(f['cap'])),(sym,f,prior)
                assert D(cap)>=1 and 0<=f['at_ms']*1000-tprior<=250000
                quote_rows[f['at_ms']]={
                    'inferred_fill_utc':clock(f['at_ms']),'instrument':sym,
                    'action':f['side'],'used_price':px,'displayed_contracts':cap,'modeled_contracts':1,
                    'book_depth_5_visible_us':tprior,'matched_quote_age_us':f['at_ms']*1000-f['quote_us'],
                    'matched_depth_5_age_us':f['at_ms']*1000-tprior,'was_opening':f['opening']}
                f=next(expected,None)
            if f is None: break
            prior=row
    assert len(quote_rows)==len(fills)
    trade_clock=[]
    begin=min(quote_rows)*1000-10000000
    end=max(quote_rows)*1000+10000000
    with gzip.open(files['trades'],'rt',newline='') as source:
        for row in csv.DictReader(source):
            assert row['symbol']==sym
            t=stamp(row)
            if t<begin: continue
            if t>end: break
            trade_clock.append(t)
    for t,v in quote_rows.items():
        ix=bisect_left(trade_clock,t*1000)
        if ix: v['last_public_print_before_fill_us']=trade_clock[ix-1]
        if ix<len(trade_clock): v['next_public_print_after_fill_us']=trade_clock[ix]
        v['prints_within_one_second_either_side']=bisect_right(trade_clock,t*1000+1000000)-bisect_left(trade_clock,t*1000-1000000)
        v['prints_within_ten_seconds_either_side']=bisect_right(trade_clock,t*1000+10000000)-bisect_left(trade_clock,t*1000-10000000)
        assert v['prints_within_ten_seconds_either_side']>0,(sym,v)
        if not v['was_opening']: assert v['prints_within_one_second_either_side']>0,(sym,v)
    venues='okex-swap' if sym.endswith('-SWAP') else 'okex-futures'
    out.append({'symbol':sym,'checks':list(quote_rows.values()),
        'archives':{k:{'sha256':digest(source),'url':f'https://datasets.tardis.dev/v1/{venues}/{k}/2021/07/01/{sym}.csv.gz'}
        for k,source in files.items()}})
    print(sym,[row['prints_within_one_second_either_side'] for row in quote_rows.values()],flush=True)
(p/'execution-depth3818.json').write_text(json.dumps(out,indent=2)+'\n',encoding="utf8",newline="\n")
