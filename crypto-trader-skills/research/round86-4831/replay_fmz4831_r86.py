"""Run the archived fused Pine strategy on the publisher-clocked Binance data."""
from collections import Counter
from datetime import datetime, UTC
import json
import os
from pathlib import Path
import re
import sys
from verify_fmz4831_prints_r86 import ROOT, HOUR, MINUTE, START, STOP, aggregate, get_bars, sha

ARCHIVE_DOC = Path(os.environ.get("FMZ4831_ARCHIVED_SOURCE","E:/coding/code/.pine-research/round37/candidates/4831.md"))
RUNTIME = Path(os.environ.get("FMZ4831_PINE_RUNTIME","E:/coding/code/.pine-research/round12/magnifier-next/sandbox/priced-runtime"))
DOC_HASH = "aea6cbe32ca87c86604b0831b8689898aa726b120d9ff1e7b302a10df6b61340"
RUNTIME_HASH = "6c4ad673c8a78e3d31d40ae66908d86423c209fc92d52930c0c6f55853fafcda"
assert sha(RUNTIME/"pine_compat/pine_compat.pyd")==RUNTIME_HASH
sys.dont_write_bytecode=True
sys.path.insert(0,str(RUNTIME))
import pine_compat


def fmt(t):
    return datetime.fromtimestamp(t/1000,UTC).isoformat()


def source(margin,commission,magnifier):
    assert sha(ARCHIVE_DOC)==DOC_HASH
    f=chr(96)*3
    raw=re.search(r"(?ms)^"+f+r" pinescript[^\n]*\n(.*?)^"+f,ARCHIVE_DOC.read_text("utf8"))[1]
    body=re.sub(r"(?ms)^/\*backtest\n.*?^\*/\n*", "",raw)
    prefix, tail=body.split("//@version=6")
    declare,rest=tail.lstrip().split("\n",1)
    assert declare=='strategy("ThinkTech AI Signals", overlay=true, initial_capital=100000, default_qty_type=strategy.percent_of_equity, default_qty_value=100)'
    assert prefix.count("strategy.entry(")==2 and rest.count("strategy.entry(")==4
    decl=declare.replace("initial_capital=100000","initial_capital=50000")[:-1]
    if magnifier:
        decl+=", use_bar_magnifier=true"
    decl+=f", margin_long={margin}, margin_short={margin}, commission_type=strategy.commission.percent, commission_value={commission})"
    return "//@version=6\n"+decl+"\n"+prefix.rstrip()+"\n"+rest


def inputs(market):
    hours,mins,receipts={},{},[]
    for month in ("2024-12","2025-01","2025-02","2025-03"):
        for interval, target in (("1h",hours),("1m",mins)):
            chart,path=get_bars(market,month,interval)
            target.update({t:x for t,x in chart.items() if START<=t<STOP})
            receipts.append({"filename":path.name,"sha256":sha(path),"url":f"https://data.binance.vision/data/futures/um/monthly/klines/{market}/{interval}/"+path.name})
    indices=list(range(START,STOP,HOUR))
    assert sorted(hours)==indices and sorted(mins)==list(range(START,STOP,MINUTE))
    rebuilt={t:aggregate([mins[m] for m in range(t,t+HOUR,MINUTE)]) for t in indices}
    return hours,mins,rebuilt,receipts


def objs(st,p,shift):
    return dict(zip(("time","open","high","low","close","volume"),[st+shift,*map(float,p)],strict=True))


def run(market,case,hours,mins,rebuilt):
    name,calendar,cap,rate,data=case
    magnifier=data != "published_1h"
    shift=calendar*HOUR
    chosen=hours if data=="published_1h" else rebuilt
    chart=[objs(t,rows,shift) for t,rows in chosen.items()]
    options={
        "chart_symbol":"BINANCE:"+market,"chart_timeframe":"60",
        "request_bars":{"$chart":{"minMove":1,"priceScale":10 if market=="BTCUSDT" else 100,
                                  "quantityStep":"0.001","minContract":"0.001","pointValue":1,"currency":"USDT"}},
    }
    if magnifier:
        options["magnifier_bars"]={"schemaVersion":1,"chartBars":[{"chartBarIndex":i,"bars":[objs(m,mins[m],shift)
              for m in range(t,t+HOUR,MINUTE)]} for i,t in enumerate(chosen)]}
    script=source(cap,rate,magnifier)
    digest=__import__("hashlib").sha256(script.encode()).hexdigest()
    raw=pine_compat.run_script(script,chart,**options)
    assert not raw["diagnostics"] and not raw["strategy"]["diagnostics"],raw["diagnostics"]
    book=raw["strategy"]
    for entry in book["orders"]:
        entry["time"]-=shift
    for t in book["trades"]:
        t["entryTime"]-=shift
        t["exitTime"]-=shift
    result={"name":name,"calendar_offset_h":calendar,"margin_percent":cap,"fee_percent_each_fill":rate,
            "data":data,"source_sha256":digest,"bar_count":len(chart),"outputs":book}
    stats=Counter(k["id"] for k in book["orders"])
    print(market,name,"orders",len(book["orders"]),"trades",len(book["trades"]),"funded-excl",sum(p["profit"] for p in book["trades"]),
          "last",book["position"][-1],"Margin",stats["Margin Call"],flush=True)
    print(" last orders:",[(fmt(x["time"]),x["id"],x["price"],x["qty"]) for x in book["orders"][-5:]],flush=True)
    return result


def main():
    cases=(
        ("hourly-local-basis",8,10,"0.05","published_1h"),
        ("hourly-utc-session",0,10,"0.05","published_1h"),
        ("minute-local-basis",8,10,"0.05","rebuilt_1m"),
        ("hourly-local-fee03",8,10,"0.03","published_1h"),
        ("hourly-local-no-margin-control",8,0,"0.05","published_1h"),
    )
    r={}
    for m in ("ETHUSDT","BTCUSDT"):
        h,n,b,man=inputs(m)
        r[m]={"sources":man,"runs":[run(m,c,h,n,b) for c in cases]}
        (ROOT/"fmz4831-r86-replay.json").write_text(json.dumps(r,separators=(",",":"))+"\n",encoding="utf8",newline="\n")

if __name__=="__main__":
    main()
