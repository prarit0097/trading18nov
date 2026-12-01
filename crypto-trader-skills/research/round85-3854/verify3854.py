"""Verify official source, native execution, causal level evidence, and Decimal cash."""
import csv
import io
import json
from datetime import UTC, datetime
from decimal import Decimal as D, localcontext
from pathlib import Path
from zipfile import ZipFile

from stage3854 import ROOT, sha, publisher_defaults

STEM="fmz-native-round85-3854-spot-ma"
NATIVE_SHA="214881106006f57afde624de531a7a061eb0af25a6dd166233e0b4c59012199e"
ARCHIVE_NUMERIC_SHA="423ee34ab945fdfc165ee3f539c5ae1891cf51bac6d94c48a0373f64b5732e5d"
COST_RATE=D(".001")


def read(name):
    return json.loads((ROOT/name).read_bytes(),parse_float=D)


def dump(name, obj):
    (ROOT/name).write_text(json.dumps(obj,default=str,ensure_ascii=True,indent=2)+"\n",encoding="utf8")


def label(us):
    return datetime.fromtimestamp(us//1_000_000,UTC).replace(microsecond=us%1_000_000).isoformat()


def native_ms(t):
    dt=datetime.fromisoformat(t)
    return int(dt.timestamp())*1_000_000+dt.microsecond


def raw_tape(off):
    path=ROOT/f"raw-minute{off}.jsonl"
    with path.open(encoding="utf8") as tape:
        for line in tape:
            if not line.strip():
                continue
            label0,wire=line.split(" ",1)
            raw=json.loads(wire)
            yield native_ms(label0),label0,raw.get("data",raw)


def near(a,b):
    assert abs(D(a)-D(b))<=D("1e-10"),(a,b)


def raw_levels(order,capture,minoff):
    side="a" if order["side"]=="BUY" else "b"
    seen={}
    snapshot=None
    trade_records={}
    for minute in range(minoff-1,minoff+2):
        for visible,stamp,event in raw_tape(minute):
            if event.get("e")=="trade":
                trade_records[event["t"]]=(stamp,event)
            if visible>order["depth_received_us"] or event.get("e")!="depthUpdate":
                continue
            if visible==order["depth_received_us"]:
                assert snapshot is None and event["s"]=="BTCUSDT"
                snapshot={"provider_receive":stamp,"native_event_ms":event["E"],"U":event["U"],"u":event["u"]}
            for p,q in event[side]:
                seen[D(p)]=(D(q),stamp,event["u"],event["E"])
    assert snapshot is not None
    fill=[]
    for l in order["depth_fills"]:
        q,stamp,seq,ms=seen[l["price"]]
        assert q==l["available"] and l["amount"]<=q
        fill.append({"consumed_level":l,"last_raw_change":stamp,"update_id":seq,"exchange_event_ms":ms})
    ts=order["signal"]["lastKnownPrint"]
    raw_stamp,tx=trade_records[ts[2]]
    assert ts[1]==tx["T"]*1000 and ts[0]==native_ms(raw_stamp)
    assert tx["m"]==(ts[3]=="sell") and D(tx["p"])==ts[4] and D(tx["q"])==ts[5]
    assert ts[0] <= order["placed_us"]
    assert capture[0]==order["depth_received_us"]<=order["arrival_us"]
    assert snapshot["native_event_ms"]*1000<=capture[0]
    return {"exact_archived_exchange_depth_update":snapshot,"raw_level_witnesses":fill,
            "actual_predecision_signed_market_trade":{"capture":raw_stamp,"raw":tx}}


def confirm_official_trade(witnesses):
    trades = [x["actual_predecision_signed_market_trade"]["raw"] for x in witnesses]
    seen={}
    with ZipFile(ROOT/"agg-20190401.zip") as archive:
        with archive.open(archive.namelist()[0]) as f:
            for row in csv.reader(io.TextIOWrapper(f)):
                for r in trades:
                    if int(row[3])<=r["t"]<=int(row[4]):
                        assert D(row[1])==D(r["p"]) and D(row[2])>=D(r["q"])
                        assert int(row[5])==r["T"] and (row[6].lower()=="true")==r["m"]
                        seen[r["t"]]=row
                if len(seen)==len(trades):
                    break
    assert len(seen)==len(trades)
    for raw,witness in zip(trades,witnesses):
        witness["same_official_aggregate_trade"]=seen[raw["t"]]
    return witnesses


def rule(order,candles):
    at=order["signal"]["completed"]["Time"]
    ids={row["Time"]:i for i,row in enumerate(candles)}
    bar_index=ids[at]
    prev=candles[bar_index-1]
    row=candles[bar_index]
    assert prev==order["signal"]["prior"] and row==order["signal"]["completed"]
    assert row["Time"]+60000==order["signal"]["forming"]
    assert order["signal"]["forming"]*1000<=order["placed_us"]
    def averages(i):
        return {f"MA{x}":sum(c["Close"] for c in candles[i-x+1:i+1])/x for x in (5,10,60)}
    current,prior=averages(bar_index),averages(bar_index-1)
    if order["side"]=="BUY":
        assert row["Close"]>current["MA60"] and current["MA5"]>current["MA10"]>current["MA60"]
        assert prior["MA10"]>prior["MA5"]
    else:
        assert row["Close"]<current["MA5"]
    return {"forming_start_utc":label(order["signal"]["forming"]*1000),"last_closed_candle":row,
            "prior_closed_candle":prev,"current_SMA":current,"prior_SMA":prior}


def verify():
    a,b=ROOT/"native-official3854.json",ROOT/"native-official-repeat3854.json"
    assert a.read_bytes()==b.read_bytes() and sha(a)==NATIVE_SHA
    assert sha(ROOT/"official-backtest.js")==ARCHIVE_NUMERIC_SHA
    defaults=publisher_defaults()
    data, native=read("offline-market3854.json"),read(a.name)
    for name,p in data["market_provenance"].items():
        assert sha(ROOT/name)==p["sha256"]
        if name.endswith(".zip"):
            assert (ROOT/(name+".CHECKSUM")).read_text().split()[0]==p["sha256"]
    assert native["numeric_engine"]["precision_and_ma_probe"]==[D("4119.05"),D("3.14"),D("2.5")]
    assert len(native["profits"])==1 and not native["rejections"]
    assert native["task"]=={"state":11,"remaining":0} and native["ending"]["coins"]==0
    assert [o["side"] for o in native["requestOrders"]]==["BUY","SELL"]
    marks={r[0]:r for r in data["l25"]}
    orders=native["requestOrders"]
    depth,ma=[],[]
    for o,minoff in zip(orders,(60,62)):
        q, limit = o["quantity"],o["limit"]
        assert limit % D(".01")==0 and q % D(".000001")==0
        assert o["arrival_us"]-o["placed_us"]==250000
        c=marks[o["depth_received_us"]]
        side=2 if o["side"]=="BUY" else 3
        rows=c[side][:len(o["depth_fills"])]
        assert rows==[[r["price"],r["available"]] for r in o["depth_fills"]]
        assert all(r["price"]<=limit if side==2 else r["price"]>=limit for r in o["depth_fills"])
        assert sum(r["amount"] for r in o["depth_fills"])==q
        assert sum(r["price"]*r["amount"] for r in o["depth_fills"])==o["gross_cash"]
        assert o["placed_us"]>=o["quote_received_us"]
        assert o["arrival_us"]>=o["depth_received_us"]
        depth.append(raw_levels(o,c,minoff))
        ma.append(rule(o,data["candles"]))
    depth=confirm_official_trade(depth)
    buy,sell=orders
    assert buy["quantity"]==D(".5") and buy["fee"]==buy["quantity"]*COST_RATE
    assert sell["quantity"]==buy["quantity"]-buy["fee"]==D(".4995")
    fee_buy_quote=buy["fee"]*buy["gross_cash"]/buy["quantity"]
    fee_sell=sell["gross_cash"]*COST_RATE
    near(sell["fee"],fee_sell)
    gross=sell["gross_cash"]-buy["gross_cash"]+fee_buy_quote
    fees=fee_buy_quote+fee_sell
    net=gross-fees
    assert net == sell["gross_cash"]-buy["gross_cash"]-fee_sell == D("-5.40063399268")
    near(native["profits"][0]["cash"],net)
    near(native["ending"]["quoteCash"]-10000,net)

    first,last=buy["arrival_us"],sell["arrival_us"]
    pre_fee_cap=D(10000)
    marked_gross=[pre_fee_cap]
    marked_net=[pre_fee_cap]
    for local, _, asks, bids in data["l25"]:
        if not first<=local<last:
            continue
        remaining=sell["quantity"]
        immediate=D(0)
        for p,q in bids:
            step=min(remaining,q)
            immediate+=step*p
            remaining-=step
            if not remaining:
                break
        assert not remaining
        marked_gross.append(pre_fee_cap-buy["gross_cash"]+fee_buy_quote+immediate)
        marked_net.append(pre_fee_cap-buy["gross_cash"]+immediate*(1-COST_RATE))
    marked_gross.append(pre_fee_cap+gross)
    marked_net.append(pre_fee_cap+net)
    def dd(levels):
        peak=levels[0]
        worst=D(0)
        for x in levels:
            peak=max(peak,x)
            worst=max(worst,peak-x)
        return worst

    verify_math=read("strict-native-result3854.json")
    assert len(verify_math["rejections"])==3 and verify_math["requestOrders"][-1]["limit"]==D("4119.07")
    assert all(i["limit"] == D("4119.0499") for i in verify_math["rejections"])
    coverage=[[3854,"Tested · native 60/10/5, one explicit BTC spot minute configuration",
               "All three exact publisher bodies and official FMZ SMA/precision helpers completed one causal book-backed BTCUSDT spot cycle. Source defaults retained. Original deployment timeframe and wallet unavailable."]]
    result={
        "id":3854,"group":"FMZ 60/10/5 MA via exact spot framework","market":"Binance BTCUSDT spot","quote_currency":"USDT",
        "period":"2019-04-01 01:00:02.750 to 01:02:01.500 UTC",
        "exit":"Unchanged native Cover at closed-bar below MA5. BTC fee debited on buy, full net inventory 0.4995 BTC sold.",
        "interval":"Explicit 1m Native GetRecords configuration. 0.5s publisher poll and modeled 250ms transport.",
        "trades":1,"unsettled":0,"gross_wins":0,"fee_wins":0,"net_wins":0,"gross":float(gross),
        "fees":float(fees),"after_fees":float(net),"net":float(net),"execution":0,"funding":0,
        "gross_dd":float(-gross),"fee_dd":float(-net),"net_dd":float(-net),"net_dd_pct":float(-net/10000),
        "realized_gross":float(gross),"realized_after_fees":float(net),"realized_net":float(net),
    }
    report={
        "id":3854,"coverage":coverage,"metrics_ledger":result,
        "scope":"One tested native long cycle on disclosed historical Binance spot configuration. Original 2017 deployment, candle period and wallet remain unavailable.",
        "source":{
            "strategy":"https://www.fmz.com/strategy/47144","framework":"https://www.fmz.com/strategy/30861",
            "plot":"https://www.fmz.com/strategy/27293","framework_guide":"https://www.fmz.com/bbs-topic/634",
            "source_digests":data["publisher_program_digests"],"published_defaults":defaults,
            "parameter_labels":"60/10/5-day labels. The functions accept Lookback counts and GetRecords() has a platform-configured period. One-minute explicit alternate compatible with default execution engine.",
            "config_docs":"https://www.fmz.com/lang/en/syntax-guide/fun/market/exchange.getrecords",
            "binance_host_period_support":"https://www.fmz.com/syntax-guide/exchanges/cex/binance",
            "math":"https://github.com/fmzquant/backtest_javascript/blob/fdf1a5fa55c800fcd3d796ab3c1c98e541d82345/backtest_javascript_wasm.js",
            "math_sha256":ARCHIVE_NUMERIC_SHA,
            "math_behavior":"Only official pure TA.MA/Std, _N and exponent helper loaded from pinned artifact. _N standardizes floating point before truncation and returns exactly 4119.05 for 4119.15−0.1. Preliminary raw-binary helper would issue off-grid 4119.0499; strict-control model rejects those three attempts then generates a valid quote. Primary results use exact official helper. 2019 live docker binaries not available.",
            "price_filter_docs":"https://github.com/binance/binance-spot-api-docs/blob/master/filters.md",
        },
        "run":{
            "market_select":"April 1, 2019, earliest free first-of-month Binance spot archive after Tardis coverage start 2019-03-30. Six-hour prefix before observing P&L, first chronological native flat-to-flat cycle with 10,000 USDT and no BTC. Only prior 120 one-minute candles for warmup. No parameter tuning.",
            "quote_gate":"250ms prospective transport and 2s max snapshot age. Used all requested quantity at depth inside unchanged limit; aborted rather than making up a fill if narrow limit is not fully marketable. Archive is sampled, exact counterfactual match remains conditional on that historical book and modeled timing. Actual unrelated market prints are availability/provenance witnesses.",
            "native_mode":"Source Offlining included main, plotting, Trend task registry, Trade loop, status and matched-close paths. Paper host emits no external requests and disables optional manual interactive inputs.",
            "forming_record":"Using last visible genuine trade timestamp as start of visible current minute, completed prior candles from Binance, and a forming placeholder known from last captured trade. Exact signal compares [-2] and [-3], not forming bar.",
            "spot_inventory":"Mode 0 can request either direction, but absence of initial BTC protects from sell short on normal spot. Initial short trade intents cannot be filled off inventory. An actual owned BTC sale with repurchase is a separate profile.",
            "clocked_source_commands":native["native_signal_commands"],"open_and_exit":orders,
            "independent_exact_close_bar_math":ma,"raw_book_and_signed_trade_proofs":depth,
            "terminal_state":native["task"],"terminal_coin":native["ending"]["coins"],
        },
        "economics":{
            "start_quote":10000,"maker_taker_fee_rate":COST_RATE,
            "dated_Binance_general_schedule":"https://www.binance.com/en/support/announcement/detail/360007480472",
            "fee_asset_rule":"https://www.binance.com/en/academy/articles/how-to-calculate-transaction-fees-on-binance",
            "opening_base_fee":buy["fee"],"opening_fee_quote_equiv_at_fill":fee_buy_quote,"closing_fee_quote":fee_sell,
            "gross_PnL_USDT":gross,"total_fees_USDT":fees,"net_PnL_USDT":net,
            "realized_metrics_scope":"Gross isolates price change only for the matched net quantity. Base commission translated at opening volume weighted fill. The recorded proceeds already include depth and spread. Funding is zero for spot.",
            "closed_net_drawdown_USDT":-net,
            "marked_depth_drawdown":{"net":dd(marked_net),"gross":dd(marked_gross),
                  "points":len(marked_net),"basis":"Across historical L25 snapshots after opening, value actual registered BTC at intervening bid-depth liquidation proceeds with modeled fee. Closed equity stats remain separate."},
        },
        "reproduction":{
            "data":data["market_provenance"],"input_extract_sha256":sha(ROOT/"offline-market3854.json"),
            "official_raw_archive":"https://api.tardis.dev/v1/data-feeds/binance?from=2019-04-01",
            "official_raw_offsets":[59,60,61,62,63],"raw_filters":["depth","depthSnapshot","trade","aggTrade"],
            "raw_sha256":{f"raw-minute{i}.jsonl":sha(ROOT/f"raw-minute{i}.jsonl") for i in range(59,64)},
            "deterministic_native_receipt_sha256":NATIVE_SHA,
            "programs":{f:sha(ROOT/f) for f in ("acquire3854.py","stage3854.py","replay3854.cjs","verify3854.py")},
        },
    }
    dump(STEM+".json",report)
    dump(STEM+"-workbook.json",{"coverage":coverage,"results":[result],"source_report":STEM+".json"})
    print("Gross, fees, net, closed DD",gross,fees,net,-net)
    print("Marked DD",dd(marked_net),"depth snapshots",len(marked_net))
    print("Report",sha(ROOT/(STEM+".json")))
    print("Companion",sha(ROOT/(STEM+"-workbook.json")))


if __name__=="__main__":
    with localcontext() as ctx:
        ctx.prec=40
        verify()
