from bisect import bisect_right
from collections import Counter, defaultdict
import csv, gzip, hashlib, io, json, sys, zipfile
from datetime import datetime, timezone
from pathlib import Path

root = Path(sys.argv[1]); symbols = ('BTC-USD-260703', 'BTC-USD-260710', 'BTC-USD-260925')
start = int(datetime(2026,7,1,tzinfo=timezone.utc).timestamp()*1000)
minute, hour, step = 60000, 3600000, 3000
end = start + 24*hour
warmup = start - 51*hour
manifest = json.loads((root/'market-receipts.json').read_bytes()) | json.loads((root/'candlestick-receipts.json').read_bytes())
for filename, item in manifest.items():
    assert hashlib.sha256((root/filename).read_bytes()).hexdigest() == item['sha256']

minutes, trades = {s:{} for s in symbols}, {s:{} for s in symbols}
for p in sorted(root.glob('*.zip')):
    with zipfile.ZipFile(p) as archive, archive.open(archive.namelist()[0]) as data:
        for row in csv.DictReader(io.TextIOWrapper(data,encoding='ascii')):
            s = row['instrument_name']
            if s not in minutes: continue
            if 'candlesticks' in p.name:
                assert row['confirm']=='1'
                ts = int(row['open_time']); candle = tuple(float(row[k]) for k in ('open','high','low','close'))
                assert candle[2] <= min(candle[0],candle[-1]) <= max(candle[0],candle[-1]) <= candle[1]
                assert ts not in minutes[s] or minutes[s][ts] == candle
                minutes[s][ts] = candle
            else:
                ts,key = int(row['created_time']),int(row['trade_id'])
                assert row['source']=='0'
                item = (ts,key,float(row['price']))
                assert key not in trades[s] or trades[s][key] == item
                trades[s][key] = item

all_bars = {}; quotes = {}; rows = {}; details = {}; first = start
for s in symbols:
    buf = minutes[s]
    assert all(t in buf for t in range(warmup,end,minute)), (s,[t for t in range(warmup,end,minute) if t not in buf][:20])
    bars = []
    per_minute = defaultdict(list)
    for ts,key,price in sorted(trades[s].values()):
        if warmup <= ts < end:
            per_minute[ts//minute*minute].append((ts,key,price))
    closes_identical = 0
    mismatched_trade_close = 0
    for ts,q in per_minute.items():
        if max(q)[2] == buf[ts][-1]: closes_identical += 1
        else: mismatched_trade_close += 1
    for h in range(warmup,end,hour):
        bunch = [buf[t] for t in range(h,h+hour,minute)]
        bars.append({'Time':h,'Open':bunch[0][0],'High':max(x[1] for x in bunch),'Low':min(x[2] for x in bunch),'Close':bunch[-1][-1]})
    all_bars[s]=bars
    feed=[]; future=0; invalid=0
    with gzip.open(root/f'{s}.csv.gz','rt',encoding='ascii') as f:
        for row in csv.DictReader(f):
            assert row['exchange']=='okex-futures' and row['symbol']==s
            native,recv=int(row['timestamp']),int(row['local_timestamp'])
            if not start*1000<=recv<end*1000: continue
            if native>recv: future+=1
            if not all(row[k] for k in ('ask_price','bid_price','ask_amount','bid_amount')):
                invalid+=1; feed.append((recv,native,None,None)); continue
            ask,bid=float(row['ask_price']),float(row['bid_price'])
            if bid<=0 or ask<bid or min(float(row['ask_amount']),float(row['bid_amount']))<=0:
                invalid+=1; feed.append((recv,native,None,None)); continue
            feed.append((recv,native,bid,ask))
    assert all(a[0]<=b[0] for a,b in zip(feed,feed[1:])); assert not future, (s,future)
    quotes[s]=feed; rows[s]=[item[0] for item in feed]
    first=max(first, ((rows[s][0]+1000*step-1)//(1000*step))*step)
    details[s]={'complete_minutes_warmup_and_day':(end-warmup)//minute,'completed_hours':len(bars),'minute_closes_from_native_print':closes_identical,'minutes_with_different_last_print':mismatched_trade_close, 'quote_events':len(feed),'invalid_quotes':invalid,'quote_first_receipt_us':feed[0][0],'quote_last_receipt_us':feed[-1][0]}

result=[]; absent=0; worst=None; max_quote_age=0; hits=0; last=None
for clock in range(first,end,step):
    marks=[quotes[s][bisect_right(rows[s],clock*1000)-1] for s in symbols]
    if any(x[2] is None for x in marks): absent+=1; continue
    h=(clock-warmup)//hour; mean=[sum(r['Close'] for r in all_bars[s][h-30:h])/30 for s in symbols]
    bias=[x-mean[0] for x in mean]; bids=[x[2]-off for x,off in zip(marks,bias)]; asks=[x[3]-off for x,off in zip(marks,bias)]
    candidates=[((bids[v]-asks[u])/asks[u],u,v) for u in range(3) for v in range(3) if u != v]
    assert min(asks)>0
    hits+=sum(r>.02 for r,_,_ in candidates); best=max(candidates)
    if worst is None or best[0]>worst['gap']: worst={'gap':best[0],'clock_ms':clock,'buy':symbols[best[1]],'sell':symbols[best[2]],'quotes':marks,'hour_close_means':mean}
    max_quote_age=max(max_quote_age,max((clock*1000-x[1]) for x in marks))
    result.append([clock, [[q[2],q[3]] for q in marks],h])
    last=clock
out={'details':details,'start_ms':first,'last_ms':last,'end_exclusive_ms':end,'warmup_start_ms':warmup,'invalid_ticks':absent,'causal_ticks':len(result),'directional_checks':6*len(result),'hits':hits,'maximum':worst,'max_native_quote_age_us':max_quote_age,'symbols':symbols}
print(json.dumps(out,indent=2)); (root/'independent-gate.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf8'); (root/'historical-input.json').write_text(json.dumps({'ticks':result,'bars':[all_bars[s] for s in symbols]},separators=(',',':')),encoding='utf8')
