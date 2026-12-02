import bisect
import collections
import datetime as dt
import gzip
import hashlib
import json
import sys
from decimal import Decimal as D
from pathlib import Path

root=Path(sys.argv[1])
base=1796083200*10**9
second=10**9
end=base+8*60*second
threshold=D(".0007")
def sha(b):return hashlib.sha256(b).hexdigest()
def t_ns(t):
    stem,*part=t.rstrip("Z").split(".")
    return int(dt.datetime.fromisoformat(stem).replace(tzinfo=dt.timezone.utc).timestamp())*second+(int(part[0].ljust(9,"0")) if part else 0)
def venue_time(t):
    return int(t)*10**(19-len(str(t)))
def clock(n):
    sec,ns=divmod(n,second)
    return dt.datetime.fromtimestamp(sec,dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")+f".{ns:09d}Z"

class Book:
    def __init__(self,key):
        self.key=key
        self.bid={}
        self.ask={}
        self.u=None
        self.buffer=[]
        self.states=[]
        self.metrics=collections.Counter()
    def apply(self,bid,ask):
        for side,shelf in ((self.bid,bid),(self.ask,ask)):
            for p,q,*_ in shelf:
                price,qty=D(p),D(q)
                assert price>0 and qty>=0
                if qty:side[price]=qty
                else:side.pop(price,None)
    def state(self,t,e):
        assert self.bid and self.ask
        bid,ask=max(self.bid),min(self.ask)
        assert bid<=ask
        self.states.append((t,e,self.u,bid,ask,self.bid[bid],self.ask[ask]))
    def apply_binance(self,t,update):
        if self.u is None:
            self.buffer.append((t,update))
            return
        if update["u"]<=self.u:
            self.metrics["duplicates_skipped"]+=1
            return
        assert update["U"]<=self.u+1<=update["u"],(self.key,t,self.u,update["U"],update["u"])
        self.u=update["u"]
        self.apply(update["b"],update["a"])
        self.state(t,venue_time(update["E"]))
        self.metrics["linked_updates"]+=1
    def snapshot_binance(self,t,book):
        self.ask.clear(); self.bid.clear()
        self.u=book["lastUpdateId"]
        self.apply(book["bids"],book["asks"])
        self.state(t,None)
        for _,old in self.buffer:
            self.apply_binance(t,old)
        self.buffer.clear()
        self.metrics["applied_snapshots"]+=1
    def add_okx(self,t,msg):
        x=msg["data"][0]
        if msg["action"]=="snapshot":
            self.ask.clear(); self.bid.clear()
            assert x["prevSeqId"]==-1
            self.metrics["applied_snapshots"]+=1
        else:
            assert self.u is not None and x["prevSeqId"]==self.u,(self.key,t,self.u,x["prevSeqId"])
            self.metrics["linked_updates"]+=1
        self.u=x["seqId"]
        self.apply(x["bids"],x["asks"])
        self.state(t,venue_time(x["ts"]))

anchor=json.loads((root/"december-anchor-receipts.json").read_bytes())
rest=json.loads((root/"december-continue-receipts.json").read_bytes())
books={k:Book(k) for k in ("ETH-BTC","ETHUSDT","BTCUSDT")}
connections={}
for venue in ("okex","binance"):
    fs=[next(x for x in manifest if x["venue"]==venue) for manifest in (anchor,rest)]
    previous=-1
    for receipt in fs:
        raw=(root/receipt["file"]).read_bytes()
        assert len(raw)==receipt["bytes"] and sha(raw)==receipt["sha256"]
        for line in gzip.decompress(raw).splitlines():
            assert line,"native collector disconnect marker"
            date,b=line.split(b" ",1)
            t=t_ns(date.decode())
            assert t>=previous
            previous=t
            if t>=end:continue
            msg=json.loads(b)
            if venue=="binance":
                stream=msg["stream"]
                symbol=stream.split("@")[0].upper()
                if stream.endswith("depthSnapshot"):
                    books[symbol].snapshot_binance(t,msg["data"])
                else:
                    books[symbol].apply_binance(t,msg["data"])
            elif msg.get("action") in ("snapshot","update"):
                books["ETH-BTC"].add_okx(t,msg)
            else:
                assert msg["event"] in ("subscribe","notice") or (msg["event"]=="unsubscribe" and books["ETH-BTC"].u is None),msg
    connections[venue]=len(fs)
a,b,c=books.values()
ordered=[a,b,c]
assert all(book.metrics["applied_snapshots"]==1 for book in ordered)
assert all(book.states[0][0]<=base+second//2 and book.states[-1][0]>=end-second for book in ordered)
states=[book.states for book in ordered]
stamps=[[s[0] for s in area] for area in states]

def screen(times):
    counts=collections.Counter()
    peak=None
    fresh_peak=None
    first=None
    first_fresh=None
    for t in times:
        pos=[bisect.bisect_right(s,t)-1 for s in stamps]
        if min(pos)<0:continue
        x,y,z = [ss[i] for ss,i in zip(states,pos)]
        counts["observed"]+=1
        fresh=all(s[1] is not None and 0<=t-s[1]<=5*second and 0<=t-s[0]<=5*second for s in (x,y,z))
        counts["two_clock_recent"]+=fresh
        for side,value in (("sell direct",x[3]-y[4]/z[3]),("buy direct",y[3]/z[4]-x[4])):
            if value>threshold:
                counts["raw_hits"]+=1
                if first is None:first=(t,side,value,x,y,z)
                if fresh:
                    counts["fresh_hits"]+=1
                    if first_fresh is None:first_fresh=(t,side,value,x,y,z)
            if peak is None or peak[2]<value:peak=(t,side,value,x,y,z)
            if fresh and (fresh_peak is None or fresh_peak[2]<value):fresh_peak=(t,side,value,x,y,z)
    def clean(r):
        if r is None:return None
        t,s,v,*data=r
        lanes=[]
        for name,(recv,event,uid,bid,ask,bid_size,ask_size) in zip(books,data):
            lanes.append({"market":name,"receipt_utc":clock(recv),"venue_utc":clock(event) if event else None,"id":uid,"bid":str(bid),"ask":str(ask),"bid_size":str(bid_size),"ask_size":str(ask_size)})
        return {"time_utc":clock(t),"side":s,"gap":str(v),"lanes":lanes}
    return {"counts":{k:counts[k] for k in ("observed","two_clock_recent","raw_hits","fresh_hits")},"largest":clean(peak),"largest_two_clock_recent":clean(fresh_peak),"first_trigger":clean(first),"first_fresh_trigger":clean(first_fresh)}

fixed=screen(range(base,end,second//2))
native=screen(sorted(set(t for s in states for t,*_ in s)))
out={"strategy_id":39,"source":"https://www.fmz.com/strategy/144257","scope":"Near-live 2026-12-01 UTC comparison using an anchored OKX ETH/BTC direct lane, and common Binance ETHUSDT and BTCUSDT spot account lanes. Causality from native receipt clocks. Initial snapshots precede the first fully observable 500 ms scheduled tick.","threshold":str(threshold),"eth_size":"0.1",
   "native_links":{k:{**dict(v.metrics),"first":clock(v.states[0][0]),"last":clock(v.states[-1][0]),"first_id":v.states[0][2],"last_id":v.states[-1][2]} for k,v in books.items()},"fixed_500ms":fixed,"all_update_receipts":native,"capture_receipts":anchor+rest}
path=root/"round125-39-december-native.json"
path.write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
print("fixed",fixed["counts"],"native",native["counts"])
print("peak",native["largest"]["time_utc"],native["largest"]["gap"])
print(path.name,sha(path.read_bytes()))
