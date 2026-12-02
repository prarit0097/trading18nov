from decimal import Decimal as D
import csv,gzip,io,json
from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
from bisect import bisect_right
root=Path(__file__).parent
start,end=1788480000000,1788508800000
books=[];trades=[]
def tick(v):
 a=D(v)*10
 assert a==int(a)
 return int(a)
with ZipFile(root/'BTC-USD-futureschain-trades-2026-09-04.zip') as z,z.open(z.namelist()[0]) as f:
 for r in csv.DictReader(io.TextIOWrapper(f,encoding='utf8')):
  if r["instrument_name"]!="BTC-USD-260904":continue
  assert r["source"] in ("0","1") and r["side"] in ("buy","sell")
  trades.append((int(r["created_time"]),int(r["trade_id"]),int(r["side"]=="sell"),tick(r["price"]),tick(r["size"])))
trades.sort()
last_before=next(r for r in reversed(trades) if r[0]<start)
assert all(b[1]==a[1]+1 for a,b in zip(trades,trades[1:]))
with gzip.open(root/'BTC-USD-260904.OK.csv.gz','rt',encoding='utf8',newline='') as f:
 for r in csv.DictReader(f):
  ts=max(int(r['timeMs']),int(r['exchTimeMs']))
  assert start<=ts<end
  bid,ask=tick(r['bid_1_px']),tick(r['ask_1_px'])
  bn,an=tick(r['bid_1_qty']),tick(r['ask_1_qty'])
  assert 0<bid<=ask and min(bn,an)>0
  books.append((ts,[[ask,an]],[[bid,bn]]))
books.sort(key=lambda q:q[0])
times=list(t[0] for t in trades)
vol=0
data=[]
for ts,ask,bid in books:
 idx=bisect_right(times,ts)-1
 data.append([ts,ask,bid,trades[idx][3],0,0,[]])
for t,i,side,p,q in trades:
 if start<=t<end:data.append([t,[],[],p,q,0,[[t,side,p,q]]])
data.sort(key=lambda x:(x[0],bool(x[1])))
detail={"symbol":"BTC_USD.this_week","alias":"BTC-USD-260904","baseCurrency":"BTC","basePrecision":1,
 "quoteCurrency":"USD","quotePrecision":1,"marginCurrency":"BTC","minQty":0.1,"maxQty":3000,
 "minNotional":0,"maxNotional":1e9,"priceTick":0.1,"volumeTick":0.1,"eid":"Futures_OKX",
 "contractType":"this_week","marginLevel":10,"volumeMultiple":100}
obj=dict(detail=detail,schema=["time","asks","bids","close","vol","position","trades"],data=data)
p=root/'native-engine-weekly-tape.json'
raw=(json.dumps(obj,separators=(',',':'))+'\n').encode()
p.write_bytes(raw)
receipt=dict(derived_bytes=len(raw),derived_sha256=sha256(raw).hexdigest(),book_rows=len(books),
             last_pre_start_trade=list(last_before),trades=len(trades),first_book=data[0],last_book=next(r for r in reversed(data) if r[1]),
             quantity_scales="book/trade lots and prices coded at issuer observed 0.1 increments",
             callback_settlement_evidence="Final delivery remains separate; no settlement event injected.")
(root/'tape-derivation.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(receipt)
