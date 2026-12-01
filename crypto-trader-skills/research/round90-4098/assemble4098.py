from datetime import datetime, UTC
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import re
from collections import Counter

ROOT=Path(__file__).resolve().parent
SOURCE="b9b1c66d19c4c6b6eb8b8cf98a07db7cfdcecc018611dd2ceeac140cb05a1dfc"
IMAGE="586c21078204827e0fab72cb539a3f0eef997fd52b4e88711a7c4897443c15e5"
BASE="https://data.binance.vision/data/futures/um"
START=1673395200000
END=1705363200000
DAY=86400000
SEED=D("50000")
MODE=("first complete UTC day",True,"next-open","0.001")
PERIOD="2023-01-11 00:00 UTC through 2024-01-16 00:00 UTC exclusive"
EVIDENCE="fmz-round90-4098-native-trend-evidence.json"
PRIMARY="fmz-round90-4098-native-trend.json"


def sha(file):
    with (ROOT/file).open("rb") as handle:
        return hashlib.file_digest(handle,"sha256").hexdigest()


def read(file):
    return json.loads((ROOT/file).read_bytes())


def write(file,data):
    (ROOT/file).write_text(json.dumps(data,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")


def epoch(date):
    return int(datetime.fromisoformat(date).timestamp()*1000)


def source_checks():
    assert sha("source4098.md")==SOURCE and sha("publisher4098.png")==IMAGE
    source=(ROOT/"source4098.md").read_text(encoding="utf-8")
    timeframes=("1m","5m","15m","1h","4h","1d")
    signals=("rsi7","rsi14","stoch","stochrsi","cci")
    assert (len(re.findall(r"^\w+_Use_(?:1m|5m|15m|1h|4h|1d)\s+= input\(false",source,re.M)),
            len(re.findall(r"^\w+_Raising_(?:1m|5m|15m|1h|4h|1d)\s+= input\(false",source,re.M)))==(30,30)
    for tf in timeframes:
        assert re.search(rf"^    bool_{tf} = false$",source,re.M)
        assert re.search(rf"^bool_{tf} := rsi7_{tf}_logic and rsi7_{tf}_raisinglogic and",source,re.M)
        for gate in signals:
            for suffix in ("logic","raisinglogic"):
                assert re.search(rf"^{gate}_{tf}_{suffix}\s+= true",source,re.M)
    assert re.search(r"^pc_Use\s+= input\(false",source,re.M)
    assert all(text in source for text in (
        "testPeriod() => true",'orderType = "LongsOnly"', "buy==1 and (barstate.isconfirmed or barstate.ishistory) and isLong and not longClose",
        "last_high >= last_open_longCondition + last_open_longCondition * tp", "low_ <= last_high - last_high * ttp",
        "low_ <= last_open_longCondition - last_open_longCondition * sl", 'input(1.0, "Take Profit (%)"',
        'input(3.0, "Stop Loss (%)"', 'input(0.0, "Trailing Profit (%)"', 'input(false, "Trailing Stop")',
        'strategy.entry("Long", 1, when=longCondition)', 'strategy.close("Long", when=longClose )'))
    assert re.search(r"^sell\s+= false",source,re.M)
    return {"enabled_strategy_indicator_switches":0,"local_shadow_declarations":6,"source_reset_kept":True}


def closed_metrics(trades,fee_rate):
    values=[(D(r["gross"]),(D(r["open_price"])+D(r["close_price"]))*fee_rate,D(r["funding"])) for r in trades]
    gross,fees,funding=map(sum,zip(*values))
    tracks=[[g for g,f,u in values],[g-f for g,f,u in values],[g-f+u for g,f,u in values]]
    dd=[]
    wins=[]
    for moves in tracks:
        capital=peak=SEED
        max_dd=D(0)
        for move in moves:
            capital+=move
            peak=max(peak,capital)
            max_dd=max(max_dd,peak-capital)
        dd.append(max_dd)
        wins.append(sum(i>0 for i in moves))
    return {"trades":len(trades),"unsettled":0,"gross_wins":wins[0],"fee_wins":wins[1],"net_wins":wins[2],
            "gross":gross,"fees":fees,"after_fees":gross-fees,"execution":D(0),"funding":funding,"net":gross-fees+funding,
            "gross_dd":dd[0],"fee_dd":dd[1],"net_dd":dd[2],"net_dd_pct":dd[2]/SEED}


def second_tape(symbol,trade_rows):
    native=read(f"{symbol}-native-swap.json")
    hours={r[0]:tuple(D(v)/D(10)**native["detail"]["quotePrecision"] for v in r[1:5]) for r in native["data"]}
    def resolve(until):
        t=START
        output=[]
        while t+DAY<until:
            decision_end=t+DAY
            candles=[hours[i] for i in range(t,decision_end,3600000)]
            anchor=candles[-1][3]
            hi=max(i[1] for i in candles)
            close_signal=decision_end
            output.append((decision_end,"entry",hours[decision_end][0]+D(".001")))
            while close_signal+DAY<until:
                candles=[hours[i] for i in range(close_signal,close_signal+DAY,3600000)]
                hi=max(hi,*(i[1] for i in candles))
                low=min(i[2] for i in candles)
                close_signal+=DAY
                if hi-anchor>=anchor/100 or anchor-low>=3*anchor/100:
                    output.append((close_signal,"close",hours[close_signal][0]-D(".001")))
                    break
            else:
                break
            t=close_signal+DAY
        return output
    expected=[(epoch(row[k]),s,D(row[f"{k}_price"])) for row in trade_rows for k,s in [("open","entry"),("close","close")]]
    actual=resolve(END)
    assert [(a,b) for a,b,c in expected]==[(a,b) for a,b,c in actual],symbol
    delta_legs=[(datetime.fromtimestamp(a/1000,UTC).isoformat(),b,str(v-w)) for (a,b,v),(_,_,w) in zip(actual,expected) if v!=w]
    prefixes={}
    for d in (7,31,90,150,210,270,330,370):
        until=START+d*DAY
        test=resolve(until)
        assert test==[row for row in actual if row[0]<until]
        prefixes[str(d)]=len(test)
    return {"orders":len(actual),"clock_exact_on_fmz_feed":True,"exact_price_legs":len(actual)-len(delta_legs),
            "price_delta_fmz_minus_binance":delta_legs,"causal_prefix_fills":prefixes}


def asset_inputs(fills,cash,download,sym):
    records={}
    for name,digest in (fills["archive_sha256"] | cash["archive_hashes"]).items():
        if name in download:
            url=download[name]["url"]
            assert download[name]["sha256"]==digest
        elif name.endswith(".json"):
            raise AssertionError(name)
        elif name.startswith("mark"):
            interval="1h" if "-1h-" in name else "1m"
            clean=name[name.index(f"{sym}-{interval}-"):]
            category="daily" if "2023-02-24" in name else "monthly"
            url=f"{BASE}/{category}/markPriceKlines/{sym}/{interval}/{clean}"
        elif "-fundingRate-" in name:
            url=f"{BASE}/monthly/fundingRate/{sym}/{name}"
        else:
            url=f"{BASE}/monthly/klines/{sym}/1h/{name}"
        records[name]={"sha256":digest,"url":url}
    for suffix in ("native-swap.json","native-index.json"):
        name=f"{sym}-{suffix}"
        records[name]=download[name]
        assert sha(name)==records[name]["sha256"]
    return records


def main():
    checks=source_checks()
    cash=read("cash4098.json")
    fills=read("native4098.json")
    downloaded=read("data4098.json")
    raster=read("raster4098.json")
    assert [(x["phase_hours"],x["days_seen"],x["diffs"]) for x in raster["best"]]==[(15,370,0),(16,370,0),(17,370,0)]
    results=[]
    detail={}
    for symbol,asset in cash.items():
        trades=asset["portable_selected"]["trades"]
        assert len(trades)==(109 if symbol=="BTCUSDT" else 114)
        assert not asset["time_bin_tail"]
        source_replay=next(row for row in fills[symbol]["models"] if tuple(row[k] for k in ("mode","source_cooldown","fill_policy","price_offset"))==MODE)
        expected_cut=[row for row in source_replay["ledger"] if row["signal_complete_ms"]<END]
        assert [r["signal_complete_ms"] for r in expected_cut]==[epoch(row[k]) for row in trades for k in ("open","close")]
        path_check=second_tape(symbol,trades)
        sums=closed_metrics(trades,D(".0005"))
        native=closed_metrics(trades,D(".0001"))
        assert native["fees"]==D(asset["fees_no_valuation"]) and native["gross"]==D(asset["gross_market"])
        if symbol=="BTCUSDT":
            assert (native["trades"],native["gross"],native["fees"])==(109,D("13626.282"),D("651.76331"))
            assert sum(len(row["funding_events"]) for row in trades)==453
        assert sums["funding"]==D(asset["portable_selected"]["funding"])
        results.append({
            "id":4098,"market":symbol,"group":"FMZ native BTC replay timing · common modeled taker fees",
            "period":PERIOD,"exit":"Completed daily source 1% peak or 3% stop signal, followed by next UTC open; no forced exit",
            "interval":"1d","archive_interval":"1h","currency":"USDT",
            **{k:float(v) if isinstance(v,D) else v for k,v in sums.items()},
        })
        portable_ledger=[]
        for trade in trades:
            common_fee=(D(trade["open_price"])+D(trade["close_price"]))*D(".0005")
            gross=D(trade["gross"])
            funding=D(trade["funding"])
            assert D(trade["net"])==gross-D(trade["fees"])+funding
            portable_ledger.append({
                **{key:val for key,val in trade.items() if key not in ("fees","net")},
                "publisher_basis_fee":trade["fees"],"publisher_basis_net_with_public_funding":trade["net"],
                "common_fee":common_fee,"common_after_fees":gross-common_fee,"common_net":gross-common_fee+funding,
            })
        assert sum(r["common_net"] for r in portable_ledger)==sums["net"]
        detail[symbol]={
            "alternate_eth":symbol=="ETHUSDT",
            "agreement_with_independent_publisher_data_feed":path_check,
            "source_signal_reasons":Counter(row["reason"] for row in expected_cut if row["side"]=="close"),
            "market_archives":asset_inputs(fills[symbol],asset,downloaded,symbol),
            "published_fill_fee_model_with_public_funding":native,
            "portable_comparable_cost_model":sums,
            "funding_comparison":asset["comparisons"],
            "official_minute_mark_gaps":asset["official_minute_mark_gaps"],
            "official_and_publisher_rate_timestamp_matches":asset["funding_rate_rows_agree_or_small"]["paired"],
            "official_and_publisher_rounded_rates_differ":len(asset["funding_rate_rows_agree_or_small"]["different"]),
            "closed_trade_ledger":portable_ledger,
        }
        print(symbol,len(trades),sums["net_wins"],sums["gross"],sums["fees"],sums["funding"],sums["net"],sums["net_dd"])
    difference=D("11860.637448914")-detail["BTCUSDT"]["published_fill_fee_model_with_public_funding"]["net"]
    assert abs(difference)<D(".10")
    write(EVIDENCE,{
        "id":4098,"name":"Multi-Timeframe Trend Tracking Strategy",
        "classification":"Source-derived matched publisher historical lifecycle and explicit ETH transfer. Daily exposure plot and aggregate fill totals validate the scoped defaults.",
        "sources":{"fmz":"https://www.fmz.com/strategy/439199",
            "pinned_source":"https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%A4%9A%E6%97%B6%E9%97%B4%E6%A1%86%E6%9E%B6%E8%B6%8B%E5%8A%BF%E8%BF%BD%E8%B8%AA%E7%BB%84%E5%90%88%E4%BF%A1%E5%8F%B7%E7%AD%96%E7%95%A5Multi-Timeframe-Trend-Tracking-Strategy.md",
            "publisher_receipt":"https://www.fmz.com/upload/asset/16b784a24e2c97c28cb.png",
            "possible_tradingview_indicator_lineage":"https://it.tradingview.com/script/9SApUbVK-Intellitrader-Buy-Random-BACKTESTER/",
            "source_cited_tradingview_strategy_lineage":"https://www.tradingview.com/script/rXUyR3VK-APEX-Tester-Buy-Sell-Strategies-Basic/",
            "source_cited_trade_engine_author":"JustUncleL",
            "fmz_order_rules":"https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching",
            "binance_funding_fields":"https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History"
        },
        "publication":{"initial_usdt":50000,"chart_period":"1d","contracts":"Binance USD-M BTCUSDT perpetual; fixed 1 BTC",
            "source_sha256":SOURCE,"publisher_png_sha256":IMAGE,"printed_order_events":218,
            "gross":"13626.282","commissions":"651.76331","ending_margin":"0","ending_position_pnl":"0","estimated_profit_reported":"11860.637448914",
            "marked_dd_pct_reported":"10.996","publisher_minus_modeled_native_basis_return_usdt":difference,
            "published_return_residual_after_native_fees_usdt":"-1113.881241086","bounded_daily_raster":raster},
        "implementation":{"archived_source_checks":checks,"first_complete_utc_signal_ms":START,
            "exclusive_last_complete_utc_execution_boundary_ms":END,"partial_terminal_bar_end_utc":"2024-01-16T16:00:00+00:00",
            "closed_bar_decisions":"All 30 filter enables and the price-change enable are off. The six nested Boolean declarations leave the outer calculated gates true. Buy is true whenever the long state is flat and the one-bar post-close gate has cleared.",
            "risk_rule":"Reference the decision bar close and running high accumulated from the signal day. After entry, route a market close on the completed day when running high reaches 101% of reference or daily low reaches or drops below 97%. The take-profit trailing offset is zero.",
            "causality":"Orders use the next full UTC daily open. Opening-day decision cannot close itself. Both partial boundary candles are omitted from execution. The source clock is verified with monthly PNG ticks and all readable exposure samples.",
            "adverse_execution":"The venue archived daily open plus 0.001 on each purchase and minus 0.001 on each sale reproduces publisher gross and commissions. This recovers a simulation convention smaller than the venue tick. This adverse adjustment is already reflected in gross.",
            "capital_policy":"Each trade stays at one base unit following source and publisher evidence for BTC. ETH explicitly transfers the rule without selecting parameters against ETH returns. Both start at 50,000 USDT. Workbook drawdown uses closed equity and its percent uses the initial capital denominator.",
            "fees":"Workbook common modeled taker rate is 5 bps per side. Published-equivalent 1 bps per side appears separately.",
            "funding_policy":"Binance settled rate events and exchange mark open of containing UTC minute. Missing 2023-02-24 official minute marks use checksummed hourly exchange archive. At midnight prior exposure remains for the first two seconds based on publisher asset update, with timestamp ordering treated as inferred. A credit is minus the signed rate times mark price times one long base unit. FMZ and alternate clock, mark and rate comparisons are preserved.",
            "limitations":"The exact mixed-version Pine compiler and original saved deployment parameters beyond the confirmed witness remain unavailable. Native estimated returns and modeled funding leave a 0.10 USDT attribution difference that remains unassigned. Native marked drawdown is reported separately. ETH has no publisher receipt."
        },
        "markets":detail,"results":results,
        "artifacts":{n:sha(n) for n in ("fetch4098.py","state4098.py","cash4098.py","raster4098.py","assemble4098.py","data4098.json","native4098.json","cash4098.json","raster4098.json","reproduce4098.md")}
    })
    digest=sha(EVIDENCE)
    write(PRIMARY,{
        "classification":"Verified source-derived BTC and ETH closed lifecycle with documented archive and costs, including exact author BTC chronology, aggregate gross and simulator commissions.",
        "coverage":[[4098,"Tested · native BTC order-path witness and comparable ETH replay",
            "All 370 readable publisher exposure samples match the 109-roundtrip BTC replay, with exact 218 events, 13626.282 USDT gross and 651.76331 USDT native simulator fees. ETH completes 114 disclosed same-parameter trades. Both first-party data feeds agree on the order sequences. The modeled native return differs by less than 0.10 USDT."]],
        "results":results,"source_report":EVIDENCE,"source_report_sha256":digest,"verifier":"assemble4098.py"
    })
    print("EVIDENCE",digest,"COMPANION",sha(PRIMARY))


if __name__=="__main__":
    main()
