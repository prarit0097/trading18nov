from collections import defaultdict
from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
import csv,gzip,hashlib,json

root=Path(__file__).resolve().parent
published_session=root.parent.parent/'round66'/'bybit1102'
market_bytes=(root/'input1102.json.gz').read_bytes()
assert hashlib.sha256(market_bytes).hexdigest()==hashlib.sha256((published_session/'input1102.json.gz').read_bytes()).hexdigest()
market=json.loads(gzip.decompress(market_bytes))
official_file=published_session/'official.csv.gz'
with official_file.open('rb') as f:
    official_hash=hashlib.file_digest(f,'sha256').hexdigest()
assert official_hash==market['archives']['official_trade_crosscheck']['sha256']
day=int(datetime(2022,6,1,tzinfo=timezone.utc).timestamp()*1_000_000)
start=day+20*60_000_000
stop=day+36*60_000_000
price2=lambda x:int(Decimal(x)*2)
initial_seen=market['scope_start_us']-30_000_000
joined={r[6]:r for r in market['trades'] if r[0]<=stop}
assert len(joined)==sum(r[0]<=stop for r in market['trades'])
early=defaultdict(list)
matched=set()
with gzip.open(official_file,'rt',newline='') as stream:
    for r in csv.DictReader(stream):
        observed=int(Decimal(r['timestamp'])*1_000_000)
        if observed>stop+1_000_000:break
        assert r['symbol']=='BTCUSD'
        row_id=r['trdMatchID']
        if row_id in joined:
            v,ex,recv,side,p,q,_=joined[row_id]
            assert row_id not in matched
            assert side=={'Buy':1,'Sell':-1}[r['side']] and price2(r['price'])==p and int(r['size'])==q
            assert abs(ex-observed)<1_000_000
            matched.add(row_id)
        elif observed<initial_seen:
            early[observed//60_000_000*60_000_000].append((price2(r['price']),int(r['size'])))
        elif observed<stop-1_000_000:
            raise AssertionError((r,observed,initial_seen))
assert len(matched)==len(joined)
warm=[]
for bar, rows in sorted(early.items()):
    ps=[p for p,q in rows]
    warm.append({'Time':bar//1000,'Open':ps[0]/2,'High':max(ps)/2,'Low':min(ps)/2,'Close':ps[-1]/2,'Volume':sum(q for p,q in rows)})
assert len(warm)==10 and warm[-1]['Time']==(day+9*60_000_000)//1000
assert all(b['Time']-a['Time']==60000 for a,b in zip(warm,warm[1:]))
assert all(ts<=start or ts>stop for ts in map(int,market['funding_nominal_times']))
out={
 'scope_predeclared':True,
 'market':'Bybit BTCUSD inverse perpetual',
 'day_us':day,'start_us':start,'maximum_end_us':stop,'baseline_boot_wallet_btc':0.2,
 'causal_taker_policy':{'latency_ms':[50,100,200],'primary_latency_ms':100,'max_quote_age_us':1000000,'fee':0.0006,'liquidity_price_bound_from_last_trade_fraction':0.03,'collateral_leverage_envelope':1},
 'first_book_processing_us':initial_seen,
 'earlier_public_trade_bar_prefix':warm,'independent_signed_trade_matches_through_scope_bound':len(matched),
 'market_input_sha256':hashlib.sha256(market_bytes).hexdigest(),'original_public_data_archive_provenance':market['archives'],
 'next_funding_utc_us':min(map(int,market['funding_nominal_times'])),
 'phase_note':'The official trade archive supplies only the initial fully elapsed candle prefix. Snapshot/L2 order book plus capture- and exchange-timestamped trades and marks drive subsequent events. Rows are visible at max(exchange, capture time).',
}
(root/'scope1101.json').write_bytes((json.dumps(out,indent=2)+'\n').encode())
print(json.dumps(out))
