"""Probe the saved SWAP factor against the configured contract and author window."""
import csv
from datetime import UTC,datetime
from decimal import Decimal as D
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from zipfile import ZipFile

ROOT=Path(__file__).parent
HOUR=3600000
START=1734364800000
STOP=1736956800000
SRC_SHA="7effdb1dcac021e65be8f2fbc6a869d77ed6a6b3870fa439ef80c00b9962e2e8"
RUNTIME_SHA="6c4ad673c8a78e3d31d40ae66908d86423c209fc92d52930c0c6f55853fafcda"
MARKET=Path(os.environ.get("FMZ3828_HOURLY_ARCHIVES","E:/coding/code/.pine-research/round14-pine-supertrend/daily-extra"))
RUNTIME=Path(os.environ.get("FMZ3828_PINE_RUNTIME","E:/coding/code/.pine-research/round12/magnifier-next/sandbox/priced-runtime"))
FIELDS=("time","open","high","low","close","volume")

def h(p):
    return sha256(p.read_bytes()).hexdigest()

def save(fn,j):
    (ROOT/fn).write_text(json.dumps(j,separators=(",",":"),ensure_ascii=False,default=str)+"\n",encoding="utf8",newline="\n")

def dt(t):
    return datetime.fromtimestamp(t/1000,UTC).isoformat()

def candles(pair,quote_volume=False):
    data={}
    proof=[]
    for m in ("2024-11","2024-12","2025-01"):
        p=MARKET/f"{pair}-1h-{m}.zip"
        receipt=p.with_suffix(".zip.CHECKSUM").read_text().split()
        assert h(p)==receipt[0] and receipt[-1].endswith(p.name)
        with ZipFile(p) as z:
            n,=z.namelist()
            for r in csv.reader(z.read(n).decode().splitlines()):
                if r[0].isdigit():
                    assert int(r[0]) not in data
                    data[int(r[0])]=tuple(map(D,[*r[1:5],r[7] if quote_volume else r[5]]))
        proof.append({"file":p.name,"sha256":receipt[0],"url":f"https://data.binance.vision/data/futures/um/monthly/klines/{pair}/1h/{p.name}"})
    assert list(data)==list(range(min(data),max(data)+HOUR,HOUR))
    return data,proof

def source():
    file=ROOT/"source-3828.md"
    assert h(file)==SRC_SHA
    out=re.search(r"(?ms)^\x60{3} pinescript\n(.+?)^\x60{3}",file.read_text(encoding="utf8"))[1]
    out=re.sub(r"(?ms)^/\*backtest\n.*?^\*/\s*","",out)
    assert out.count('request.security("SWAP", timeframe.period, close)')==1
    assert out.count("initial_capital = 10000")==1
    return out

def launch(pair,market,factor,body,warm,fee,margin=None):
    import pine_compat
    to_bar=lambda data:[dict(zip(FIELDS,(t,*map(float,data[t])),strict=True)) for t in range(START-warm*HOUR,STOP,HOUR)]
    chart=to_bar(market)
    other=to_bar(factor)
    s=body.replace("initial_capital = 10000",f"initial_capital = 49999, commission_type=strategy.commission.percent, commission_value={fee}")
    if margin is not None:
        s=s.replace("default_qty_value=200)",f"default_qty_value=200, margin_long={margin}, margin_short={margin})")
    for side in ("long","short"):
        s=s.replace(f"if {side}Signal"+chr(10),f"if {side}Signal and time >= {START}"+chr(10))
    extra='\nplot(btcDom,"External SWAP")\nplot(rsiVal,"RSI")\nplot(longSignal?1:0,"Long action")\nplot(shortSignal?1:0,"Short action")\n'
    kwargs={"chart_symbol":"BINANCE:"+pair,"chart_timeframe":"60",
           "request_bars":{"SWAP:60":other,"$chart":
                {"priceScale":10 if pair=="BTCUSDT" else 100,"minMove":1,"quantityStep":"0.001","minContract":"0.001",
                 "pointValue":1,"currency":"USDT"}}}
    res=pine_compat.run_script(s+extra,chart,**kwargs)
    assert not res["diagnostics"] and not res["strategy"]["diagnostics"]
    return res

def main():
    assert h(RUNTIME/"pine_compat/pine_compat.pyd")==RUNTIME_SHA
    sys.path.insert(0,str(RUNTIME))
    btc,bp=candles("BTCUSDT")
    eth,ep=candles("ETHUSDT")
    print("Terminal BTC",dt(STOP-HOUR),btc[STOP-HOUR],flush=True)
    s=source()
    rows={}
    for pair,market,provenance in (("BTCUSDT",btc,bp),("ETHUSDT",eth,ep)):
        tape={}
        for w,fee in [(0,"0.03"),(300,"0.03"),(350,"0.03"),(360,"0.03"),(500,"0.03"),(700,"0.03"),
                      (350,"0"),(350,"0.01"),(350,"0.05")]:
            run=launch(pair,market,market,s,w,fee)
            v=run["strategy"]
            print(pair,w,fee,"orders",[ (dt(a["time"]),a["id"],a["qty"],a["price"]) for a in v["orders"] ],
                  "closed",sum(a["profit"] for a in v["trades"]),
                  "end",v["position"][-1]["size"] if v["position"] else 0,flush=True)
            tape[f"{w}-{fee}"]=run
        if pair=="ETHUSDT":
            tape["btc-cross-factor"]=launch(pair,market,btc,s,350,"0.03")
        rows[pair]={"archive":provenance,"tape":tape}
    save("r92-3828-pine-swap-probe.json",rows)
if __name__=="__main__":
    main()
