"""Recover the upstream author simulation and reconcile all public signed fills."""
import csv
from datetime import datetime, UTC
from decimal import Decimal as D, ROUND_HALF_UP
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import sys

ROOT=Path(__file__).parent
DAY=86_400_000
INITIAL=D(1000)
FEE=D(".0018")
HTML_SHA="9ee31586cbe47755f31b8b3de392d63f3ccd692bf86ea4bf75a6cd320bd4b45c"
SOURCE_SHA="211e674595d7f7dd3b5b8e314a95bbc425b8200b382177880c111354e0e76145"
FMZ_SHA="c9c0110628befd61ee032957402de675e3b75fad981cd2e4424f8bab01012cc1"
CSV_SHA="9122cb0e6bb637f0136feb41e93bbe8b4a98063b112b4518c17d25ef300e8593"
SOURCE_URL="https://pine-facade.tradingview.com/pine-facade/get/PUB%3Bda701422966848318af42810af5a86ad/1.0?no_4xx=true"
PUBLISHER_URL="https://www.tradingview.com/script/l2nAUB2f/"
MARKET_URL="https://raw.githubusercontent.com/alessiostomeo/btc-cycle-data/b57f460fab1afb82705eb813cee2ef4afb1f6848/bitstamp/1day/BTCUSD_bitstamp_daily_2012-2026.csv"

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def write(file,obj):
    (ROOT/file).write_text(json.dumps(obj,ensure_ascii=False,default=str,separators=(",",":"))+"\n",
                           encoding="utf8",newline="\n")

class PublicScripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.matches=[]
        self.capture=False
    def handle_starttag(self,tag,attrs):
        self.capture=tag=="script" and dict(attrs).get("type")=="application/prs.init-data+json"
    def handle_endtag(self,tag):
        if tag=="script":
            self.capture=False
    def handle_data(self,s):
        if self.capture and '"ssrIdeaData":' in s and '"uuid":"l2nAUB2f"' in s:
            self.matches.append(s)

def publisher():
    original=ROOT/"tradingview-author.html"
    assert digest(original)==HTML_SHA
    parser=PublicScripts()
    parser.feed(original.read_text(encoding="utf8"))
    j,=parser.matches
    page,=[v["ssrIdeaData"] for v in json.loads(j,parse_float=D).values() if "ssrIdeaData" in v]
    chart=json.loads(page["content"],parse_float=D)
    series,=[k for pane in chart["panes"] for k in pane["sources"] if k["type"]=="MainSeries"]
    strat,=[k for pane in chart["panes"] for k in pane["sources"] if k["type"]=="StudyStrategy"]
    assert page["uuid"]=="l2nAUB2f" and page["created_at"].startswith("2023-11-14T14:30:14")
    assert page["script"]["access"]==1 and page["script"]["has_access"] and page["script"]["version_maj"]==1
    assert page["script"]["script_id_part"]=="PUB;da701422966848318af42810af5a86ad"
    assert page["is_script"] and page["interval"]=="1D"
    assert page["symbol"]["pro_symbol"]=="BITSTAMP:BTCUSD" and page["symbol"]["type"]=="spot"
    assert "34 trades were closed" in page["description"]
    assert series["state"]["symbol"]=="BITSTAMP:BTCUSD" and series["symbolInfo"]["timezone"]=="Etc/UTC"
    assert series["symbolInfo"]["minmov"]==series["symbolInfo"]["pricescale"]==1
    properties=strat["state"]["inputs"]
    expected=(365,180,6,400,200,1483228800000,1719792000000,1000,"cash_per_order",950,"percent",D(".18"),3,
              1,False,False,0,"NONE",False,"FIFO",0,0,"BACKTEST")
    assert tuple(properties[f"in_{n}"] for n in range(len(expected)))==expected
    assert properties["in_27"] is False and properties["in_28"] is False
    report=strat["data"]["reportData"]
    assert report["currency"]=="USD"
    assert len(report["filledOrders"])==56 and len(report["trades"])==34 and report["performance"]["all"]["totalTrades"]==33
    assert report["performance"]["all"]["totalOpenTrades"]==1
    original_mark=series["bars"]["data"][-1]["value"]
    assert original_mark==[1699920000,36474,36749,36211,36581,D("559.06483935")]
    source=ROOT/"tradingview-author.pine"
    source_response=json.loads((ROOT/"tradingview-source-response.json").read_bytes())
    assert source_response["version"]=="1.0" and source_response["scriptAccess"]=="open_no_auth"
    assert source.read_text(encoding="utf8")==source_response["source"] and digest(source)==SOURCE_SHA
    assert digest(ROOT/"fmz3190-publisher.md")==FMZ_SHA
    script=source_response["source"]
    for a in (
        "initial_capital=1000","default_qty_value=950","commission_value=0.18","slippage=3",
        'inRange := inBacktestPeriod(startDate, endDate)',
        'qty = cashOrder/close','strategy.closedtrades.entry_id(strategy.closedtrades-1)',
        'strategy.exit("Long Risk Managment", "Long", stop=stopLoss)',
        'strategy.exit("Short Risk Managment", "Short", stop=stopLoss)',
    ):
        assert a in script
    close_rows=[r for r in report["trades"] if r["x"]["c"]]
    tail,=[r for r in report["trades"] if not r["x"]["c"]]
    return {"public_id":page["uuid"],"published":page["created_at"],"market":page["symbol"]["pro_symbol"],
            "exchange_bar_timezone":series["symbolInfo"]["timezone"],"display_timezone":chart["timezone"],
            "reported_tick_usd":1,"properties":properties,"terminal_open_chart_bar":original_mark,
            "chart_bars":[r["value"] for r in series["bars"]["data"]],"native_settings":report["settings"],
            "native_stats":report["performance"],"native_filled_orders":report["filledOrders"],
            "native_closed":close_rows,"native_open":tail,"drawdown_curve_abs":report["drawDown"],
            "native_equity_curve":report["equity"]}

def about(row):
    return (row["sign"],row["qty"],row["entry"],row["exit"],row["entry_id"],row["exit_id"])

def fifo(orders):
    position=None
    closed=[]
    for i,order in enumerate(orders):
        direction=1 if order["b"] else -1
        fill=D(order["p"])
        qty=D(order["q"])
        if position and direction != position["sign"]:
            assert position["qty"]<=qty
            closable=position["qty"]
            position["exit"]=fill
            position["exit_id"]=order["id"]
            position["exit_order_index"]=i
            closed.append(position)
            position=None
            qty-=closable
        if qty:
            assert order["e"] and position is None
            position={"sign":direction,"qty":qty,"entry":fill,"entry_id":order["id"],"entry_order_index":i}
        elif order["tp"]=="STOP":
            assert not order["e"]
    return closed,position

def drawdown(values):
    balance=peak=INITIAL
    max_abs=max_rel=D(0)
    for d in values:
        balance+=d
        peak=max(peak,balance)
        max_abs=max(max_abs,peak-balance)
        max_rel=max(max_rel,(peak-balance)/peak)
    return {"absolute":max_abs,"over_starting_seed":max_abs/INITIAL,"max_peak_relative":max_rel}

def market_bars():
    p=ROOT/"bitstamp-daily.csv"
    assert digest(p)==CSV_SHA
    data={}
    with p.open(encoding="utf8",newline="") as stream:
        for row in csv.DictReader(stream):
            t=int(datetime.fromisoformat(row.pop("datetime_utc")).timestamp()*1000)
            assert t%DAY==0 and t not in data
            data[t]=tuple(D(row[name]) for name in ("open","high","low","close","volume"))
    return data

def price_diagnostics(pub,closed,tail,data):
    order_dates={}
    for row,native in zip(closed,pub["native_closed"],strict=True):
        pair=(row["entry_order_index"],native["e"]["tm"]),(row["exit_order_index"],native["x"]["tm"])
        for index,t in pair:
            assert order_dates.setdefault(index,t)==t
    last_order=tail["entry_order_index"]
    assert order_dates.setdefault(last_order,pub["native_open"]["e"]["tm"])==pub["native_open"]["e"]["tm"]
    assert len(order_dates)==56
    events=[]
    for i,fill in enumerate(pub["native_filled_orders"]):
        stamp=order_dates[i]
        o,hg,l,c,v=data[stamp]
        side=1 if fill["b"] else -1
        if fill["tp"]=="MARKET":
            expected=o.quantize(D(1),rounding=ROUND_HALF_UP)+side*D(3)
            inside=True
        else:
            assert fill["tp"]=="STOP"
            expected=None
            undisplaced=D(fill["p"])-side*D(3)
            inside=l<=undisplaced<=hg
        events.append({"index":i,"ts":stamp,"side":side,"quantity":fill["q"],"native_price":fill["p"],
                       "market_open":o,"ohlc":[o,hg,l,c],"order_type":fill["tp"],
                       "expected_open_with_native_tick_model":expected,"stop_after_removing_3_ticks_within_mirror_daily_ohlc":inside})
    on_fill=[o for o in events if o["order_type"]=="MARKET"]
    exact=sum(o["native_price"]==o["expected_open_with_native_tick_model"] for o in on_fill)
    stop=[o for o in events if o["order_type"]=="STOP"]
    published_bars=pub["chart_bars"][:-1]
    matches=sum(tuple(map(D,a[1:5]))==data[a[0]*1000][:4] for a in published_bars)
    return {"events":events,"fixture_post_tick_market_entries_exact":exact,"fixture_market_entries":len(on_fill),
            "fixture_stops_inside_mirror_daily_ohlc_after_unshifting":sum(a["stop_after_removing_3_ticks_within_mirror_daily_ohlc"] for a in stop),
            "fixture_stop_count":len(stop),"shared_closed_daily_bars_tested":len(published_bars),
            "matching_shared_closed_bars_all_ohlc_exact":matches}

def main():
    pub=publisher()
    native=pub["native_stats"]
    closed,tail=fifo(pub["native_filled_orders"])
    assert len(closed)==33 and tail
    all_charges=D(0)
    for r,n in zip(closed,pub["native_closed"],strict=True):
        side=1 if n["e"]["tp"]=="le" else -1
        assert about(r)==(side,n["q"],n["e"]["p"],n["x"]["p"],n["e"]["c"],n["x"]["c"])
        r["entry_time"]=n["e"]["tm"]
        r["exit_time"]=n["x"]["tm"]
        qty=r["qty"]
        qgross=qty*side*(r["exit"]-r["entry"])
        costs=qty*FEE*(r["exit"]+r["entry"])
        qnet=qgross-costs
        assert abs(qnet-n["tp"]["v"])<D(".00000001")
        r.update(gross=qgross,fees=costs,net=qnet)
        all_charges+=costs
        if "Risk Managment" in r["exit_id"]:
            r["exit_kind"]="protective_stop"
        else:
            assert r["exit_id"]=="Short" if side==1 else r["exit_id"]=="Long"
            r["exit_kind"]="roc_reversal"
    signed_qty=tail["qty"]*tail["sign"]
    assert signed_qty==pub["native_open"]["q"] and tail["entry"]==pub["native_open"]["e"]["p"]
    tail["entry_time"]=pub["native_open"]["e"]["tm"]
    tail["mark"]=D(pub["native_open"]["x"]["p"])
    tail["mark_time"]=pub["native_open"]["x"]["tm"]
    tail["fees_paid"]=tail["qty"]*tail["entry"]*FEE
    tail["unrealized_gross"]=signed_qty*(tail["mark"]-tail["entry"])
    tail["unrealized_with_observed_entry_fee"]=tail["unrealized_gross"]-tail["fees_paid"]
    assert abs(tail["unrealized_gross"]-native["openPL"])<D(".00000001")
    assert abs(all_charges+tail["fees_paid"]-native["all"]["commissionPaid"])<D(".00000001")
    gross=sum((o["gross"] for o in closed),D(0))
    net=sum((o["net"] for o in closed),D(0))
    assert gross-all_charges==net
    assert abs(net-tail["fees_paid"]-native["all"]["netProfit"])<D(".00000001")
    gw=sum(t["gross"]>0 for t in closed)
    nw=sum(t["net"]>0 for t in closed)
    assert nw==native["all"]["numberOfWiningTrades"]
    data=market_bars()
    prices=price_diagnostics(pub,closed,tail,data)
    result={"closed_trades":len(closed),"gross_wins":gw,"net_wins":nw,"gross":gross,"closed_fees":all_charges,"net":net,
            "gross_drawdown":drawdown(t["gross"] for t in closed),"net_drawdown":drawdown(t["net"] for t in closed),
            "end_open":tail,"closed_under_stop":sum(r["exit_kind"]=="protective_stop" for r in closed),
            "closed_under_roc_reversal":sum(r["exit_kind"]=="roc_reversal" for r in closed),
            "trades":closed,"price_checks":prices}
    write("r89-3190-native-accounting.json",{"publisher":pub,"verified":result})
    print("verified",len(closed),"gross",gross,"closed fees",all_charges,"net",net,"open entry fee",tail["fees_paid"],
          "market price parity",prices["fixture_post_tick_market_entries_exact"],"/",prices["fixture_market_entries"],
          "closed gross/win",gw,nw,"drawdown",result["net_drawdown"],flush=True)

if __name__=="__main__":
    main()
