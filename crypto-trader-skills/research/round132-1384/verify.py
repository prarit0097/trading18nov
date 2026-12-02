from argparse import ArgumentParser
from bisect import bisect_right
from csv import reader
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
import gzip
import json
import re

from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parent
START=1691136000000
END=START+120_000
SYMBOLS=("BTCFDUSD","ETHFDUSD")
DOC_DIGEST="b53c9680909c6640b0af00566160eec148e90d8a25b285b33d0b8ea506bbcf13"
PUBLISHER="https://www.fmz.com/strategy/324178"
BINANCE_LAUNCH="https://www.binance.com/en/support/announcement/detail/0e4155610e6f4e8bbaaa332545dc43a2"
PRECISION_DOC="https://fmz-docs.readthedocs.io/en/latest/code_Instruction/Extent%20API.html#id10"
BINANCE_FMZ="https://www.fmz.com/syntax-guide/exchanges/cex/binance"
AUTH_DOCS=(
("www.fmz.com/strategy/324178","f59d41e4269a1f52c9c288b901f11e38346d886b423de5ffbffed8b76f380bdf"),
("www.fmz.com/bbs-topic/9091","ff8d12a14fb5a71ce7ff3f897c7484ff9dd63ecc7d5f3962224f19f67f6d0bfe"),
("www.binance.com/en/trade/BTC_FDUSD","4bb3655d75945ddf720996627474256b0a1efadd5808a764bd78e4a7aeea8165"),
("www.binance.com/en/trade/ETH_FDUSD","32ddb2173d339bf9b19af77f4ac939f5dd49f1d166861c51d7cc66897288e333"),
("www.binance.com/api/v3/exchangeInfo","a300b0db19113e1a32f4d003b365d934754dbdfd78b85153504a2190812acea0"),
)
HASHES={
    "BTCFDUSD-trades-2023-08-04.zip":"d4b3a5cf710e6b282e2eaa39e08503fd011bf28a5909a1e5485ecaa8bb61cc94",
    "BTCFDUSD-aggTrades-2023-08-04.zip":"dd62f64b377811ecfc7520e1063a27ff5957c36f108f1b5aea1aeb65ed3db31b",
    "ETHFDUSD-trades-2023-08-04.zip":"f0da39ffaf095d083315039560ecaa443c75cd9da3d73c29c1bf8579748b6d9f",
    "ETHFDUSD-aggTrades-2023-08-04.zip":"847c2a186f5458d42f51caadceb2e9c730a7847e291f59e14a4e2266bb8644b9",
}
def clock(ms):
    return datetime.fromtimestamp(ms/1000,UTC).isoformat(timespec="milliseconds")
def digest(body):
    return sha256(body).hexdigest()
def normalize(s):
    return "\n".join(line.rstrip() for line in s.splitlines()).strip()
def read_zip(name, receipts):
    root_name=ROOT/name
    sidecar, label=root_name.with_name(name+".CHECKSUM").read_text(encoding="ascii").split()
    assert sidecar==HASHES[name]==digest(root_name.read_bytes())
    assert label==name
    assert receipts[name]["sha256"]==sidecar
    with ZipFile(root_name) as archive:
        assert len(archive.namelist())==1
        with archive.open(archive.namelist()[0]) as zipped:
            return list(reader(TextIOWrapper(zipped,encoding="ascii")))
def reconcile(symbol, receipts, tick, min_qty):
    symbols=[f"{symbol}-{kind}-2023-08-04.zip" for kind in ("trades","aggTrades")]
    raw,aggregates=[read_zip(source,receipts) for source in symbols]
    assert all(int(row[0])==i for i,row in enumerate(raw))
    assert all(int(r[4])<=int(s[4]) for r,s in zip(raw,raw[1:]))
    assert int(raw[0][4])==START
    assert all(D(tr[1])%tick==0 and D(tr[2])%min_qty==0 and D(tr[2])>0 for tr in raw)
    start=0
    for i,g in enumerate(aggregates):
        aid,price,total,low,high,millis,buy_side,flag=g
        assert aid==str(i) and int(low)==start and int(high)>=start
        items=raw[start:int(high)+1]
        assert all(t[1]==price and t[4]==millis and t[5]==buy_side and t[6]==flag for t in items)
        assert sum(D(t[2]) for t in items)==D(total)
        start=int(high)+1
    assert start==len(raw)
    assert all(D(t[1])>D(200) for t in raw)
    return raw,aggregates,symbols

class ListingHost:
    def __init__(self,symbol,rows,release_delay):
        self.symbol=symbol
        self.rows=rows
        self.release_delay=release_delay
        self.released_at=[int(t[4])+release_delay for t in rows]
        self.now=START-60
        self.calls=[]
        self.polls=[]
        self.ledger={"base":D(0),"quote":D(200),"fees":D(0)}
        self.precision=None
    def GetAccount(self):
        return {"Balance":float(self.ledger["quote"]),"Stocks":float(self.ledger["base"])}
    def GetCurrency(self):
        return self.symbol[:-5]+"_FDUSD"
    def GetTicker(self):
        ix=bisect_right(self.released_at,self.now)-1
        row=self.rows[ix] if ix>=0 else None
        if row:
            t,p=int(row[4]),D(row[1])
            assert t<=self.released_at[ix]<=self.now
            self.polls.append({"utc":clock(self.now),"trade_id":int(row[0]),"trade_utc":clock(t),
                               "released_utc":clock(self.released_at[ix]),"last":str(p)})
            return {"Last":float(p)}
        self.polls.append({"utc":clock(self.now),"trade_id":None})
        return None
    def SetPrecision(self,price,amount):
        assert self.precision is None and (price,amount)==(1,0)
        self.precision=amount
    def Buy(self,price,amount):
        return self.record("buy","quote FDUSD",price,amount)
    def Sell(self,price,amount):
        return self.record("sell","base",price,amount)
    def record(self,action,unit,price,amount):
        assert self.precision==0 and price==-1 and float(amount)>0
        truncated=int(amount)
        assert truncated==0, "Any nonzero order requires different market evidence."
        self.calls.append({"utc":clock(self.now),"side":action,"amount_unit":unit,"market_price_sentinel":price,
                           "authored_amount":repr(amount),"adapter_amount":truncated,"admitted":False,
                           "return_to_script":None})
        return None
    def sleep(self,ms):
        assert ms in (20,30,15000)
        self.now+=ms
        if self.now>=END:
            raise RuntimeError("source did not return after the scheduled listing")

def historical_run(code,symbol,rows,lag):
    fresh=ListingHost(symbol,rows,lag)
    env={"exchange":fresh,"Sleep":fresh.sleep,"Log":lambda *args:None,"XX":200}
    exec(code,env)
    assert env["main"]() is None
    assert [r["side"] for r in fresh.calls]==["buy"]*5+["sell"]
    first=next(r for r in fresh.polls if r["trade_id"] is not None)
    last=fresh.polls[-1]
    assert first["trade_id"]==0
    assert all(r["utc"]==first["utc"] for r in fresh.calls[:5])
    first_amount=D(200)/D(first["last"])
    expected=[first_amount/D(denom) for denom in (1,2,4,8,16,3)]
    for actual,target in zip(fresh.calls,expected,strict=True):
        assert abs(D(actual["authored_amount"])-target)<D("1e-15")
    assert D(last["last"])>D(first["last"])
    assert datetime.fromisoformat(last["utc"])-datetime.fromisoformat(first["utc"])>=timedelta(seconds=15)
    assert fresh.ledger=={"base":D(0),"quote":D(200),"fees":D(0)}
    return {"delayed_print_release_ms":lag,"returned":True,"first_opening_print":first,
            "terminal_higher_print":last,"order_calls":fresh.calls,"ticker_polls":fresh.polls,
            "orders_admitted":0,"fills":0,"ending_base":0,"ending_quote":200,"fees":0}

parser=ArgumentParser()
parser.add_argument("--control", type=Path, required=True,help="Previously published round110-1384/verify_listing1384_quantity.py")
args=parser.parse_args()
source=(ROOT/"1384.md").read_bytes()
assert digest(source)==DOC_DIGEST
decode=source.decode("utf-8").replace("\r\n","\n")
assert re.search(r"^\|XX\|200\|",decode,re.M)
body=re.search(r"\x60\x60\x60 python\n([\s\S]+?)\x60\x60\x60",decode)[1]
compiled=compile(body,"pinned #1384","exec")
source_sha=digest(body.encode())
assert source_sha=="28f948c182d18f238e54ac794af7e6131a0a5f5157b03553dacae3f1335daa8a"
docs=json.loads((ROOT/"1384-archive-bodies.json").read_bytes())
verified={}
for name,expected in AUTH_DOCS:
    record=docs[name]
    binary=(ROOT/record["file"]).read_bytes()
    assert record["sha256"]==expected==digest(binary)
    verified[name]=gzip.decompress(binary) if binary[:2]==b"\x1f\x8b" else binary
author=BeautifulSoup(verified["www.fmz.com/strategy/324178"],"html.parser")
assert any(normalize(x.get_text())==normalize(body) for x in author.select("pre"))
developer=BeautifulSoup(verified["www.fmz.com/bbs-topic/9091"],"html.parser").get_text(" ",strip=True)
assert "null will be returned if the order is unsuccessful" in developer
assert "want to place a buy order at the market price" in developer and "buy 0.5BTC of ETH" in developer
market_rows={row["symbol"]:row for row in json.loads(verified["www.binance.com/api/v3/exchangeInfo"])["symbols"] if row["symbol"] in SYMBOLS}
market_evidence={}
receipts=json.loads((ROOT/"1384-capture-receipts.json").read_bytes())
for symbol in SYMBOLS:
    binance_page="www.binance.com/en/trade/"+symbol[:-5]+"_FDUSD"
    soup=BeautifulSoup(verified[binance_page],"html.parser")
    same_day=json.loads(soup.select_one("#__APP_DATA").get_text())["pageData"]["redux"]["products"]["productMap"][symbol]
    assert same_day["tradingStatus"]=="TRADING"
    assert same_day["quoteAsset"]=="FDUSD"
    rules={rule["filterType"]:rule for rule in market_rows[symbol]["filters"]}
    assert market_rows[symbol]["quoteOrderQtyMarketAllowed"] and "MARKET" in market_rows[symbol]["orderTypes"]
    assert rules["NOTIONAL"]["applyMinToMarket"] and D(rules["NOTIONAL"]["minNotional"])==D(5)
    assert D(same_day["minQty"])==D(rules["LOT_SIZE"]["minQty"])
    assert D(same_day["tickSize"])==D(rules["PRICE_FILTER"]["tickSize"])
    rows,aggs,files=reconcile(symbol,receipts,D(same_day["tickSize"]),D(same_day["minQty"]))
    assert D(rows[0][1])==D(same_day["open"])
    runs=[historical_run(compiled,symbol,rows,lag) for lag in (0,250)]
    market_evidence[symbol]={
        "issuer_first_trade":{"id":int(rows[0][0]),"utc":clock(int(rows[0][4])),"price":rows[0][1]},
        "lowest_trade_price_in_full_listing_day":str(min(D(t[1]) for t in rows)),
        "fully_reconciled_trades":len(rows),"fully_reconciled_aggregates":len(aggs),
        "trade_sources":{file:receipts[file] for file in files},
        "same_day_issuer_page":{"receipt":docs[binance_page],"base_minimum_qty":same_day["minQty"],"price_tick":same_day["tickSize"],"price_open":same_day["open"]},
        "october_issuer_filter":{"min_notional_for_market_fdusd":rules["NOTIONAL"]["minNotional"],"quote_order_qty_allowed":True},
        "ledger":{"opening_fdusd":200,"opening_base":0,"closing_fdusd":200,"closing_base":0,"fees":0},
        "historical_runs":runs,
    }
assert all(m["historical_runs"][0]["terminal_higher_print"]["utc"].startswith("2023-08-04T08:00:15") for m in market_evidence.values())

spec=spec_from_file_location("prior_control",args.control)
control=module_from_spec(spec)
spec.loader.exec_module(control)
control.BASE=ROOT
witness=control.source_completion_witness()
assert witness["end_base"]==0 and sum(c["mock_base_fill"] for c in witness["calls"] if c["side"]=="buy")==579

rows=[]
for symbol in SYMBOLS:
    zeros={k:0 for k in ("trades","unsettled","gross_wins","fee_wins","net_wins","gross","fees","after_fees",
                         "execution","funding","net","gross_dd","fee_dd","net_dd","net_dd_pct",
                         "realized_gross","realized_after_fees","realized_net")}
    rows.append({
        "id":1384,"period":"2023-08-04 08:00–08:00:16 UTC","group":"FMZ source replay / Binance listing",
        "market":symbol[:-5]+"/FDUSD","exit":"Source returned after a zero-size sell request","quote_currency":"FDUSD",
        "archive_interval":"Native spot trades","order_family":"Five market buys and one market sell","interval":"Trade event / 20 ms and 30 ms polls","repairs":[],**zeros,
    })
result={
    "id":1384,"round":132,"source":PUBLISHER,"document_sha256":DOC_DIGEST,"python_sha256":source_sha,
    "coverage":[[1384,"Tested · BTC and ETH FDUSD opens, zero admitted orders",
                 "The unchanged source finished both August 2023 spot launches at the published default. All five buys and one sell truncated to zero under the documented live precision rule on both trade-release clocks. No position was opened and no win rate applies. The author's DAR result remains unverified."]],
    "results":rows,"markets":market_evidence,"prior_positive_completion_control":witness,
    "issuer_launch_notice":BINANCE_LAUNCH,"archived_references":{name:docs[name] for name,_ in AUTH_DOCS},
    "fmz_documentation":{"current_precision":"https://www.fmz.com/syntax-guide/fun/exchange/exchange.setprecision",
                         "historical_truncation":"https://www.fmz.com/digest-topic/4138",
                         "legacy_precision":PRECISION_DOC,"binance_spot_market_adapter":BINANCE_FMZ},
    "scope":"Explicit alternate Binance spot launch configuration BTC_FDUSD or ETH_FDUSD and the default XX=200 with 200 FDUSD and no starter inventory. Ticker.Last is the last native issuer trade released within the model. Source receives null before the first release and on every failed zero-size request, under documented live API behavior. Both the zero-delay event-time and fixed 250 ms release clocks return; no exact FMZ response latency or 2023 docker was recovered. This is a completed modeled no-admission trial under the public live API contract; native FMZ backtests use different precision. No venue or account calls are made. The original DAR orders, fills and claimed loss remain unverified.",
}
out=(json.dumps(result,default=str,indent=2,ensure_ascii=False)+"\n").encode()
(ROOT/"round132-1384-fdusd-launch-replay.json").write_bytes(out)
print(digest(out))
for symbol, market in market_evidence.items():
    for r in market["historical_runs"]:
        print(symbol,r["delayed_print_release_ms"],r["first_opening_print"],r["terminal_higher_print"],len(r["order_calls"]),r["orders_admitted"])

