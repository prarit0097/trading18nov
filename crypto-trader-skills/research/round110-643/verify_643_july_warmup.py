from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import csv, gzip, json

root=Path(__file__).resolve().parent
h=3_600_000
day=int(datetime(2020,7,1,tzinfo=timezone.utc).timestamp())*1000
receipts=json.loads((root/'july-warmup-receipts.json').read_text())
market=json.loads((root/'round110-643-july-market.json').read_text())
market_inputs={row['symbol']:row for row in market['receipts'] if row['kind']=='trades'}
exact={}
for symbol in market['markets']:
    p=root/(symbol+'-trades.bin')
    assert sha256(p.read_bytes()).hexdigest()==market_inputs[symbol]['sha256']
    bounds={}
    with gzip.open(p,'rt',encoding='utf-8') as file:
        for row in csv.DictReader(file):
            seen=int(row['local_timestamp'])//1000
            t=int(row['timestamp'])//1000
            when=t//h*h
            if day <= when < day+24*h and day <= seen < day+24*h:
                price=Decimal(row['price'])
                lab=bounds.get(when)
                bounds[when]=(max(lab[0],price),min(lab[1],price)) if lab else (price,price)
    assert len(bounds)==24
    exact[symbol]=bounds

by_symbol={symbol:[] for symbol in exact}
lanes={}
for row in receipts:
    p=root/(row['tag']+'.body')
    if not p.exists():
        continue
    raw=p.read_bytes()
    assert sha256(raw).hexdigest()==row['sha256']
    if row['http'] != 200 or not row['tag'].startswith('july-fmz-'):
        continue
    body=json.loads(raw)
    symbol=body['detail']['symbol']
    asset=symbol.split('_')[0]
    ticks=Decimal(str(body['detail']['priceTick']))
    warmup={}
    overlap={}
    for ts,_,high,low,_,_ in body['data']:
        range_check=warmup if day-51*h <= ts < day else overlap if day <= ts < day+24*h else None
        if range_check is not None:
            assert ts%h==0 and ts not in range_check
            range_check[ts]=(high*ticks,low*ticks)
    assert len(warmup)==51 and len(overlap)==24, (symbol,len(warmup),len(overlap))
    comparisons={}
    for dated,bounds in exact.items():
        if not dated.startswith(asset+'-'):
            continue
        worst=max(abs(a-b) for ts in overlap for a,b in zip(overlap[ts],bounds[ts]))
        matched=sum(max(abs(a-b) for a,b in zip(overlap[ts],bounds[ts])) <= ticks for ts in overlap)
        comparisons[dated]={'hours_within_one_fmz_tick':matched,'maximum_high_or_low_gap':str(worst)}
        if matched==24:
            by_symbol[dated].append(symbol)
    lanes[symbol]={'response_alias':body['detail']['alias'],'nominal_warmup_hours':len(warmup),'overlap':comparisons}

report={'strategy_id':643,'warmup_window':'2020-06-28 21:00 to 2020-07-01 00:00 UTC exclusive end',
    'overlap_rule':'All 24 July 1 hourly highs and lows match exact dated trades within one FMZ price tick.',
    'candidates_by_dated_contract':by_symbol,'rolling_lanes':lanes,
    'exact_warmup_proven':False,
    'scope':'The archive uses present-day aliases in the response metadata. July 1 matches cannot establish independent June 28–30 dated OHLC. The original helper remains unresolved.',
    'market_input_sha256':sha256((root/'round110-643-july-market.json').read_bytes()).hexdigest(),
    'probe_receipts_sha256':sha256((root/'july-warmup-receipts.json').read_bytes()).hexdigest(), 'results':[]}
p=root/'round110-643-july-warmup-boundary.json'
p.write_text(json.dumps(report,indent=2)+'\n')
for symbol,aliases in by_symbol.items():
    print(symbol,aliases)
print('report SHA256',sha256(p.read_bytes()).hexdigest())
