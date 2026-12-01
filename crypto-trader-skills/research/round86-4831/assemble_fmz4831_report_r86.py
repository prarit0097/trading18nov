"""Publish independently checked R86 FMZ #4831 historical model receipts."""
from datetime import datetime,UTC
from decimal import Decimal as D
import json
from pathlib import Path
from urllib.parse import urlencode
from verify_fmz4831_prints_r86 import ROOT,START,STOP,HOUR,get_bars,sha

MAIN="fmz-round86-4831-liquidity.json"
EVIDENCE="fmz-round86-4831-liquidity-evidence.json"
SOURCE_SHA="aea6cbe32ca87c86604b0831b8689898aa726b120d9ff1e7b302a10df6b61340"
R32_SHA="a453d9ed661e5bf2040b30141b1fa4487bee922b57bab77750b197302a2b7965"
PINE_SHA="6c4ad673c8a78e3d31d40ae66908d86423c209fc92d52930c0c6f55853fafcda"
INITIAL=D(50000)
RATE=D("0.0005")
FUND_HOURS=8*HOUR
SOURCE_PAGE="https://www.fmz.com/lang/en/strategy/488896"


def read(name):
    return json.loads((ROOT/name).read_bytes())


def write(name,data):
    (ROOT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")


def stamp(ts):
    return datetime.fromtimestamp(ts/1000,UTC).isoformat()


def capture(name,url):
    return {"name":name,"sha256":sha(ROOT/name),"url":url}


def original():
    assets=[]
    for n,h,u in (
        ("author-sim-1.png","c46b6c48d0023991822f7ac2d676ab0ac85e7e8354c6fe9943218d09ed7a94e0","https://www.fmz.com/upload/asset/2d91e893e924c99d5bcdf.png"),
        ("author-sim-2.png","28272796fd45ec41b8c8a3d51823988bc2bd28c8e535f877ccbd2b81ace826dd","https://www.fmz.com/upload/asset/2d7f42cfe1e5b2dd7a112.png"),
    ):
        obj=capture(n,u)
        assert obj["sha256"]==h
        assets.append(obj)
    qty,margin,gross,fee,fund,mark,pnl,wallet,total=map(D,("32.155","6069.159785","19350.32494","8556.54353057","-134.89944806","1839.22","1551.47875","54589.72217637","12210.36071137"))
    entry=mark+pnl/qty
    assert entry==D("1887.47")
    assert qty*entry/margin==D(10)
    assert INITIAL+gross-fee+fund-margin==wallet
    assert gross-fee+fund+pnl==total
    h,path=get_bars("ETHUSDT","2025-03","1h")
    last=h[STOP-HOUR]
    displayed=[D(v) for v in ("1844.49","1848.42","1832.32","1839.22","176541.99")]
    assert list(last[:4])+[last[4].quantize(D(".01"))]==displayed
    end_hour=STOP-HOUR
    candidates=[t for t,row in h.items() if end_hour-30*HOUR<t<end_hour and row[0]==entry]
    assert candidates==[1743228000000] and h[candidates[0]-HOUR][3]==entry
    return {"capture":assets,"initial_free_usdt":str(INITIAL),"host_events_displayed":517,"terminal_position":"short",
            "terminal_quantity_eth":str(-qty),"terminal_mark_price":str(mark),"terminal_entry_price_from_pnl":str(entry),
            "terminal_entry_candidate_market_hour_utc":stamp(candidates[0]),"terminal_margin_usdt":str(margin),
            "leverage_from_initial_notional_over_margin":10,"realized_platform_closeout_pnl_usdt":str(gross),
            "observed_aggregate_commission_usdt":str(fee),"observed_signed_funding_usdt":str(fund),"terminal_unrealized_pnl_usdt":str(pnl),
            "terminal_free_usdt":str(wallet),"total_marked_pnl_usdt":str(total),"terminal_local_display":"2025-03-29T23:00:00",
            "matched_market_utc_hour_open":stamp(end_hour),"matched_market_ohlcv":list(map(str,last)),
            "inferred_browser_offset_hours":8,"scope":"Original ETH author account snapshot and observed non-flat finish. Aggregate components plus open margin exactly reconcile. No fill list, detailed fee rates or original verified win rate. Native screenshot outcome is not promoted as the scored model."}


def funding_rates(market):
    file=f"{market}-funding-origin-window.json"
    hist=read(file)
    rates={}
    for r in hist:
        assert r["symbol"]==market and r["markPrice"]
        raw=r["fundingTime"]
        t=raw//FUND_HOURS*FUND_HOURS
        assert 0<=raw-t<=30 and t not in rates
        rates[t]={"rate":r["fundingRate"],"mark":r["markPrice"],"submitted_event_ms":raw}
    assert sorted(rates)==list(range(START,STOP+1,FUND_HOURS))
    select={t:r for t,r in rates.items() if START<=t<STOP}
    uri="https://fapi.binance.com/fapi/v1/fundingRate?"+urlencode(dict(symbol=market,startTime=START,endTime=STOP,limit=1000))
    return select,capture(file,uri)


def charge(rates,qty,a,b,pre_open=True):
    out=[]
    for t,r in rates.items():
        held=a<t<=b if pre_open else a<=t<b
        if held:
            cash=-qty*D(r["rate"])*D(r["mark"])
            out.append({"event_ms":t,"event_utc":stamp(t),"actual_archive_ms":r["submitted_event_ms"],
                        "funding_rate":r["rate"],"mark_price":r["mark"],"nominal_cashflow_usdt":str(cash)})
    return sum((D(r["nominal_cashflow_usdt"]) for r in out),D(0)),out


def drawdown(levels):
    peak=INITIAL
    loss=ratio=D(0)
    for equity in levels:
        peak=max(peak,equity)
        loss=max(loss,peak-equity)
        ratio=max(ratio,(peak-equity)/peak)
    return loss,ratio


def path(returns):
    balance=INITIAL
    for ret in returns:
        balance+=ret
        yield balance


def market_case(symbol,model,whole,repairs):
    primary=model["runs"][0]
    assert primary["name"]=="hourly-local-basis"
    assert primary["outputs"]==model["runs"][2]["outputs"]==model["runs"][-1]["outputs"]
    assert not any(x["id"]=="Margin Call" for x in primary["outputs"]["orders"])
    raw_fills_count=len(whole["fills"])
    assert repairs["exact_orders_match"]==raw_fills_count
    rates,api=funding_rates(symbol)
    counts=whole["counts"]
    opened_count=sum(bool(D(x["opened"])) for x in whole["fills"])
    assert opened_count==whole["source_full_size_formula_match_count"]
    assert D(whole["checked_margin_headroom_minimum"])>D(35000)
    assert sum(counts.values())==raw_fills_count
    # Four repaired candle hours have no effect on broker outputs. All orders in the selected run are market-open fills.
    assert all(row["reference"]=="hourly archive open" for row in whole["fills"])

    by_hour={}
    timing_sensitivity=D(0)
    gross,fee,after,funding,net=[],[],[],[],[]
    all_legs=[]
    for r in whole["closed"]:
        ep,xp,qty=D(r["entry_price"]),D(r["exit_price"]),D(r["qty"])
        g=(xp-ep)*qty
        f=(ep+xp)*abs(qty)*RATE
        assert str(g)==r["gross"] and str(f)==r["fee"] and str(g-f)==r["after_fees"]
        a,b=r["entry_clock_ms"],r["exit_clock_ms"]
        debit,rs=charge(rates,qty,a,b)
        alternate,_=charge(rates,qty,a,b,False)
        timing_sensitivity+=alternate
        for fd in rs:
            tm=fd["event_ms"]
            by_hour[tm]=by_hour.get(tm,D(0))+D(fd["nominal_cashflow_usdt"])
        gross.append(g)
        fee.append(f)
        after.append(g-f)
        funding.append(debit)
        net.append(g-f+debit)
        all_legs.append({**r,"funding":str(debit),"funding_after_fill_tie_control":str(alternate),
                         "settlement_rows":rs,"net":str(g-f+debit)})

    open_funding=D(0)
    holds=[]
    for order in whole["unsettled"]:
        f,receipts=charge(rates,D(order["qty"]),order["clock"],STOP)
        open_funding+=f
        for fd in receipts:
            tm=fd["event_ms"]
            by_hour[tm]=by_hour.get(tm,D(0))+D(fd["nominal_cashflow_usdt"])
        holds.append({**order,"funding":str(f),"settlement_rows":receipts})
    assert len(holds)==1
    # Direct position after the previous bar is an independent check at each funding cut.
    qty_changes={}
    for f in whole["fills"]:
        t=f["clock_ms"]
        side=f["source_id"]
        qty_changes.setdefault(t,[]).append(f)
    qty=D(0)
    market_receipt=D(0)
    daily_receipts={}
    curves=[]
    for e in primary["outputs"]["equity"]:
        t=START+e["barIndex"]*HOUR
        if t in rates:
            r=rates[t]
            funding_cash=-qty*D(r["rate"])*D(r["mark"])
            market_receipt+=funding_cash
            assert abs(funding_cash-by_hour.get(t,D(0)))<D("0.000000001")
            daily_receipts[t]=str(funding_cash)
        for f in qty_changes.get(t,[]):
            name=f["source_id"]
            if name in ("Enter Long","Buy","BUY"):
                qty+=D(f["qty"])
            elif name in ("Enter Short","Sell","SELL"):
                qty-=D(f["qty"])
            else:
                qty-=D(f["qty"]) if qty>0 else -D(f["qty"])
        curves.append(D(str(e["equity"]))+market_receipt)
    assert qty==D(holds[0]["qty"])
    assert abs(market_receipt-sum(funding)-open_funding)<D("0.000000001")
    dd_g,_=drawdown(path(gross))
    dd_f,_=drawdown(path(after))
    dd_n,peakratio=drawdown(path(net))
    marked,mark_ratio=drawdown(curves)
    assert sum(net)==sum(after)+sum(funding)
    result={"id":4831,"market":symbol,"group":"FMZ Pine Compat · publisher-clocked 50,000 USDT and 10% margin",
            "period":"2024-12-31 16:00 UTC to 2025-03-29 16:00 UTC exclusive","exit":"Archived directional reversal or named close",
            "interval":"1h","archive_interval":"1h","currency":"USDT","trades":len(net),"unsettled":len(holds),
            "gross_wins":sum(x>0 for x in gross),"fee_wins":sum(x>0 for x in after),"net_wins":sum(x>0 for x in net),
            "gross":float(sum(gross)),"fees":float(sum(fee)),"after_fees":float(sum(after)),"execution":0.0,
            "funding":float(sum(funding)),"net":float(sum(net)),"gross_dd":float(dd_g),"fee_dd":float(dd_f),
            "net_dd":float(dd_n),"net_dd_pct":float(dd_n/INITIAL)}
    detail={"result":result,"full_ledger":all_legs,"terminal_unsettled_positions":holds,
            "terminal_funding_in_open_positions":str(open_funding),"terminal_model_mark":whole["terminal_mark"],
            "terminal_marked_equity_net":str(curves[-1]),"marked_net_drawdown_usdt":str(marked),
            "marked_net_drawdown_fraction_of_prior_peak":str(mark_ratio),"closed_net_drawdown_fraction_of_prior_peak":str(peakratio),
            "source_receipts":model["sources"]+[api],"verified_event_counts":counts,"verified_debit_schedule":daily_receipts,
            "source_quantity_matches":opened_count,"verified_minimum_model_margin_headroom_usdt":whole["checked_margin_headroom_minimum"],
            "unconditional_short_gate_conflicts":whole["unconditional_prefix_short_gate_misses"],"closed_funding_after_fill_boundary_control":str(timing_sensitivity),
            "full_hour_minute_and_trade_repair_equivalence":repairs,
            "runtime_comparison_cases":[{"case":x["name"],"events":len(x["outputs"]["orders"]),"closed":len(x["outputs"]["trades"]),
                       "fees_only_closed_pnl":sum(t["profit"] for t in x["outputs"]["trades"]),"end_position":x["outputs"]["position"][-1]} for x in model["runs"]],
            "runtime_source_sha256":primary["source_sha256"]}
    print(symbol,result,"marked",detail["terminal_marked_equity_net"],"end funding",str(open_funding),flush=True)
    return result,detail


def main():
    repairs=read("fmz4831-raw-repair-control.json")
    records=read("fmz4831-r86-replay.json")
    checks=read("fmz4831-r86-independent-books.json")
    results=[]
    details={}
    for market,model in records.items():
        a,b=market_case(market,model,checks[market],repairs[market])
        results.append(a)
        details[market]=b
    resolution=read("fmz4831-trades-crosscheck.json")
    agg=read("fmz4831-aggTrades-crosscheck.json")
    assert len(resolution)==4 and len(agg)==4
    archive_links={}
    for r in [*resolution,*agg]:
        name=r["print_file"]
        market,kind,*_=name.split("-")
        assert sha(ROOT/name)==r["print_sha256"]
        archive_links[name]=f"https://data.binance.vision/data/futures/um/daily/{kind}/{market}/{name}"
    source=original()
    saved={
       "strategy_id":4831,
       "classification":"Independently reconciled historical portable model, original FMZ P&L and account scope preserved separately",
       "archived_source_sha256":SOURCE_SHA,"prior_round32_sha256":R32_SHA,"portable_pine_engine_sha256":PINE_SHA,
       "source_page":capture("fmz-public-strategy.html",SOURCE_PAGE),"original_fmz_run":source,
       "data_adjudication":{"archival_ohlcv_disagreements":4,"individual_raw_trades":resolution,"aggregated_tape":agg,"archive_urls":archive_links},
       "portfolio_model":{
           "initial":50000,"initial_quote_currency":"USDT","margin_required_pct":10,
           "calendar":"Bounds converted from exact publisher local date evidence using UTC+08. Decision calendar also uses UTC+08 in primary. UTC decision calendar replays on the same UTC period as alternative.",
           "source_adjustments":"Transplant the inline Pine v6 directive and declaration ahead of the original two prefix orders. Keep all six entry sites. Set 50,000 starting capital and 10% margin, plus the declared portable fee model. No forced terminal close.",
           "commission_per_fill_pct":0.05,"slippage_ticks":0,
           "cost_scope":"Use Binance documented regular taker rate for the portable market-open fills. Deduct actual public funding rate times archived mark and signed held quantity at the scheduled UTC funding time. Terminal residual is marked separately. Funding is a paid/received cash ledger alongside strategy sizing, with no feeding it back into the strategy cash rule.",
           "evaluation_scope":"Synthetic historical next-bar open order model. It does not use exchange liquidity from the missing complete original order history. All observed positions in the modified host scenario retained positive margin headroom even at conservative hourly extrema. Terminal holdings are excluded from closed-trade results.",
           "drawdown_scope":"Score closed-lot equity drawdown as maximum peak-to-trough loss in USDT, and ratio to initial 50,000. Detail also records marked hourly equity including funding and peak-based percent.",
           "funding_clock":"Immutable venue archive marks. Primary funds the prior position immediately before same-hour market fills. Exact UTC cutoff is the verified clock. Alternative same-hour settlement after fills is recorded for closed lots."
       },
       "sources":{
           "fmz_margin_mechanism":"https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching",
           "fmz_pine_strategy_clock":"https://www.fmz.com/doc/9293",
           "tradingview_conditional_call_history":"https://www.tradingview.com/pine-script-docs/errors/CW10003/",
           "binance_public_regular_futures_commissions":"https://www.binance.com/en-AU/support/faq/detail/360033544231",
           "binance_funding_api":"https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History"
       },
       "receipts":{p:sha(ROOT/p) for p in ("fmz4831-r86-replay.json","fmz4831-r86-independent-books.json","fmz4831-raw-repair-control.json")},
       "markets":details,
    }
    write(EVIDENCE,saved)
    write(MAIN,{"classification":"Verified portable replay with original FMZ host evidence and separately marked terminal lots",
                "coverage":[[4831,"Tested · host capital and 10% margin verified",
                  "FMZ screenshots establish 50,000 USDT seed, 10x margin and UTC+08 terminal market clock. Independent FIFO verifies 620 closed BTC/ETH lots, public funding and every fill. Native quote hierarchy discrepancies are resolved by trade-print controls. One residual per market is marked separately. Original simulator fees and order ledger remain distinct."]],
                "results":results,"source_report":EVIDENCE,"source_report_sha256":sha(ROOT/EVIDENCE),"verifier":Path(__file__).name})
    for n in (MAIN,EVIDENCE,Path(__file__).name):
        print(sha(ROOT/n),n)

if __name__=="__main__":
    main()
