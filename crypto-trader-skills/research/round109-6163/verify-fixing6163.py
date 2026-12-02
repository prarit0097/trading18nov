"""Verify the frozen ETH Sell High fixing from complete issuer spot candles."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

HOSTS = ("api.bybit.com", "api.bybitglobal.com")
MINUTE = 60_000
FAQ = "https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset"
ORDER = "https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/create-order"

def ms(moment):
    return int(moment.timestamp()) * 1000

def decode(raw, symbol, start, end):
    body=json.loads(raw)
    assert body["retCode"]==0 and body["time"]>=end
    result=body["result"]
    assert result["category"]=="spot" and result["symbol"]==symbol
    rows=sorted(result["list"],key=lambda row:int(row[0]))
    assert [int(row[0]) for row in rows]==list(range(start,end,MINUTE))
    for row in rows:
        _, open_, high, low, close, volume, turnover=row
        low, high, open_, close=map(D,(low,high,open_,close))
        assert 0<low<=min(open_,close)<=max(open_,close)<=high and D(volume)>0 and D(turnover)>0
    return rows

def envelope(rows):
    return min(D(x[3]) for x in rows),max(D(x[2]) for x in rows)

def outcome(low,high,strike):
    # Every weighted average of positive-weight samples lies between their extrema.
    if high<strike:
        return "ETH"
    if low>=strike:
        return "USDT"
    return None

def control(path, reference):
    target=json.loads(reference.read_bytes())
    market=target["source_receipts"]["market"]
    files=[]
    for host in HOSTS:
        name=f"july-maturity-spot-{host}.json"
        raw=(path/name).read_bytes()
        assert sha256(raw).hexdigest()==market[name]["sha256"]
        files.append(decode(raw,"BTCUSDT",1783668420000,1783670580000))
    assert files[0]==files[1]
    evidence={}
    for clocks, prior in target["market_branch_checks"].items():
        begin,end=(datetime.fromisoformat("2026-07-10T"+t+"+00:00") for t in clocks.split("-"))
        rows=[r for r in files[0] if ms(begin)<=int(r[0])<ms(end)]
        assert len(rows)==(ms(end)-ms(begin))//MINUTE
        low,high=envelope(rows)
        assert (low,high)==(D(prior["spot"]["low"]),D(prior["spot"]["high"]))
        assert outcome(low,high,D("61000"))=="USDT"
        evidence[clocks]={"rows":len(rows),"low":str(low),"high":str(high)}
    assert outcome(D("1699"),D("1700"),D("1700")) is None
    assert outcome(D("1699"),D("1699.99"),D("1700"))=="ETH"
    assert outcome(D("1700"),D("1701"),D("1700"))=="USDT"
    return evidence

def fetch(host,symbol,start,end,out):
    query=urlencode({"category":"spot","symbol":symbol,"interval":1,"start":start,"end":end-1,"limit":100})
    url=f"https://{host}/v5/market/kline?{query}"
    with urlopen(Request(url,headers={"User-Agent":"Public-spot-candle-verification/1.0"}),timeout=15) as response:
        assert response.status==200
        raw=response.read(300_001)
    assert len(raw)<=300_000
    rows=decode(raw,symbol,start,end)
    filename=f"december-fixing-{host}.json"
    (out/filename).write_bytes(raw)
    return rows,{"url":url,"file":filename,"sha256":sha256(raw).hexdigest(),"rows":len(rows)}

def run(prior_path,out):
    prior=json.loads(prior_path.read_bytes())
    product=prior["product"]
    assert product["productId"]=="164529" and product["duration"]=="8h"
    assert product["baseCoin"]=="ETH" and product["quoteCoin"]=="USDT"
    settlement=datetime.fromtimestamp(int(product["settlementTime"])/1000,UTC)
    stop=settlement.replace(hour=8,minute=0,second=0,microsecond=0)
    start=settlement.replace(second=0,microsecond=0)-timedelta(minutes=30)
    assert (start,stop)==(datetime(2026,12,2,7,29,tzinfo=UTC),datetime(2026,12,2,8,tzinfo=UTC))
    if datetime.now(UTC)<stop:
        raise ValueError(f"The fixing is incomplete until {stop.isoformat()}")
    out.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(2) as workers:
        samples=list(workers.map(lambda host:fetch(host,"ETHUSDT",ms(start),ms(stop),out),HOSTS))
    assert samples[0][0]==samples[1][0]
    wide=samples[0][0]
    nominal=wide[1:]
    strike=D(prior["frozen_quote"]["strike_usdt_per_eth"])
    assert strike==1700
    windows={}
    for name,rows in (("nominal_30_minutes",nominal),("enclosing_31_minutes",wide)):
        low,high=envelope(rows)
        windows[name]={"rows":len(rows),"low":str(low),"high":str(high),"modeled_currency":outcome(low,high,strike)}
    settled=windows["enclosing_31_minutes"]["modeled_currency"]
    assert settled is None or settled==windows["nominal_30_minutes"]["modeled_currency"]
    principal=D(product["minPurchaseBaseAmount"])
    rate=D(prior["frozen_quote"]["apy_e8"])/D(10**8)
    assert principal==D("0.009") and rate==D("9.15384631")
    credit_eth=principal*(1+rate/D(1095))
    credit_usdt=credit_eth*strike
    truth={"ETH":credit_eth,"USDT":credit_usdt}
    expected=truth.get(settled)
    return {
        "id":6163,"product_id":product["productId"],"windows":windows,"inputs":[s[1] for s in samples],
        "prior_sha256":sha256(prior_path.read_bytes()).hexdigest(),
        "modeled_currency":settled,"conditional_payout_at_offered_rate":str(expected) if expected is not None else None,
        "rounding_and_charges":"Arithmetic before venue rounding on an assumed unchanged accepted rate and standard fee terms.",
        "expected_credit_at_utc":datetime.fromtimestamp(int(product["expectReceiveAt"])/1000,UTC).isoformat(),
        "scope":"The market envelope can establish a payout branch for the frozen public quote. Confirmed APY, actual order and credited amount require an attributable account record.",
        "coverage":[[6163,"Pending · spot fixing checked; accepted subscription and credit outstanding",
                      "The public pre-expiry offer has been compared with both closed spot candle windows. The verified branch or unresolved crossing is listed in the report. Actual confirmed APY, settled order and linked funding credit remain unavailable."]],
        "results":[],"references":[FAQ,ORDER,"https://bybit-exchange.github.io/docs/v5/market/kline"]
    }

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference",type=Path)
    parser.add_argument("out",type=Path)
    parser.add_argument("--control",type=Path)
    args=parser.parse_args()
    report=control(args.control,args.reference) if args.control else run(args.reference,args.out)
    args.out.mkdir(parents=True,exist_ok=True)
    name="july-api-control.json" if args.control else "eth-fixing-6163.json"
    (args.out/name).write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(report))
