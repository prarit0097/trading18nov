"""Stage same-day historical books, trades and official Binance completed candles."""
from datetime import datetime,UTC
from decimal import Decimal as D
from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile
import csv,gzip,io,json,re

ROOT=Path(__file__).resolve().parent
DAY=1554076800000000
STOP=DAY+6*3_600_000_000
WARM=120
DEPS={
 "fmz3854-source.js":"acbcafe09bcb8b5a39ade8440a5fc6fcc3c01edcf7080f482e523f63bc6e428c",
 "framework-source.js":"e1662fb81837ead2d420b6a43ce80e6f271f63d5ab3b0af83cc611ba9773233f",
 "plot-source.js":"f4fdbe70eb627f5cca89ff01c13f737bc72622b6e191f4b1b9503cc115cca71a",
}


def sha(p):
    with p.open("rb") as f:
        return file_digest(f,"sha256").hexdigest()


def candles(file):
    with ZipFile(ROOT/file) as z:
        with z.open(z.namelist()[0]) as f:
            return list(csv.reader(io.TextIOWrapper(f)))


def series():
    raw=candles("candles-20190331.zip")[-WARM:]+candles("candles-20190401.zip")[:360]
    start=DAY//1000-WARM*60_000
    assert [int(r[0]) for r in raw]==list(range(start,start+len(raw)*60_000,60_000))
    assert all(int(r[6])-int(r[0])==59_999 for r in raw)
    return [{"Time":int(r[0]),"Open":float(r[1]),"High":float(r[2]),"Low":float(r[3]),
             "Close":float(r[4]),"Volume":float(r[5])} for r in raw]


def books():
    p=ROOT/"tardis-l25.csv.gz"
    result=[]
    with gzip.open(p,"rt",newline="") as f:
        for r in csv.DictReader(f):
            t,u=int(r["timestamp"]),int(r["local_timestamp"])
            if u>STOP:
                break
            assert t<=u and (not result or u>=result[-1][0])
            assert r["symbol"]=="BTCUSDT" and r["exchange"]=="binance"
            def side(label):
                return [[float(r[f"{label}[{i}].price"]),float(r[f"{label}[{i}].amount"])]
                        for i in range(25) if r[f"{label}[{i}].price"]]
            ask,bid=side("asks"),side("bids")
            if not ask or not bid:
                continue
            assert ask[0][0]>=bid[0][0]
            result.append([u,t,ask,bid])
    assert result and result[0][0] < DAY+3_000_000
    return result


def trades():
    p=ROOT/"tardis-trades.csv.gz"
    result=[]
    with gzip.open(p,"rt",newline="") as f:
        for r in csv.DictReader(f):
            t,u=int(r["timestamp"]),int(r["local_timestamp"])
            if u>STOP:
                break
            assert t<=u and (not result or u>=result[-1][0])
            assert r["symbol"]=="BTCUSDT" and r["exchange"]=="binance"
            result.append([u,t,int(r["id"]),r["side"],float(r["price"]),float(r["amount"])])
    return result


def publisher_defaults():
    published={}
    for doc,web in (("fmz3854","47144"),("framework","30861"),("plot","27293")):
        src=ROOT/(doc+"-source.js")
        assert sha(src)==DEPS[src.name]
        p=src.read_text(encoding="utf8")
        html=(ROOT/(web+".html")).read_text(encoding="utf8")
        parts=re.findall(r'\.enqueue\(("(?:\\.|[^"\\])*")\)',html,re.S)
        data=json.JSONDecoder().raw_decode("".join(json.loads(s) for s in parts).lstrip())[0]
        match=[x for x in data if isinstance(x,str) and x.strip()==p.strip()]
        assert len(match)==1
        if doc=="plot":
            continue
        key="ma60" if doc=="fmz3854" else "OpMode"
        params=next(json.loads(x) for x in data if isinstance(x,str) and x.startswith('[["'+key+'"'))
        for k,_,_,value in params:
            published[k.split("@",1)[0]]=0 if k=="OpMode" else value
    assert published=={"ma60":60,"ma10":10,"ma5":5,"OpMode":0,"MaxSpace":.5,"SlidePrice":.1,
                       "MaxAmount":.8,"RetryDelay":500,"Interval":500,"_minStock":.01}
    return published


def main():
    market=json.loads((ROOT/"market-sources.json").read_bytes())
    for name,value in market.items():
        assert value["sha256"]==sha(ROOT/name)
    defs=publisher_defaults()
    out={"bar_ms":60_000,"market_start_us":DAY,"scope_end_us":STOP,"market_provenance":market,
         "std_defs":defs,"publisher_program_digests":DEPS}
    out["cap_btc_cash_fixture"]={"base_btc":0,"quote_usdt":10000,"order_latency_us":250_000,"fee":.001}
    out["candles"]=series()
    out["l25"]=books()
    out["trades"]=trades()
    (ROOT/"offline-market3854.json").write_text(json.dumps(out,separators=(",",":"))+"\n",encoding="utf8")
    print("Records/Book/Trades",[len(out[k]) for k in ("candles","l25","trades")],flush=True)


if __name__=="__main__":
    main()
