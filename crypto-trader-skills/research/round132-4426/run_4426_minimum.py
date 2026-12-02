"""Replay the authored order and cancel path against the November 2023 minimums."""

from calendar import timegm
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

repo, quote_dir, source_dir, output_dir = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo / "research/round74-hedge4426"))
import verify_hedge4426 as prior

original, publisher = prior.source(source_dir)
text = (source_dir / "4426.md").read_text(encoding="utf-8").split(chr(96)*3 + " python",1)[1].split(chr(96)*3,1)[0].strip()
assert sha256(text.encode()).hexdigest() == prior.CODE_SHA
for field in ("buyNumber", "sellNumber"):
    old = f"WinRateData[symbol].{field}"
    assert text.count(old) == 1
    text = text.replace(old, f"WinRateData[symbol]['{field}']")
repaired = compile(text, "two-dictionary-counter-repairs", "exec")
settings = {**publisher, "Trade_symbols":"BTC,ETH"}
assert settings["Trade_value"] == 50 and settings["Ice_value"] == settings["Adjust_value"] == 20
assert settings["Interval"] == 5
assets = ("BTC","ETH")
floor = {"BTC":D("100"),"ETH":D("20")}
micro = 1_000_000
start = 1_701_388_800 * micro  # 2023-12-01T00:00:00Z
end = start + 4*3600*micro
def stamp(clock):
    return datetime.fromtimestamp(clock/micro, UTC).isoformat()

manifest = json.loads((quote_dir / "december-tape-receipts.json").read_bytes())
assert manifest == json.loads((repo/"research/round129-4426/december-tape-receipts.json").read_bytes())
tapes = {}
for row in manifest:
    path = quote_dir / row["file"]
    packed = path.read_bytes()
    assert sha256(packed).hexdigest() == row["sample_sha256"]
    tapes[row["symbol"]] = json.loads(packed)
assert set(tapes)==set(assets)
samples = {}
received_ages = Counter()
engine_ages = Counter()
for index,(btc,eth) in enumerate(zip(tapes["BTC"],tapes["ETH"],strict=True),1):
    cut = start + index*5*micro
    assert btc["decision_us"]==eth["decision_us"]==cut
    quotes = {}
    for asset,entry in zip(assets,(btc,eth),strict=True):
        quote = entry["quote"]
        assert quote["symbol"] == asset+"USDT"
        assert int(quote["timestamp"]) <= int(quote["local_timestamp"]) <= cut
        received_ages[asset] = max(received_ages[asset],cut-int(quote["local_timestamp"]))
        engine_ages[asset] = max(engine_ages[asset],cut-int(quote["timestamp"]))
        assert D(0) < D(quote["bid_price"]) <= D(quote["ask_price"])
        quotes[asset] = {"symbol":quote["symbol"],"bidPrice":quote["bid_price"],"askPrice":quote["ask_price"]}
    samples[cut] = quotes
assert len(samples)==2880 and max(samples)==end

def exact_decimal(divisor):
    for factor in (2,5):
        while divisor % factor == 0:
            divisor //= factor
    return divisor == 1

# This bound is independent of the exact lot grid at the replay date.

class End(Exception):
    pass

class Replay(prior.Runtime):
    def __init__(self, program, places=3):
        super().__init__(program, settings, alias=True)
        self.step = D(1).scaleb(-places)
        self.clock = start
        self.now = self.clock/micro
        self.polls = 0
        self.amounts = Counter()
        self.rejected = Counter()
        self.accepted = []
        self.orders = []
        self.submitted_eth = set()
        self.cancels = []
        self.balance_reads = 0
        self.suppress = Counter()
        self.scope.update({
            "GetCommand":lambda:None, "SetErrorFilter":lambda _:None, "json":json,
            "_D":lambda:datetime.fromtimestamp(self.now, UTC).strftime("%Y-%m-%d %H:%M:%S"),
            "Log":self.log,"LogStatus":lambda _:None,"LogProfit":lambda *_:None,"Sleep":self.sleep,
        })
        ex = self.scope["exchange"]
        ex.GetAccount = self.account
        ex.GetPosition = lambda:[]
        ex.GetRawJSON = lambda:"[]"
        ex.Buy = lambda *x:self.order("buy",*x)
        ex.Sell = lambda *x:self.order("sell",*x)
        ex.CancelOrder = self.cancel

    def allowed_import(self,name,*args,**kwargs):
        if name=="time":
            return SimpleNamespace(time=lambda:self.now,mktime=timegm,strptime=time.strptime)
        if name=="_strptime":
            return __import__(name,*args,**kwargs)
        return super().allowed_import(name,*args,**kwargs)

    def account(self):
        self.balance_reads += 1
        return {"Info":{"assets":[], "positions":[], "totalInitialMargin":"0","totalMaintMargin":"0",
                        "totalMarginBalance":"1000","totalWalletBalance":"1000","totalUnrealizedProfit":"0"}}

    def log(self,*values):
        if len(values)>=2 and values[0] in assets and "冰山委托" in str(values[1]):
            self.suppress[values[0]] += 1

    def archive_get(self,url):
        if url.endswith("/exchangeInfo"):
            catalog = {"symbols":[{"baseAsset":a,"filters":[{"tickSize":"0.01"},
                        {"minQty":str(self.step),"stepSize":str(self.step)}]} for a in assets]}
            return SimpleNamespace(json=lambda:catalog)
        assert url.endswith("/ticker/bookTicker") and self.clock in samples
        assert self.clock == start + (self.polls+1)*5*micro
        self.polls += 1
        return SimpleNamespace(json=lambda:list(samples[self.clock].values()))

    def sleep(self,ms):
        assert ms==5000
        if self.clock == end:
            raise End
        self.clock += ms*1000
        self.now = self.clock/micro

    def order(self,side,price,qty,asset):
        p,q = D(str(price)),D(str(qty))
        assert q >= self.step and q % self.step == 0
        spend = p*q
        assert 0 < spend <= 20
        order = {"asset":asset,"side":side,"price":str(p),"qty":str(q),"quote":str(spend),
                 "minimum":str(floor[asset]),"time":stamp(self.clock)}
        self.orders.append(order)
        if asset=="ETH":
            self.submitted_eth.add(p)
        self.amounts[asset] = max(self.amounts[asset],spend)
        if spend < floor[asset]:
            self.rejected[asset] += 1
            return None
        self.accepted.append(order)
        return len(self.accepted)

    def cancel(self,order_id):
        assert order_id==len(self.accepted)
        self.cancels.append(order_id)
        return True

    def execute(self):
        completed=False
        self.init()
        self.clock += 5*micro
        self.now = self.clock/micro
        try:
            self.call("main")
        except End:
            completed=True
        except AttributeError as err:
            if "'dict' object has no attribute" not in str(err):
                raise
            return {"completed":False,"error":str(err),"polls":self.polls,"prior_rejected":dict(self.rejected),
                    "last_order":self.orders[-1]}
        assert completed and self.polls==len(samples) and self.clock==end
        assert self.balance_reads>=self.polls and not self.accepted and not self.cancels
        assert all(self.scope["assets"][a]["amount"]==0 for a in assets)
        return {"completed":True, "polls":self.polls,"rejected_at_venue_floor":dict(self.rejected),
                "blocked_at_author_size_guard":dict(self.suppress),
                "max_submitted_notional":{a:str(v) for a,v in self.amounts.items()},
                "unique_eth_limit_levels":len(self.submitted_eth),
                "all_eth_equal_minimum_ratios_nonterminating":all(not exact_decimal((Fraction(20)/Fraction(p)).denominator) for p in self.submitted_eth),
                "first_orders":self.orders[:2], "last_order":self.orders[-1] if self.orders else None}

unchanged = Replay(original).execute()
assert not unchanged["completed"] and sum(unchanged["prior_rejected"].values()) == 1
sensitivity={str(places):Replay(repaired,places).execute() for places in range(9)}
assert all(r["all_eth_equal_minimum_ratios_nonterminating"] for r in sensitivity.values())
stated = sensitivity["3"]
assert stated["rejected_at_venue_floor"]=={"ETH":1736}
assert stated["blocked_at_author_size_guard"]=={"BTC":1730}

def check_threshold_control(price):
    fixture = Replay(repaired)
    fixture.init()
    values = fixture.scope["assets"]
    values["ETH"]["ask_price"] = price
    values["USDT"]["update_time"] = fixture.clock//1000
    order_id = fixture.call("trade","ETH","buy",20)
    return {"price":price,"returned_order_id":order_id,"request":fixture.orders[0],"cancel_count":len(fixture.cancels)}
below = check_threshold_control(2000.01)
equal = check_threshold_control(2000.00)
assert below["returned_order_id"] is None and below["cancel_count"]==0
assert equal["returned_order_id"]==equal["cancel_count"]==1
report={"id":4426, "source_sha256":prior.CODE_SHA, "unchanged_source":unchanged,
        "window":{"first_poll_utc":stamp(min(samples)),"last_poll_utc":stamp(end)},
        "source_settings":{k:settings[k] for k in ("Trade_symbols","Trade_value","Ice_value","Adjust_value","Interval")},
        "quotes":manifest, "max_receive_age_us":dict(received_ages),"max_exchange_age_us":dict(engine_ages),
        "eth_unique_submitted_levels_in_nonterminating_proof":sensitivity["8"]["unique_eth_limit_levels"],
        "venue_minimum_notional_usdt":{a:str(v) for a,v in floor.items()},
        "lot_precision_sensitivity":sensitivity, "positive_and_negative_synthetic_controls":[equal,below]}
p=output_dir/"replay.json"
p.write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
print(sha256(p.read_bytes()).hexdigest(), unchanged, stated, dict(received_ages), dict(engine_ages),flush=True)
