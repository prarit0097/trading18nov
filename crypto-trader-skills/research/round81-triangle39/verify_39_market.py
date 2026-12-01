from datetime import datetime,timezone
from pathlib import Path
from hashlib import file_digest,sha256
import gzip,json,sys
import numpy as np

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
charts=json.loads((root/'triangle39-market-manifest.json').read_text())
plans={}
for row in charts:plans.setdefault(row['day'],[]).append(row)
B_C={'binance':('ETHUSDT','BTCUSDT'),'huobi':('ETHUSDT','BTCUSDT'),'okex':('ETH-USDT','BTC-USDT')}
A={'binance':'ETHBTC','huobi':'ETHBTC','okex':'ETH-BTC','coinbase':'ETH-BTC','bitstamp':'ETHBTC','gemini':'ETHBTC','poloniex':'BTC_ETH'}
usec=1_000_000
threshold=0.0007

def read_rows(meta):
    p=root/meta['file']
    with p.open('rb') as file: assert file_digest(file,'sha256').hexdigest()==meta['sha256']
    with gzip.open(p,'rb') as file:
        assert file.readline().strip()==b'exchange,symbol,timestamp,local_timestamp,ask_amount,ask_price,bid_price,bid_amount'
        venue,symbol=meta['venue'].encode(),meta['symbol'].encode()
        def rows():
            for line in file:
                fields=line.rstrip().split(b',')
                if len(fields)==1 and not fields[0]:continue
                assert len(fields)==8 and fields[0]==venue and fields[1]==symbol,(venue,symbol,fields[:2])
                yield (int(fields[3]),int(fields[2]),*(float(b) if b else float('nan') for b in fields[4:]))
        dtype=[('recv','i8'),('exch','i8'),('ask_size','f8'),('ask','f8'),('bid','f8'),('bid_size','f8')]
        arr=np.fromiter(rows(),dtype=dtype)
    assert arr.size and np.all(arr['recv'][1:]>=arr['recv'][:-1])
    return arr

def iso(t):return datetime.fromtimestamp(int(t)/usec,timezone.utc).isoformat(timespec='microseconds')

def at(arr,times):
    i=np.searchsorted(arr['recv'],times,side='right')-1
    pairs=arr[np.maximum(i,0)]
    valid=(i>=0)&(pairs['ask']>=pairs['bid'])&(pairs['bid']>0)&(pairs['ask_size']>0)&(pairs['bid_size']>0)
    return pairs,valid

def snapshot(time,payload,delta,direction):
    return {'asof_utc':iso(time),'gap_btc_per_eth':float(delta),'direction':direction,'lanes':[{key: float(view[key]) if key not in ('recv','exch') else int(view[key]) for key in view.dtype.names} for view in payload],'all_exchange_clock_le_cut':all(row['exch']<=time for row in payload),'oldest_latest_update_age_us':max(int(time-row['recv']) for row in payload)}

def stats(arrays,times):
    moment=[at(data,times) for data in arrays]
    a,b,c=(v[0] for v in moment)
    valid=np.logical_and.reduce([p[1] for p in moment]); seen=int(np.sum(valid));
    assert seen>0
    both_sides=[]
    clocks=np.logical_and.reduce([(x[0]['exch']<=times) for x in moment])
    freshest=np.logical_and.reduce([(times-x[0]['recv']<=5*usec)&(times-x[0]['exch']<=5*usec) for x in moment])
    fresh=valid&clocks&freshest
    with np.errstate(invalid='ignore',divide='ignore'):
        forward=a['bid']-b['ask']/c['bid']
        reverse=b['bid']/c['ask']-a['ask']
    for gap,direction in [(forward,'direct sell'),(reverse,'direct buy')]:
        metric=np.where(valid,gap,-np.inf)
        best=int(np.argmax(metric))
        thresholded=valid & (gap>threshold)
        strict_count=int(np.sum(thresholded & fresh))
        best_fresh=int(np.argmax(np.where(fresh,gap,-np.inf)))
        clock_aligned=snapshot(times[best_fresh],[a[best_fresh],b[best_fresh],c[best_fresh]],gap[best_fresh],direction) if np.any(fresh) else None
        indexes=np.flatnonzero(thresholded & clocks & freshest)[:25]
        both_sides.append({'direction':direction,'raw_trigger_polls':int(np.sum(thresholded)),'trigger_polls_exchange_causal_and_5s_last_update':strict_count,'max_gap':snapshot(times[best], [a[best],b[best],c[best]],metric[best],direction),'max_both_clocks_recent_gap':clock_aligned,'earliest_strict_witnesses':[snapshot(times[i],[a[i],b[i],c[i]],gap[i],direction) for i in indexes]})
    return {'valid':seen,'valid_both_clocks_within_5s':int(np.sum(fresh)),'both':both_sides}

routes=[]
feeds=[]
for day,rows in plans.items():
    start=int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())*usec
    end=start+24*3600*usec
    data={}
    for row in rows:
        if not row.get('has_quote_rows'):
            feeds.append(row);continue
        arr=read_rows(row)
        feeds.append({**row,'message_count':arr.size,'exchange_ahead_of_receive_rows':int(np.sum(arr['exch']>arr['recv']))})
        data[(row['venue'],row['symbol'])]=arr
    tick=np.arange(start,end,usec//2,dtype='i8')
    for venue,(b,c) in B_C.items():
        if not (venue,b) in data or not (venue,c) in data:continue
        for direct,sy in A.items():
            if direct==venue or (direct,sy) not in data:continue
            case=[(direct,sy),(venue,b),(venue,c)]
            arrays=[data[x] for x in case]
            event=np.unique(np.concatenate([arr['recv'] for arr in arrays]))
            event=event[(event>=start)&(event<end)]
            result={'day':day,'route':case,'utc_500ms':stats(arrays,tick),'market_change_clock':stats(arrays,event)}
            routes.append(result)
            raw=result['market_change_clock']['both']; print(day,direct,venue,[x['raw_trigger_polls'] for x in raw],max(x['max_gap']['gap_btc_per_eth'] for x in raw),flush=True)

def total(key,count):return sum(sum(x[count] for x in r[key]['both']) for r in routes)
proof={'scope':'The date and venue matrix was fixed before screening. A differs from B/C, which share one exchange. One screen uses receive-time 500ms UTC ticks. One screens every unique received BBO change time, using same-lane row order for exact-time ties. The strict sensitivity requires both exchange-event and local-receipt ages at most five seconds. This is a diagnostic restriction rather than a source gate, and an old quote timestamp does not prove a market outage. These are signals and capacities only.', 'threshold_strict_btc_per_eth':threshold, 'numpy_version':np.__version__, 'routes':routes,'feed_manifest':feeds,'counts':{'route_days':len(routes),'recorded_bbo_messages':sum(x.get('message_count',0) for x in feeds),'usable_500ms_polls':sum(x['utc_500ms']['valid'] for x in routes),'usable_event_polls':sum(x['market_change_clock']['valid'] for x in routes),'raw_500ms_threshold_polls':total('utc_500ms','raw_trigger_polls'),'raw_all_event_threshold_polls':total('market_change_clock','raw_trigger_polls'),'event_threshold_polls_causal_5s':total('market_change_clock','trigger_polls_exchange_causal_and_5s_last_update')}}
out=root/'screen39-r81.json';out.write_text(json.dumps(proof,indent=2)+'\n');print(proof['counts'],sha256(out.read_bytes()).hexdigest())
