"""Bounded after-close public bar audit of the two already registered December 4 clocks."""
from collections import defaultdict
from hashlib import sha256
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import argparse,json,time

from openlot_802_capture import ROOT,BASE,CACHE,NAMES,REG,utc,get
from openlot_802_transfer import signed_rsi,trial,CASH,D

SLOTS=(utc("2026-12-04")+300,utc("2026-12-04")+8*3600+1200)
PIN="fe8ca2950675b742e74622c041b628482cb5a985706067e3b6854ef537345b79"

def publish_once(path, payload):
    """Expose a complete receipt, retaining a concurrently published winner."""
    data = json.dumps(payload, sort_keys=True, allow_nan=False).encode("utf-8")
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            temporary = Path(temp.name)
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            pass
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def product_receipt(slot, url, cache=CACHE, opener=urlopen, clock=time.time):
    """Keep a timed public receipt per slot, separate from older static product caches."""
    if slot not in SLOTS or url not in {base + "products/" + s for base in BASE.values() for s in NAMES}:
        raise ValueError("Unregistered product source")
    if clock() < slot + 660:
        raise ValueError("Product receipt requested before the after-close audit")
    folder = cache / f"future-{slot}-products"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (sha256(url.encode()).hexdigest() + ".json")
    if not path.exists():
        requested = clock()
        with opener(Request(url, headers={"User-Agent": "market-history-research/1"}), timeout=12) as response:
            raw = response.read()
        received = clock()
        body = json.loads(raw)
        if not body.get("success") or not isinstance(body.get("result"), dict):
            raise ValueError("Official product receipt unavailable")
        envelope = dict(url=url, requested=requested, received=received,
                        hash=sha256(raw).hexdigest(), body=raw.decode("utf-8"))
        publish_once(path, envelope)
    record = json.loads(path.read_bytes())
    encoded = record["body"].encode("utf-8")
    body = json.loads(encoded)
    if (record["url"] != url or sha256(encoded).hexdigest() != record["hash"]
            or not slot + 660 <= record["requested"] <= record["received"] <= clock()
            or body.get("success") is not True or not isinstance(body.get("result"), dict)):
        raise ValueError("Invalid dated product receipt")
    value = body["result"]
    receipt = {key: record[key] for key in ("url", "requested", "received", "hash")}
    return value, dict(receipt, count=len(value), storage="slot_product_http")


def study(t,now):
    assert sha256(REG.read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PIN
    if t not in SLOTS:raise ValueError("Outside registered follow-up")
    if now<t+660:return dict(slot=t,status="scheduled",earliest_audit=t+660)
    path=ROOT/f"openlot_802_future_{t}.json"
    if path.exists():return json.loads(path.read_bytes())
    CACHE.mkdir(exist_ok=True,parents=True)
    receipts=[];series=defaultdict(dict);meta=defaultdict(dict)
    def fetch(v,route,**params):
        url=BASE[v]+route+("?"+urlencode(params) if params else "")
        if route.startswith("products/"):
            product, receipt=product_receipt(t,url)
            receipts.append(receipt)
            return product
        raw,h=get(url);receipts.append(dict(url=url,hash=h,received=time.time(),count=None if raw is None else len(raw)))
        if raw is None:raise ValueError("Official data receipt unavailable")
        return raw
    day=(t//86400)*86400;end=t-300;eligible=[]
    expected=set(range(day-172800,end,300))
    missing={}
    for s in NAMES:
        rows=fetch("production","history/candles",symbol=s,resolution="5m",start=day-172800,end=end-1)
        src={r["time"]:r for r in rows};assert len(src)==len(rows)
        absent=sorted(expected-src.keys())
        if absent:
            missing[s]=dict(count=len(absent),first=absent[0],last=absent[-1])
            continue
        state=signed_rsi(src,day,end).get(end)
        if state and state[0] and 0<=end-state[1]<=86400:eligible.append((s,*state))
    eligible.sort(key=lambda x:(-x[2],x[0]));chosen=eligible[:4]
    result=dict(slot=t,protocol=PIN,status="no_signal",receipts=receipts,actual_orders=0,account_pnl=None,
                timing="public candle reconstruction after deadline, no in-minute evidence")
    if missing:
        result.update(status="incomplete_signal_inputs",signal_input_missing=missing)
    elif len(chosen)==4 and chosen[0][2]==end:
        e=dict(t=t,sides={s:side for s,side,when,rsi in chosen});result.update(status="signal",proposal=e,standalone={})
        for venue in BASE:
            for s in e["sides"]:
                meta[venue][s]=fetch(venue,"products/"+s)
                for symbol in (s,"MARK:"+s):
                    rows=fetch(venue,"history/candles",symbol=symbol,resolution="1m",start=t-60,end=t+659)
                    series[venue,"1m",symbol]={r["time"]:r for r in rows}
            result["standalone"][venue]={m:trial(e,meta[venue],series,venue,m,CASH,D(0)) for m in ("candidate","all_long","reversed")}
    publish_once(path, result)
    return json.loads(path.read_bytes())

if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("slot",type=int,choices=SLOTS)
    res=study(a.parse_args().slot,time.time());print(json.dumps({k:v for k,v in res.items() if k not in ("receipts","standalone")}))
