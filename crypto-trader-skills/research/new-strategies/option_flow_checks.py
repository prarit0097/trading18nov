"""Cross-check Deribit archived option-flow reconstruction and Delta historical pricing."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import gzip
import json
import re
from inflation_execution_checks import check_arm

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/option_flow")
OPTIONS=ROOT/"option_flow_inputs.json.gz";DELTA=ROOT/"option_flow_delta.json.gz";RESULT=ROOT/"option_flow_results.json.gz"
FILTER=("block_trade_id","block_trade_leg_count","block_rfq_id","block_delayed","combo_id","combo_trade_id","legs")
FIELDS=("instrument_name","timestamp","trade_id","direction","price","amount","index_price",*FILTER)
SYM=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
DAY=86400000
LOW=D("-.05").exp();HIGH=D(".05").exp()


def digest(b):return sha256(b).hexdigest()
def unpack(path):return json.loads(gzip.decompress(path.read_bytes()))
def economic(r):return {k:r[k] for k in FIELDS if k in r}
def signature(r):return json.dumps(economic(r),sort_keys=True,separators=(",",":"))


def pages(headers,coin,start,end,sort,host,raw,stats):
    by_span={}
    for h in headers:
        p=urlsplit(h["url"]);q=parse_qs(p.query)
        assert p.netloc==host+".deribit.com" and p.scheme=="https" and p.path=="/api/v2/public/get_last_trades_by_currency_and_time"
        lo,hi=h["start"],h["end"]
        assert start<=lo<=hi<=end
        assert q=={k:[str(v)] for k,v in dict(currency=coin,kind="option",start_timestamp=lo,end_timestamp=hi,sorting=sort,count=1000,include_old="true").items()}
        assert (lo,hi) not in by_span and 0<=h["count"]<=1000 and type(h["more"]) is bool
        source=[]
        if raw:
            body=gzip.decompress((CACHE/(digest(h["url"].encode())+".gz")).read_bytes())
            assert digest(body)==h["sha256"]
            p=json.loads(body);v=p["result"];source=v["trades"]
            assert p["testnet"] is False and len(source)==h["count"] and v["has_more"]==h["more"]
            ts=[r["timestamp"] for r in source]
            assert ts==sorted(ts,reverse=(sort=="desc")) and all(lo<=t<=hi for t in ts)
        by_span[lo,hi]=(h,source)
        stats["archived_queries_checked"]+=1
    def walk(a,b):
        h,rows=by_span.pop((a,b))
        if not h["more"]:return h["count"],rows
        assert a<b
        mid=(a+b)//2
        n,x=walk(a,mid);m,y=walk(mid+1,b)
        return n+m,x+y
    count,records=walk(start,end)
    assert not by_span
    return count,records


def reconstruct(coin,rows,a,b,stats):
    signed=D(0);unsigned=D(0);names=set();seen={};types=Counter();reason=Counter()
    selected=[r for r in rows if a<=r["timestamp"]<b]
    for r in selected:
        key=r["trade_id"];description=signature(r)
        if key in seen:
            if seen[key]!=description:return dict(status="conflict",side=None)
            reason["identical_duplicate"]+=1;continue
        seen[key]=description
        if any(r.get(k) for k in FILTER):reason["block_or_combo"]+=1;continue
        name=r["instrument_name"].split("-")
        if len(name)!=4 or name[0]!=coin or name[3] not in ["C","P"] or not re.fullmatch(r"\d+(\.\d+)?",name[2]):
            reason["nonstandard"]+=1;continue
        try:ex=datetime.strptime(name[1],"%d%b%y").replace(tzinfo=timezone.utc,hour=8)
        except ValueError:reason["nonstandard"]+=1;continue
        remaining=int(ex.timestamp())*1000-r["timestamp"]
        if remaining<DAY or remaining>30*DAY:reason["outside_expiry"]+=1;continue
        px,index,amount=(D(str(r.get(k,"NaN"))) for k in ("price","index_price","amount"))
        if not all(x.is_finite() and x>0 for x in (px,index,amount)) or r["direction"] not in ("buy","sell"):
            reason["unknown_fields"]+=1;continue
        if not LOW<=D(name[2])/index<=HIGH:reason["outside_moneyness"]+=1;continue
        reason["eligible"]+=1;names.add(r["instrument_name"])
        usd=(px*index)*amount
        multiplier=(1 if r["direction"]=="buy" else -1)*(1 if name[3]=="C" else -1)
        signed+=multiplier*usd;unsigned+=usd;types[name[3],r["direction"]]+=1
    stats.update({"unique_period_prints":len(seen),"eligible_prints":sum(types.values())})
    state="unknown" if reason["unknown_fields"] else "insufficient" if sum(types.values())<3 or len(names)<2 else "tie" if not signed else "direction"
    return dict(status=state,side=(1 if signed>0 else -1) if state=="direction" else None,counts=dict(reason),unique=len(seen),instruments=len(names),premium_usd=unsigned,signed_usd=signed)


def check_boundaries():
    expiry=int(datetime(2026,11,20,8,tzinfo=timezone.utc).timestamp())*1000
    for days,offset,eligible in ((1,0,True),(30,0,True),(1,1,False),(30,-1,False)):
        stamp=expiry-days*DAY+offset
        base=dict(instrument_name="BTC-20NOV26-100-C",timestamp=stamp,trade_id="a",direction="buy",price=.1,amount=2,index_price=100)
        second=dict(base,instrument_name="BTC-20NOV26-100-P",trade_id="b",direction="sell")
        third=dict(base,trade_id="c",direction="sell")
        records=[base,second,third,dict(base,trade_id="block",block_rfq_id="x"),dict(base,trade_id="combo",combo_trade_id="y")]
        out=reconstruct("BTC",records,stamp,stamp+1,Counter())
        assert out["counts"].get("eligible",0)==(3 if eligible else 0)
        if eligible:
            assert out["signed_usd"]==20 and out["premium_usd"]==60 and out["side"]==1
            complement=[dict(x,direction="sell" if x["direction"]=="buy" else "buy") for x in records]
            assert reconstruct("BTC",complement,stamp,stamp+1,Counter())["signed_usd"]==-20
            assert reconstruct("BTC",records+[base],stamp,stamp+1,Counter())["signed_usd"]==20
            assert reconstruct("BTC",records+[dict(base,amount=3)],stamp,stamp+1,Counter())["status"]=="conflict"
            assert reconstruct("BTC",records,stamp-1,stamp,Counter())["unique"]==0
            outside=dict(base,instrument_name="BTC-20NOV26-106-C",trade_id="outside")
            assert reconstruct("BTC",[outside],stamp,stamp+1,Counter())["counts"]=={"outside_moneyness":1}


def check(raw):
    check_boundaries()
    opts=unpack(OPTIONS);mkt=unpack(DELTA);r=unpack(RESULT);stats=Counter()
    assert r["source"]==digest(OPTIONS.read_bytes()) and r["market"]==digest(DELTA.read_bytes())
    protocol=digest((ROOT/"option_flow_protocol.md").read_bytes().replace(b"\r\n",b"\n"))
    assert protocol==r["protocol"]==opts["protocol"]==mkt["protocol"]
    windows={(w["currency"],w["start"],w["end"]):w for w in opts["windows"]}
    assert len(windows)==len(opts["windows"])==80
    global_ids={}
    for block,day0 in (("nov11_20",datetime(2026,11,11,tzinfo=timezone.utc)),("nov22_dec01",datetime(2026,11,22,tzinfo=timezone.utc))):
        times=[int((day0+timedelta(days=i,hours=h,minutes=m)).timestamp()) for i in range(10) for h,m in [(8,20),(14,35)]]
        book=r["blocks"][block];events=book["rows"];assert [v["t"] for v in events]==times
        held=[]
        for ev in events:
            t=ev["t"];a=(t-1500)*1000;mid=a+600000;b=mid+600000
            assert b==(t-300)*1000 and t//3600==(t+600)//3600
            signs=[];states=[]
            for coin in ("BTC","ETH"):
                w=windows.pop((coin,a,b-1))
                n,original=pages(w["headers"],coin,a,b-1,"asc","history",raw,stats)
                assert len(w["rows"])==n
                if raw:assert [economic(x) for x in original]==w["rows"]
                for row in w["rows"]:
                    assert a<=row["timestamp"]<b
                    key=(coin,row["trade_id"]);desc=signature(row)
                    assert global_ids.setdefault(key,desc)==desc
                for pos,(lo,hi) in enumerate([(a,mid),(mid,b)]):
                    got=reconstruct(coin,w["rows"],lo,hi,stats);expect=ev["features"][coin][pos]
                    for k,value in got.items():
                        if k in ("premium_usd","signed_usd"):assert value==D(expect[k])
                        else:assert value==expect[k],(t,coin,k,value,expect[k])
                    signs.append(got["side"]);states.append(got["status"])
            if {"conflict","unknown"}&set(states):state="unknown"
            elif None in signs:state="insufficient_or_tie"
            elif all(x==signs[0] for x in signs):state="signal"
            else:state="disagree"
            assert ev["status"]==state
            assert ev["side"]==(signs[0] if state=="signal" else None)
            if state=="signal":held.append((t,signs[0]))
        assert Counter(e["status"] for e in events)==book["counts"]
        wanted={x for t,_ in held for x in range(t-60,t+601,60)}
        for venue in ("production","demo"):
            packed=mkt["blocks"][block]
            markets={s:{row[0]:row for row in packed[venue].get(s,[])} for s in (*SYM,*("MARK:"+s for s in SYM))}
            assert all(set(v)<=wanted for v in markets.values())
            if raw and venue=="production":
                observed=defaultdict(dict)
                for h in packed["production_receipts"]:
                    body=gzip.decompress((CACHE/(digest(h["url"].encode())+".gz")).read_bytes())
                    assert digest(body)==h["response_sha256"]
                    v=json.loads(body)["result"]
                    q=parse_qs(urlsplit(h["url"]).query)
                    assert q["symbol"]==[h["symbol"]] and q["resolution"]==["1m"]
                    lo,hi=int(q["start"][0]),int(q["end"][0])
                    for v0 in v:
                        if v0["time"] in wanted and lo<=v0["time"]<=hi:
                            observed[h["symbol"]][v0["time"]]=[v0[k] for k in ("time","open","high","low","close")]+[v0.get("volume") or 0]
                assert all(observed[s]==markets[s] for s in markets)
            if raw and venue=="demo":
                from crosslead_v2 import load
                archive=load(block,json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes()))
                for s,series in markets.items():
                    assert {z:[q[k] for k in ("time","open","high","low","close","volume")] for z in wanted if (q:=archive[s].get(z))}==series
            check_arm(held,book[venue],markets,mkt["products"][venue],D("136.80"),stats)
    assert not windows
    proof={}
    for c in opts["controls"]:
        coin=c["currency"];day=c["day"]
        start=int(datetime.fromisoformat(day+"T07:55:00+00:00").timestamp()*1000);end=start+600000-1
        # 08:20 minus 25 minutes is 07:55; each control covers just the first ten minutes.
        sizes={}
        for key,sort,host in (("asc","asc","history"),("desc","desc","history"),("current","asc","www")):
            sizes[key],rows=pages(c[key],coin,start,end,sort,host,raw,stats)
            if key=="asc":ascending=Counter(signature(q) for q in rows)
            if key=="desc" and raw:assert ascending==Counter(signature(q) for q in rows)
        assert sizes["asc"]==sizes["desc"]==c["archived"] and sizes["current"]==c["www"]
        assert sizes["asc"]>0
        proof[day,coin]=(c["archived"],c["www"])
    assert len(proof)==4 and len(global_ids)<=stats["unique_period_prints"]
    stats["distinct_currency_trade_ids"]=len(global_ids)
    print(dict(stats));print("Historical vs ordinary-host control counts:",sorted(proof.items()))


if __name__=="__main__":
    p=ArgumentParser();p.add_argument("--portable",action="store_true");check(not p.parse_args().portable)

