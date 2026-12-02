import bisect
import collections
import datetime as dt
import gzip
import hashlib
import io
import json
import re
import sys
import zipfile
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(sys.argv[1])
SOURCE = Path(sys.argv[2])
sys.path.insert(0, str(ROOT/"readers"))
import duckdb
import zstandard

NS = 1_000_000_000
MS = 1_000_000
CANDIDATES = {
    "axl": (690,"2024-03-01T11:30:00Z","https://www.binance.com/en-AE/support/announcement/detail/2eb66d061d214c31a096cff35ede9360"),
    "wlfi": (780,"2025-09-01T13:00:00Z","https://www.binance.com/en/support/announcement/detail/503b79756ba04a1cac0dfd6216958422"),
}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def clock(v):
    t, frac = divmod(v,NS)
    return dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")+f".{frac:09d}Z"

def time_ns(text):
    stem,*fraction = text.rstrip("Z").split(".")
    return int(dt.datetime.fromisoformat(stem).replace(tzinfo=dt.timezone.utc).timestamp())*NS + (int(fraction[0].ljust(9,"0")) if fraction else 0)

def captured(record):
    raw = (ROOT/record["file"]).read_bytes()
    assert record["status"] == 200 and record["bytes"]==len(raw) and record["sha256"]==sha(raw)
    return raw

def clocks(lead, minute, records):
    trades,books = [],[]
    counts = {}
    for k in range(minute-1,minute+3):
        raw = gzip.decompress(captured(records[f"{lead}-native-{k}"]))
        counts[k] = collections.Counter()
        for line in raw.splitlines():
            if not line:
                counts[k]["blank"] += 1
                continue
            t,b = line.split(b" ",1)
            item = json.loads(b)["data"]
            kind = item.get("e","bookTicker" if all(x in item for x in "uAbB") else "other")
            counts[k][kind] += 1
            if kind == "trade":
                trades.append((time_ns(t.decode()),item))
            if kind == "bookTicker":
                books.append((time_ns(t.decode()),item))
    assert not counts[minute-1]
    assert not any("depthSnapshot" in row for row in counts.values())
    assert all(a[1]["t"]+1==b[1]["t"] for a,b in zip(trades,trades[1:]))
    assert all(a[0]<=b[0] for data in (trades,books) for a,b in zip(data,data[1:]))
    return trades,books,counts

def issuer_join(lead, trades, records):
    blob=captured(records[lead+"-trades"])
    assert sha(blob)==captured(records[lead+"-trades-checksum"]).decode().split()[0]
    index={x["t"]:x for _,x in trades}
    count=0
    with zipfile.ZipFile(io.BytesIO(blob)) as arc, arc.open(arc.namelist()[0]) as f:
        first=next(f).decode().strip().split(",")
        for line in f:
            key,px,qty,_,time,maker,_=line.decode().strip().split(",")
            t=int(key)
            if t>trades[-1][1]["t"]:break
            if t in index:
                k=index[t]
                assert (D(k["p"]),D(k["q"]),k["T"],k["m"])==(D(px),D(qty),int(time),maker.lower()=="true")
                count+=1
    assert first[0]=="0" and count==len(trades)
    return first,count

class EndOfArchive(Exception):
    pass

def observe(code, label, first, trades, books, starts, first_delay):
    trade_times=[t for t,_ in trades]
    book_times=[t for t,_ in books]
    horizon=min(trade_times[-1],book_times[-1])-250*MS
    intents=[]
    class Mock:
        now=starts
        def GetAccount(self):return {"Stocks":0}
        def GetCurrency(self):return label.upper()+"_USDT"
        def SetPrecision(self, p, q):assert (p,q)==(1,0)
        def GetTicker(self):
            if not intents:
                return {"Last":first}
            return {"Last":D(trades[bisect.bisect_right(trade_times,self.now)-1][1]["p"])}
        def record(self, method, qty, delay):
            arrive=self.now+delay
            i=bisect.bisect_right(book_times,arrive)-1
            assert i>=0
            t,book=books[i]
            row={"method":method,"request":clock(self.now),"arrive":clock(arrive),"size":int(qty),"bbo_received":clock(t),"book_id":book["u"],
                 "bid":book["b"],"bid_size":book["B"],"ask":book["a"],"ask_size":book["A"]}
            if method=="sell":
                r,x=trades[bisect.bisect_right(trade_times,self.now)-1]
                row["gate_trade"]={"id":x["t"],"last":x["p"],"received":clock(r)}
            intents.append(row)
            self.now=arrive
        def Buy(self,_,qty):self.record("buy",qty,first_delay if not intents else 40*MS)
        def Sell(self,_,qty):self.record("sell",qty,40*MS)
        def Sleep(self,ms):
            self.now+=ms*MS
            if self.now>horizon:raise EndOfArchive()
    broker=Mock()
    ctx={"exchange":broker,"XX":D(200),"Log":lambda *args:None,"Sleep":broker.Sleep}
    exec(compile(code,"pinned strategy","exec"),ctx)
    returned=False
    try:
        ctx["main"]()
        returned=True
    except EndOfArchive:
        pass
    buys=[order for order in intents if order["method"]=="buy"]
    assert len(buys)==5
    buy_touch=[D(x["size"])/D(x["ask"]) for x in buys]
    asks_can_supply=all(D(x["ask_size"])>=q for x,q in zip(buys,buy_touch))
    ids_distinct=len({x["book_id"] for x in buys})==len(buys)
    sell=next((x for x in intents if x["method"]=="sell"),None)
    want_sell=int(D(200)/first/3)
    assert not sell or sell["size"]==want_sell
    q=sum(buy_touch)
    retry_window_start = starts + first_delay + (4*40 + 15_000)*MS
    post_wait_trades = [D(v["p"]) for t,v in trades if retry_window_start<=t<=horizon]
    return {"initial_last":str(first),"start":clock(starts),"first_buy_latency_ms":first_delay//MS,"other_buy_and_sell_latency_ms":40,
            "code_returned_on_mock_null_sell":returned,"horizon":clock(horizon),"source_orders":intents,"source_sell_size":want_sell,
            "all_buy_touch_sizes_cover":asks_can_supply,"all_buy_book_ids_distinct":ids_distinct,
            "bid_touch_size_covers_sell":None if sell is None else D(sell["bid_size"])>=want_sell,
            "illustrative_full_touch_purchase_base_before_rounding_and_fees":str(q) if asks_can_supply and ids_distinct else None,
            "illustrative_residual_base_before_rounding_and_fees":str(q-want_sell) if sell is not None and asks_can_supply and ids_distinct and D(sell["bid_size"])>=want_sell else None,
            "highest_native_last_after_minimum_wait":str(max(post_wait_trades)) if post_wait_trades else None,
            "verified_accepted_or_attributed_fills":0}

manifest=json.loads((ROOT/"round124-market-receipts.json").read_bytes())
by_name={x["name"]:x for x in manifest}
raw=SOURCE.read_bytes()
assert sha(raw)=="b53c9680909c6640b0af00566160eec148e90d8a25b285b33d0b8ea506bbcf13"
source=re.search(r"``` python\n(.*?)\n```",raw.decode().replace("\r\n","\n"),re.S)[1]
summary=[]
for label,(minute,scheduled,notice) in CANDIDATES.items():
    start=time_ns(scheduled)
    trades,books,counts=clocks(label,minute,by_name)
    first,n=issuer_join(label,trades,by_name)
    assert int(first[4])*10**(19-len(first[4]))==start
    t,v=trades[0]
    a,b=books[0]
    summary.append({"market":label.upper()+"USDT","listing_notice":notice,"open_utc":scheduled,
       "issuer_first":{"id":0,"price":first[1],"base":first[2],"event_utc":clock(start)},
       "tardis_first_trade":{"id":v["t"],"price":v["p"],"received":clock(t)},
       "tardis_first_book":{"id":b["u"],"bid":b["b"],"ask":b["a"],"received":clock(a)},
       "issuer_trades_joined_from_native":n,"native_event_counts":counts,"opening_snapshot":False,
       "opening_last_delayed_buy_case":observe(source,label,D(first[1]),trades,books,start+MS,4*NS),
       "first_native_last_case":observe(source,label,D(v["p"]),trades,books,max(t,a),40*MS)})
hc = json.loads((ROOT/"cryptohft-receipts.json").read_bytes())
db = duckdb.connect()
normalized={}
for rec in hc:
    payload=captured(rec)
    name="book" if "orderbook.parquet" in rec["file"] else "trades"
    decoded=ROOT/rec["file"].replace(".parquet","-decoded.parquet")
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(payload)) as r, decoded.open("wb") as f:
        while buf:=r.read(1_048_576):
            f.write(buf)
    assert decoded.read_bytes()[:4]==b"PAR1"
    select="COUNT(*), MIN(received_time), MIN(event_time)"
    select+=", MIN(received_time) FILTER (WHERE event_type='snapshot')" if name=="book" else ", MIN(trade_id)"
    n,r,e,first_id = db.execute(f"SELECT {select} FROM read_parquet(?)",[str(decoded)]).fetchone()
    normalized[name]={"rows":n,"first_received_utc":clock(r),"first_event_utc":clock(e*MS),"first_snapshot_utc":clock(first_id) if name=="book" and first_id else None,
                      "first_trade_id":first_id if name=="trades" else None,"receipt":rec}
boundary=json.loads((ROOT/"historical-exchange-info-receipts.json").read_bytes())
assert all(x["status"]==200 and x["records"]==0 and sha((ROOT/(x["key"]+".body")).read_bytes())==x["sha256"] for x in boundary)
out={"id":1384,"results":[],"coverage":[[1384,"Pending · low-priced openings retain residual inventory after the authored sale",
     "Signed issuer trades start at each official opening. The public L2 captures miss the opening state. In recorded top-of-book latency controls, a fully covered sale can leave positive base inventory because the unmodified code returns without liquidating it. No verified full cycle."]],
     "source":{"url":"https://www.fmz.com/strategy/324178","sha256":sha(raw),"XX":200},
     "rules_boundary":"Three exact-date issuer archive searches yielded no pair rules. Opening quote-order authorization, accepted quantities and fees remain unverified.",
     "control_scope":"The listing dates and markets were selected before quote retrieval. After measuring the missing early depth interval, the signed first-print Last sensitivity used an assumed 1ms observation and 4s first-buy delay to reach the available public BBO. This timing is a diagnostic assumption. Subsequent callbacks are assumed at 40ms. First-native branch uses 40ms throughout. Full touch arithmetic uses displayed level capacities and independent displayed states, with no price or inventory fabricated, no case claiming order admission, settlement, costs or a complete cycle.",
     "independent_archive":{"docs":"https://www.cryptohftdata.com/datasets/binance-orderbook-data","protocol":"Public Binance Spot hour parquet inside outer zstd, no key","available":normalized},
     "markets":summary,"historical_exchange_info":boundary,"capture_receipts":manifest}
print(json.dumps(out,indent=2))
