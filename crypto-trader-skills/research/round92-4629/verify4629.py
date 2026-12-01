from argparse import ArgumentParser
import ast
from bisect import bisect_right
import builtins
from collections import Counter
import csv
from datetime import UTC,datetime
from decimal import Decimal as D, ROUND_DOWN
import hashlib
import io
import json
import math
from pathlib import Path
import re
from types import SimpleNamespace
from urllib.parse import parse_qs

HERE=Path(__file__).resolve().parent
PROJECT=HERE.parent.parent
SOURCE_SHA="68054f6cd423202ba1912c49a4c5626c734f2d9327eaab8e6841e66244e62bd6"
CODE_SHA="eb429c868590b130a968bfde09e3b32552a9f9405a64b48ea7d2c97031e53484"
MANIFEST_SHA="7dd2ca206d65efa478bdd99d0a5f98181f96c1a27a9d43e86363aea2a3c44ad9"
FIVE_SEC=5_000_000
START=1635724800000000
STOP=START+960_000_000
SOURCE="https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E6%8C%87%E6%95%B0%E5%AF%B9%E5%86%B2%E4%BF%AE%E7%BD%97%E5%9C%BA-001.md"
REPORT="fmz-native-round92-4629-equity-and-order-gates.json"


def digest(b):
    return hashlib.sha256(b).hexdigest()


def utc(us):
    return datetime.fromtimestamp(us/1_000_000,UTC).isoformat()


def truncate(n,places=2):
    return float(D(str(n)).quantize(D(1).scaleb(-places),rounding=ROUND_DOWN))


def read_source(p):
    b=p.read_bytes()
    assert digest(b)==SOURCE_SHA
    s=b.decode("utf-8")
    code=re.search(r"\x60{3} python\s+([\s\S]+?)\n\x60{3}",s)[1].strip()
    assert digest(code.encode())==CODE_SHA
    data=re.findall(r"^\|([A-Za-z]+)\|([^|]+)\|[^|]+\|$",s,re.M)
    arguments={k:v if k=="TradeSymbols" else v.lower()=="true" if v.lower() in ("true","false") else int(v)
               for k,v in data if k!="Argument"}
    tree=ast.parse(code)
    functions={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    imp=[a.name for n in ast.walk(tree) if isinstance(n,ast.Import) for a in n.names]
    assert "json" not in imp and not any(isinstance(n,ast.ImportFrom) for n in ast.walk(tree))
    stop=functions["StopLoss"]
    assert sum(isinstance(n,ast.Pass) for n in ast.walk(stop))==2
    stop_calls={ast.unparse(n.func) for n in ast.walk(stop) if isinstance(n,ast.Call)}
    assert stop_calls=={"Log","UpdateAccount","UpdateTick","Sleep","exit"}
    main=[ast.unparse(n) for n in functions["main"].body[-1].body]
    assert main.index("UpdateTick()")<main.index("StopLoss()")<main.index("Process()")
    return compile(tree,"pinned FMZ #4629","exec"),arguments


class Reader:
    def __init__(self,folder,symbols):
        manifest=(folder/"archive-quotes-manifest.json").read_bytes()
        assert digest(manifest)==MANIFEST_SHA
        self.manifest=json.loads(manifest)
        assert set(self.manifest)==set(symbols)
        self.rows={}
        self.times={}
        for symbol,receipt in self.manifest.items():
            b=(folder/f"{symbol}.csv").read_bytes()
            assert digest(b)==receipt["bounded_slice_sha256"]
            tape=list(csv.DictReader(io.StringIO(b.decode("utf-8"))))
            times=[int(r["local_timestamp"]) for r in tape]
            assert len(tape)==receipt["rows"] and times==sorted(times)
            assert all(D(row["ask_price"])>D(row["bid_price"])>0 for row in tape)
            self.rows[symbol]=tape
            self.times[symbol]=times

    def snapshot(self,now):
        read={}
        for symbol,rows in self.rows.items():
            i=bisect_right(self.times[symbol],now)-1
            assert i>=0
            row=rows[i]
            read[symbol]={"symbol":row["symbol"],"bidPrice":row["bid_price"],"askPrice":row["ask_price"],
                          "bidQty":row["bid_amount"],"askQty":row["ask_amount"]}
        return read


class Runtime:
    """Execution confined to inert fixtures, injected explicitly before the frozen code is loaded."""
    def __init__(self,code,config):
        self.time=START/1_000_000
        self.symbols=config["TradeSymbols"].split(",")
        self.fx_state={}
        self.orders=[]
        self.logs=[]
        self.sleeps=[]
        self.snapshot={}
        self.wallet=1000
        self.margin=1000
        self.positions={}
        self.contract=[]
        self.fixture_rules=[{"symbol":s+"USDT","filters":[{"tickSize":"0.1" if s=="BTC" else "0.01"},
                            {"minQty":"0.001","stepSize":"0.001"}]} for s in self.symbols]
        source_builtins={k:v for k,v in vars(builtins).items() if k not in ("open","exec","eval","compile","input","breakpoint")}
        source_builtins["__import__"]=self.stub_import
        source_builtins["exit"]=lambda: self.reject_exit()
        self.scope={**config,"__builtins__":source_builtins,"IsVirtual":lambda: False,
                    "_N":truncate,"_G":self.store,"Log":lambda *a:self.logs.append(a),"Sleep":self.sleeps.append,
                    "LOG_TYPE_SELL":1,"LOG_TYPE_BUY":2,
                    "exchange":SimpleNamespace(GetName=lambda:"Futures_Binance",GetLabel=lambda:"offline",
                        Go=self.record_intent,GetAccount=self.account,GetPosition=self.get_position,
                        SetContractType=self.contract.append,GetRawJSON=self.raw_position,Log=lambda *a:None)}
        exec(code,self.scope)
        self.call("init")

    def stub_import(self,name,*_args,**_kwargs):
        return {"time":SimpleNamespace(time=lambda:self.time),
                "requests":SimpleNamespace(get=self.local_market),"math":math,
                "pandas":SimpleNamespace()}[name]

    def reject_exit(self):
        raise SystemExit("source requested exit")

    def store(self,key,*value):
        if value:
            self.fx_state[key]=value[0]
        return self.fx_state.get(key)

    def local_market(self,url):
        endpoints={"https://fapi.binance.com/fapi/v1/exchangeInfo":{"symbols":self.fixture_rules},
                   "https://fapi.binance.com/fapi/v1/ticker/bookTicker":list(self.snapshot.values())}
        return SimpleNamespace(json=lambda:endpoints[url])

    def call(self,entry,*args):
        return self.scope[entry](*args)

    def account(self):
        pos=[{"symbol":s+"USDT","positionSide":"BOTH","initialMargin":"0","maintMargin":"0",
              "unrealizedProfit":"0","positionInitialMargin":"0","leverage":"20"} for s in self.positions]
        return {"Info":{"assets":[],"positions":pos,"totalInitialMargin":"0","totalMaintMargin":"0",
                        "totalMarginBalance":str(self.margin),"totalWalletBalance":str(self.wallet),"totalUnrealizedProfit":"0"}}

    def get_position(self):
        return [dict(symbol=s+"USDT",positionSide="BOTH",entryPrice="4200",positionAmt=str(q),
                     unRealizedProfit="0",liquidationPrice="0",marginType="cross") for s,q in self.positions.items()]

    def raw_position(self):
        return json.dumps(self.get_position(),separators=(",",":"))

    def record_intent(self,mode,api,method,route,query):
        assert (mode,api,method,route)==("IO","api","POST","/fapi/v1/order")
        fields={k:v[0] for k,v in parse_qs(query).items()}
        self.orders.append(fields)
        return SimpleNamespace(wait=lambda:None)


def capital_state(runtime):
    runtime.wallet=1200
    runtime.margin=800
    try:
        runtime.call("UpdateAccount")
    except NameError as exc:
        assert exc.name=="json"
    else:
        raise AssertionError("exact source unexpectedly resolved unimported standard JSON")
    runtime.scope["json"]=json
    runtime.call("UpdateAccount")
    assert runtime.fx_state["init_balance"]==1200
    assert runtime.scope["assets"]["USDT"]["stop_balance"]==960
    runtime.fx_state["init_balance"]=1000
    runtime.scope["assets"]["USDT"]["init_balance"]=0
    runtime.call("UpdateAccount")
    assert runtime.scope["assets"]["USDT"]["stop_balance"]==800
    return {"python_missing_json_when_host_does_not_preload":True,"fixture_host_json_supply":"diagnostic only",
            "first_wallet_fixture":1200,"first_stop_usdt":960,
            "persisted_scenario_seed":1000,"persisted_stop_usdt":800,
            "fixture_margin_usdt":800}


def pass_below_guard(runtime,quote,time):
    runtime.scope["json"]=json
    runtime.snapshot=quote
    runtime.time=time/1_000_000
    runtime.margin=700
    runtime.wallet=1000
    rows=[]
    for qty in ("-0.002","-0.001","0","0.001","0.002"):
        runtime.positions={"BTC":D(qty),"ETH":D("0")}
        runtime.call("UpdateAccount")
        runtime.call("UpdateTick")
        assets=runtime.scope["assets"]
        assert assets["USDT"]["stop_balance"]==800
        assert assets["USDT"]["margin_balance"]==700
        buy=assets["BTC"]["ask_value"]<=runtime.scope["tradeInfo"]["BTC"]["minQty"]*assets["BTC"]["ask_price"]
        sell=assets["BTC"]["bid_value"]>=runtime.scope["tradeInfo"]["BTC"]["minQty"]*assets["BTC"]["bid_price"]
        assert buy or sell
        clock=len(runtime.sleeps)
        before=len(runtime.orders)
        runtime.call("StopLoss")
        assert len(runtime.orders)==before and len(runtime.sleeps)-clock==24
        assert runtime.scope["assets"]["BTC"]["amount"]==float(qty)
        rows.append({"fixture_btc_position":qty,"btc_buy_branch":buy,"btc_sell_branch":sell,
                     "stop_sleep_calls":len(runtime.sleeps)-clock,"exit_requests":0,"orders_from_guard":0})
    return rows


def responsive_quotes(orders,reader):
    bins={f"{ms}ms":Counter() for ms in (0,25,100,250)}
    tape=reader.rows["ETH"]
    clocks=reader.times["ETH"]
    for order in orders:
        request_us=int(D(order["timestamp"])*1000)
        limit=D(order["price"])
        quantity=D(order["quantity"])
        for delay in (0,25,100,250):
            time=request_us+delay*1000
            position=bisect_right(clocks,time)-1
            r=tape[position]
            if r==tape[-1] and clocks[-1]<time:
                bins[f"{delay}ms"]["later_quote_coverage_missing"]+=1
                continue
            bid=D(r["bid_price"])
            size=D(r["bid_amount"])
            if bid<limit:
                bins[f"{delay}ms"]["bid_below_limit"]+=1
            elif size<quantity:
                bins[f"{delay}ms"]["displayed_bid_amount_below_ioc"]+=1
            else:
                bins[f"{delay}ms"]["price_and_quantity_condition_present"]+=1
    assert all(sum(x.values())==len(orders) for x in bins.values())
    assert bins["0ms"]["bid_below_limit"]==0
    return {k:dict(v) for k,v in bins.items()}


def scope_test(code,config,reader):
    run=Runtime(code,config)
    run.scope["json"]=json
    run.margin=700
    run.positions={"BTC":D(0),"ETH":D(0)}
    pre_sized=Counter()
    min_pr={s:D("1e15") for s in ("BTC","ETH")}
    max_pr={s:D(0) for s in ("BTC","ETH")}
    intent_by_side=Counter()
    for t in range(START+FIVE_SEC,STOP+1,FIVE_SEC):
        run.time=t/1_000_000
        run.snapshot=reader.snapshot(t)
        run.call("UpdateAccount")
        run.call("UpdateTick")
        assert run.scope["assets"]["USDT"]["margin_balance"]==700 and run.scope["assets"]["USDT"]["stop_balance"]==800
        function=run.scope["Trade"]
        def record_coin(symbol,side,value):
            if symbol not in ("BTC","ETH"):
                return
            assert value>=20
            pre_sized[symbol]+=1
            intent_by_side[symbol,side]+=1
            quote=run.snapshot[symbol]
            p=D(quote["askPrice"] if side=="BUY" else quote["bidPrice"])
            min_pr[symbol]=min(min_pr[symbol],p)
            max_pr[symbol]=max(max_pr[symbol],p)
            old=len(run.orders)
            function(symbol,side,value)
            assert len(run.orders)-old==(1 if symbol=="ETH" else 0)
        before=len(run.orders)
        run.call("StopLoss")
        assert len(run.orders)==before
        run.scope["Trade"]=record_coin
        run.call("Process")
        run.scope["Trade"]=function
    assert pre_sized==Counter(BTC=67,ETH=108)
    assert len(run.orders)==108 and len(run.sleeps)==192*24
    assert all(o["symbol"]=="ETHUSDT" and o["timeInForce"]=="IOC" and not re.fullmatch(r"\d+",o["timestamp"])
               for o in run.orders)
    assert run.fx_state["tradeNumber"]==108
    assert run.fx_state["sellNumber"]==108 and run.fx_state["buyNumber"]==0
    wire_counts=Counter(r["side"] for r in run.orders)
    assert wire_counts==Counter(SELL=108)
    assert dict(wire_counts)=={side:n for (symbol,side),n in intent_by_side.items() if symbol=="ETH"}
    run.call("Trade","ETH","BUY",20)
    counter_mismatch={"wire_side":run.orders[-1]["side"],
                      "counter_buy":run.fx_state["buyNumber"],"counter_sell":run.fx_state["sellNumber"]}
    assert counter_mismatch=={"wire_side":"BUY","counter_buy":0,"counter_sell":109}
    run.orders.pop()
    depth=responsive_quotes(run.orders,reader)
    for value in (3,2,1,-2):
        run.scope["assets"]["ETH"]["unrealised_profit"]=value
        run.call("WinRate")
    statistics=run.scope["WinRateData"]["ETH"]
    assert statistics["profitNumber"]==3 and statistics["totalProfit"]==4
    return {"eth_requests_seen_by_inert_order_adapter":len(run.orders),"known_venue_acceptances":0,"settled_fills":0,
            "btc_pre_size_count":pre_sized["BTC"],"btc_dispatched_count_on_fixture_lot":0,
            "eth_pre_size_count":pre_sized["ETH"],"eth_dispatched_count_on_fixture_lot":len(run.orders),
            "eth_request_side_counts":dict(wire_counts),
            "side_counts_before_size":{f"{k[0]} {k[1]}":v for k,v in intent_by_side.items()},
            "btc_quote_price_range":list(map(str,[min_pr["BTC"],max_pr["BTC"]])),
            "eth_quote_price_range":list(map(str,[min_pr["ETH"],max_pr["ETH"]])),
            "first_eth_limit_handoff":run.orders[0],"last_eth_limit_handoff":run.orders[-1],
            "bounded_ETH_bid_L1_after_request_clock":depth,
            "latency_caveat":"The 0/25/100/250 ms delays are deterministic observations on quote receipt clocks. They do not establish the historical I/O latency, order queue priority, or actual fills.",
            "supplemental_buy_counter_fixture":counter_mismatch,
            "quantity_filter_assumption":"BTC and ETH synthetic 0.001 min and step, consistent with minimum observed quote quantity. No dated exchangeInfo receipt.",
            "seven_hundred_margin_equity_stop_passes_without_fills":192,
            "simulated_display_profit_observation_counter":dict(statistics),
            "simulated_closed_trade_win_rate":None}


def main():
    ap=ArgumentParser(description=__doc__)
    ap.add_argument("--quotes",type=Path,default=PROJECT/"round74"/"index4629"/"fresh")
    ap.add_argument("--source",type=Path,default=HERE/"source4629.md")
    args=ap.parse_args()
    code,config=read_source(args.source)
    symbols=config["TradeSymbols"].split(",")
    reader=Reader(args.quotes,symbols)
    branch=Runtime(code,config)
    cap=capital_state(branch)
    stop=pass_below_guard(branch,reader.snapshot(START+FIVE_SEC),START+FIVE_SEC)
    replay=scope_test(code,config,reader)
    op={
        "strategy_id":4629,
        "sources":{"pinned_public_source":SOURCE,"publisher":"https://www.fmz.com/strategy/322094",
                   "fmz_raw_io_contract":"https://www.fmz.com/syntax-guide/fun/io/exchange.ioapi-...",
                   "fmz_raw_account_requirements":"https://www.fmz.com/lang/en/syntax-guide/fun/market/exchange.getrawjson",
                   "fmz_truncate":"https://www.fmz.com/user-guide/strategy-framework-and-api-functions/global-functions",
                   "binance_quantity_ordered_parameter_shape":"https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Order",
                   "2021_binance_min_notional_and_btc_example":"https://www.binance.com/en-BH/support/announcement/detail/76719bbaeeb847bbac4daa2906fcdcc0",
                   "historical_quote_receipts":reader.manifest},
        "identity":{"pinned_document_sha256":SOURCE_SHA,"published_logic_sha256":CODE_SHA,"historical_quote_manifest_sha256":MANIFEST_SHA,
                    "verification_script_sha256":digest(Path(__file__).read_bytes())},
        "market_clock":{"start_utc":utc(START+FIVE_SEC),"end_utc":utc(STOP),"observations":192,"book_receipt_clock":"Tardis local_timestamp",
                        "source_symbols":symbols, "quote_rows":sum(len(r) for r in reader.rows.values())},
        "source_parameters":config,"exact_offline_capital_flow":cap,
        "protected_equity_experiment":{"fixture_margin":700,"seed":1000,"threshold":800,"replayed_positions":stop,
                 "conditions":"With valid positive bid and ask, the unrounded branches cover quantities on both sides of the same minimum. With FMZ two-decimal truncation, the stock proof holds for tested lot-aligned quantity whenever bid times step exceeds one cent and source minimum sits on that step. Five exact source runs verify both long and short positions as well as flat. Out-of-lattice quantities extremely near the minimum can be rounding-sensitive. Branch bodies contain pass. Every source run returned, preserving position and enabling Process to run."},
        "cold_account_below_guard_market_diagnostic":replay,
        "notes":[
            "The preserved frozen Python runs only inside explicit fixture host globals. Source references json.loads without importing json. The FMZ example for GetRawJSON explicitly imports json. Historic docker preloading behavior has no supplied receipt, so the NameError establishes a standalone portability dependency.",
            "Public 24-market books only supply historical index and BBO. Fixtures supply coherent flat account, 700/1000 seed/margin and assumed BTC and ETH minima. Other symbols are present in the original index and no other currency executions are modeled.",
            "Author stop seed comes from the persisted init_balance or signed account wallet. Funding=0 is a separate reporting default. MockTradingValue does not initialize the live branch, and the native simulator exits before data.",
            "The live source passes a decimal-text timestamp to the FMZ I/O signer. No signed historical request/response or exact adapter timestamp coercion is available. A recorded attempt with None is independently counted by the source. The historical flat-account ETH handoffs are all SELL. A supplemental BUY test on the final quoted book also increments the source SELL counter.",
            "BTC order cap is 20 USDT before truncated base sizing. At approximate 61.4k BBO that is less than .001 BTC; observing a .001 lot and the first-party example supports the documented conditional rejection. It does not establish historical order filters on that date.",
            "The basket's ticker cross-section changes orders. The basket requires BTC as reference. An ETH-only subset fails the source reference. An arbitrary smaller basket changes the authored 24-market index.",
            "The source's win percentages sample account equity or unrealized position observations. They do not count closed trades. The source had three positive unrealized samples in four polling observations while the fixture contained zero fills.",
            "Unresolved for a scored result: an attributable original deployment and persisted seed, dated filters and portfolio positions, FMZ signed-routing behavior and fill receipts, or a separately disclosed deterministic matched full-basket replay with a proven closed ledger. Preserve P&L, win rate and drawdown as unmeasured."
        ],
        "coverage":[[4629,"Pending - equity stop does not flatten positions",
           "The exact source preserves exposure at 70% margin equity under the 80% protector and proceeds to order intents. On one verified 24-market November 2021 tape, 67 BTC intents stay below an explicit 0.001-BTC lot fixture and 108 ETH IOC requests reach an inert recorder while equity is below the stop. Public books provide no accepted fills, original portfolio seed or closed performance."]],
        "results":[],
    }
    (HERE/REPORT).write_text(json.dumps(op,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print("BTC",replay["btc_pre_size_count"],"ETH",replay["eth_dispatched_count_on_fixture_lot"],
          "inert captured IOC attempts",replay["eth_requests_seen_by_inert_order_adapter"],"SHA",digest((HERE/REPORT).read_bytes()))


if __name__=="__main__":
    main()
