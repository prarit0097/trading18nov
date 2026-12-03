"""Trace unresolved native testnet exits without moving their timestamp or assuming a fill."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
BASE="https://cdn-ind.testnet.deltaex.org/v2"
CACHE=Path("F:/Trade-research-scratch/r6_exit_trace")
SPEC="7a460d86fd62129a04be1cd514229f650c5cb6e40a2f6c15fede7fc04292c0ee"
SOURCE="3f515698c90de7f11c451a87c7c903e7d44f70988230f9c4aec5cf7ef28da3bf"
INPUT="85bd0c9c824c80bc32a96f6e797de049382e29875ec0fc97a288d448531cba6e"
PACK=ROOT/"r6_exit_trace_market.json.gz"
RESULT=ROOT/"r6_exit_trace_results.json"
CONTROL=1795442700


def digest(b):return sha256(b).hexdigest()


def encoded(x):return json.dumps(x,separators=(",",":"),sort_keys=True,allow_nan=False).encode()


def original():
    assert digest((ROOT/"r6_exit_trace_protocol.md").read_bytes().replace(b"\r\n",b"\n"))==SPEC
    raw=(ROOT/"r6_clock_history_results.json").read_bytes()
    assert digest(raw.replace(b"\r\n",b"\n"))==SOURCE
    rows=[r for r in json.loads(raw)["signals"] if r["standalone"]["status"]=="unknown_exit"]
    tape=(ROOT/"r6_clock_history_inputs.json.gz").read_bytes();assert digest(tape)==INPUT
    return rows,json.loads(gzip.decompress(tape))


def jobs(rows):
    out={}
    for row in rows:
        t=row["t"];legs=row["standalone"]["models"]["candidate"]["legs"]
        for s,l in legs.items():
            if l["status"]=="modeled":continue
            end=l["clock"]
            assert end==t+600 and s in ("SOLUSD","XRPUSD")
            for duration in ("1m","5s"):
                out[f"{end}-{s}-{duration}"]=BASE+"/history/candles?"+urlencode(dict(symbol=s,resolution=duration,start=end,end=end+59))
            out[f"{end}-{s}-trades"]=BASE+"/trades/"+s+"?"+urlencode(dict(start=end,end=end+59))
    for s in ("SOLUSD","XRPUSD"):
        out["recent-"+s]=BASE+"/trades/"+s
        out["product-"+s]=BASE+"/products/"+s
    out["positive-BTCUSD"]=BASE+"/history/candles?"+urlencode(dict(symbol="BTCUSD",resolution="5s",start=CONTROL,end=CONTROL+59))
    return out


def fetch(job):
    k,url=job;path=CACHE/(digest(url.encode())+".gz")
    if path.exists():return k,json.loads(gzip.decompress(path.read_bytes()))
    for n in range(4):
        try:
            with urlopen(url,timeout=18) as f:raw=f.read();code=f.status
            break
        except HTTPError as e:
            code=e.code;raw=e.read()
            if (code<500 and code!=429) or n==3:break
        except OSError:
            if n==3:raise
        time.sleep(n+1)
    r=dict(url=url,status=code,sha256=digest(raw),raw=raw.decode())
    path.write_bytes(gzip.compress(encoded(r),mtime=0))
    return k,r


def capture():
    rows,_=original();CACHE.mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(5) as pool:items=dict(pool.map(fetch,jobs(rows).items()))
    buf=gzip.compress(encoded(dict(protocol=SPEC,receipts=items)),mtime=0)
    if PACK.exists():assert PACK.read_bytes()==buf
    else:PACK.write_bytes(buf)


def trade_minute(r):
    assert r["timestamp"]>10**14 and r["size"]>0 and D(str(r["price"]))>0
    return r["timestamp"]//1_000_000


def audit():
    rows,source=original();buf=PACK.read_bytes();data=json.loads(gzip.decompress(buf));assert data["protocol"]==SPEC
    pages=data["receipts"];expected=jobs(rows)
    assert set(expected)==set(pages)
    for k,r in pages.items():assert r["url"]==expected[k] and digest(r["raw"].encode())==r["sha256"]
    def get(key,code=200):
        r=pages[key];assert r["status"]==code
        obj=json.loads(r["raw"])
        return obj["result"] if code==200 else obj["error"]
    positive=get("positive-BTCUSD");assert any(r["volume"]>=3 for r in positive)
    controls={}
    for s in ("SOLUSD","XRPUSD"):
        p=get("product-"+s);listed=source["products"][s]
        assert p["symbol"]==s and D(p["contract_value"])==D(listed["contract_value"])==1
        seq=get("recent-"+s);assert all(q["symbol"]==s for q in seq);times=[trade_minute(v) for v in seq]
        assert times
        controls[s]=dict(count=len(seq),first=min(times),last=max(times))
    out=[];states=Counter()
    for r in rows:
        start=r["t"];infos=r["standalone"]["models"]["candidate"]["legs"];working=source["dates"][r["day"]]["minute"]
        known=sum((D(str(m["net"])) for m in infos.values() if m["status"]=="modeled"),D(0))
        missing=[];lower=upper=known
        for s,leg in infos.items():
            if leg["status"]=="modeled":continue
            t=leg["clock"];one=get(f"{t}-{s}-1m")
            assert all(z["time"]==t for z in one)
            current=one[0] if one else None
            old={bar[0]:bar for bar in working[s]}
            original_bar=old.get(t)
            assert original_bar is not None and original_bar[5]<3
            if current:
                assert [current[k] for k in ("time","open","high","low","close","volume")]==old[t]
                assert current["volume"]<3
            five=get(f"{t}-{s}-5s",400)
            assert any(e["message"]=="5s resolution is supported only for BTCUSD, ETHUSD" for e in five["context"]["schema_errors"])
            tr=get(f"{t}-{s}-trades");assert all(q["symbol"]==s for q in tr)
            ts=[trade_minute(v) for v in tr]
            hit=[v for v in tr if t<=trade_minute(v)<t+60]
            assert not hit and ts and min(ts)>t+59
            side=r["sides"][s];entry=D(str(old[start][1]));qty=3*D(source["products"][s]["contract_value"])
            # For an arbitrary nonnegative fill price x, signed net is
            # q * ((side-cost)*x - (side+cost)*entry). This is not a fill model.
            intercept=-qty*(side+D(".00089"))*entry
            if side==1:lower=lower+intercept if lower is not None else None;upper=None
            else:upper=upper+intercept if upper is not None else None;lower=None
            cause="empty_narrow_zero_volume_wide" if current is None and original_bar[5]==0 else "below_three_contracts" if current is not None else "narrow_missing_wide_has_volume"
            states[cause]+=1
            missing.append(dict(symbol=s,side=side,deadline=t,original=leg["status"],original_volume=original_bar[5],volume=None if current is None else current["volume"],
                 candle_open=None if current is None else current["open"],quantity=str(qty),entry=str(entry),minute_reason=cause,
                 five_second="unsupported",recent_prints=dict(count=len(tr),oldest=min(ts),newest=max(ts),matching=0),
                 lower_or_upper_at_zero=str(intercept)))
        out.append(dict(entry_clock=start,known_legs=4-len(missing),known_net=str(known),missing=missing,new_priceable=False,
            hypothetical_if_filled=dict(lower=None if lower is None else str(lower),upper=None if upper is None else str(upper)),
            basket_realized_net=None))
    return dict(protocol=SPEC,source_sha256=SOURCE,pack_sha256=digest(buf),receipts=len(pages),
                missing_candle_reasons=states,original_unknown=len(rows),new_priceable=0,
                positive_control=dict(btc_5s_bars=len(positive),btc_5s_three_contracts=sum(q["volume"]>=3 for q in positive),recent_trade_controls=controls),
                events=out,orders=0)


if __name__=="__main__":
    if "--capture" in sys.argv:capture()
    out=audit()
    if "--write" in sys.argv:RESULT.write_bytes(encoded(out)+b"\n")
    assert json.loads(RESULT.read_bytes())==out
    print(out["missing_candle_reasons"],out["positive_control"])
    for r in out["events"]:print(r["entry_clock"],r["known_net"],r["hypothetical_if_filled"],[(x["symbol"],x["volume"]) for x in r["missing"]])

