from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import json
import pyarrow.parquet as pq

base=Path(__file__).resolve().parent
start=1796196600000
end=1796198400000
def compare(symbol):
    market_url='https://api.bybit.com/v5/market/kline?'+urlencode({
        'category':'spot','symbol':symbol,'interval':'1',
        'start':start,'end':end-1,'limit':30})
    req=Request(market_url,headers={'User-Agent':'Market research evidence checker'})
    with urlopen(req,timeout=11) as r:
        raw=r.read(20000)
        assert r.status==200
    data=json.loads(raw)
    assert data['retCode']==0 and data['result']['category']=='spot' and data['result']['symbol']==symbol
    candles={int(row[0]):tuple(Decimal(x) for x in row[1:]) for row in data['result']['list']}
    expected_times=set(range(start,end,60000))
    assert set(candles)==expected_times
    minute_trades=defaultdict(list)
    obj_hashes={}
    for hour in (7,8):
        p=base/f'{symbol}-{hour:02d}.parquet'
        obj_hashes[p.name]=sha256(p.read_bytes()).hexdigest()
        table=pq.read_table(p,columns=['symbol','trade_time','trade_id','price','quantity'])
        for row in table.to_pylist():
            assert row['symbol']==symbol
            stamp=row['trade_time']
            if start<=stamp<end:
                minute_trades[stamp//60000*60000].append((stamp,row['trade_id'],Decimal(row['price']),Decimal(row['quantity'])))
    assert set(minute_trades)==expected_times
    matched_ohlc=0
    matched_high_low=0
    matched_boundary_time_prices=0
    matched_volume=0
    matched_turnover=0
    differences=[]
    for stamp,trades in sorted(minute_trades.items()):
        # Trade ID sort is a deterministic convenience. At equal millisecond times it is not a venue replay order.
        ordered=sorted(trades,key=lambda k:k[:2])
        prices=[r[2] for r in ordered]
        candidate=(prices[0],max(prices),min(prices),prices[-1],
                   sum(r[3] for r in ordered),sum(r[2]*r[3] for r in ordered))
        target=candles[stamp]
        matched_ohlc+=candidate[:4]==target[:4]
        matched_high_low+=candidate[1:3]==target[1:3]
        possible_opens={r[2] for r in ordered if r[0]==ordered[0][0]}
        possible_closes={r[2] for r in ordered if r[0]==ordered[-1][0]}
        boundary_prices_match=target[0] in possible_opens and target[3] in possible_closes
        matched_boundary_time_prices+=boundary_prices_match
        matched_volume+=candidate[4]==target[4]
        matched_turnover+=candidate[5]==target[5]
        if candidate!=target:
            differences.append({'utc':datetime.fromtimestamp(stamp/1000,timezone.utc).isoformat(),
                'open_close_tie_counts':[sum(r[0]==ordered[0][0] for r in ordered),sum(r[0]==ordered[-1][0] for r in ordered)],
                'matching_fields':[x==y for x,y in zip(candidate,target)],'open_close_prices_at_boundary_times':boundary_prices_match,'volume_difference':str(candidate[4]-target[4]),'turnover_difference':str(candidate[5]-target[5])})
    v=sum(row[4] for row in candles.values())
    qi=sum(row[5] for row in candles.values())
    return {'symbol':symbol,'issuer_url':market_url,'issuer_candles_sha256':sha256(raw).hexdigest(),
            'objects_sha256':obj_hashes,'closed_minute_count':len(candles),
            'archive_trade_count':sum(map(len,minute_trades.values())),
            'exact_minutes_with_matching_ohlc_under_id_sort':matched_ohlc,
            'exact_minutes_with_matching_high_low':matched_high_low,
            'exact_minutes_with_issuer_open_and_close_prices_at_correct_boundary_times':matched_boundary_time_prices,'exact_minutes_with_matching_volume':matched_volume,
            'exact_minutes_with_matching_turnover':matched_turnover,
            'volume_weighted_price_from_issuer_candle_turnover':str(qi/v),
            'mean_of_issuer_minute_closes':str(sum(row[3] for row in candles.values())/len(candles)),
            'differences':differences}
with ThreadPoolExecutor(max_workers=2) as pool:
    reports=list(pool.map(compare,['BTCUSDT','ETHUSDT']))
(base/'bybit-minute-crosscheck.json').write_text(json.dumps(reports,indent=2)+chr(10),encoding='utf-8')
for row in reports:
    print(row['symbol'],row['archive_trade_count'],row['exact_minutes_with_matching_high_low'],row['exact_minutes_with_issuer_open_and_close_prices_at_correct_boundary_times'],
          row['exact_minutes_with_matching_volume'],row['exact_minutes_with_matching_turnover'],
          row['volume_weighted_price_from_issuer_candle_turnover'])
