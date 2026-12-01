from bisect import bisect_right
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from pathlib import Path
import hashlib
import json
from PIL import Image
import re
import sys
sys.dont_write_bytecode=True

from model3820 import ROOT, M, M10, TICK_Q, e, utc, md, readzip, probes, signals, sim

SEED=D("50000")
START=e("2023-09-15T16:00:00")
END=e("2023-10-15T16:00:00")
DAY=86400000
BASE="https://data.binance.vision/data/futures/um/monthly"
SOURCE="4e407e082d7b28e5f7ea26218ec70894e0ad4e02c37398eda2de15d00ff7e337"
PNG="dbc6be188c1d38e9b3301343df64c065644ee13ad5cd27d1d024c948e4ba270a"
MAIN="fmz-round91-3820-equity-protector.json"
EVIDENCE="fmz-round91-3820-equity-protector-evidence.json"
SNAPSHOT_RETURN=D("472.3410534450013")


def verify_source():
    assert md(ROOT/"source3820.md")==SOURCE and md(ROOT/"publisher3820.png")==PNG
    s=(ROOT/"source3820.md").read_text(encoding="utf8")
    witnesses=(
        'initial_capital = 1000)','strategy.initial_capital = 50000','balance = strategy.netprofit + strategy.initial_capital',
        'if(floating<0 and abs(floating/balance)>equity_protector)',
        'equity_protector = input(1 ,type=input.float','strategy.close_all(equity_stopout, comment="equity sl"',
        '//strategy.close_all(equity_stopout2, comment="equity tp"',
        'strategy.entry("long",true,oca_name="a",when=longCondition and not is_open)',
        'strategy.entry("short",false,oca_name="a",when=shortCondition and not is_open)',
        'strategy.exit("exit_long","long",loss=stop, profit=target)',
        'strategy.exit("exit_short","short",loss=stop, profit=target)',
        'strategy.close("long",when=shortCondition)','strategy.close("short",when=longCondition)',
        'stop = atr*100000*input(1,"SL X")* multsl','target = atr*100000*input(1,"TP X")*multtp',
        'multtp = input(5','multsl = input(5','sma_source = input(title="Simple MA(Oscillator)", type=input.bool, defval=true)',
        'sma_signal = input(title="Simple MA(Signal Line)", type=input.bool, defval=true)',
        'length_bb = input(17','len_ema = input(10','overSold = input( 23 )','overBought = input( 72 )',
    )
    assert all(x in s for x in witnesses)
    active=[line for line in s.splitlines() if line.startswith('strategy.entry(')]
    assert len(active)==2 and all('size' not in line for line in active)
    return {"active_fixed_size_entry_lines":len(active),"saved_explicit_capital_assignment_usdt":50000,
            "legacy_declaration_capital_usdt":1000,"profit_equity_exit_enabled":False}


def raster(orders):
    im=Image.open(ROOT/"publisher3820.png").convert("RGB")
    assert im.size==(1747,1898)
    ticks=(106,215,323,431,540,648,757,865,973,1082,1190,1299,1407,1515,1624)
    assert tuple(x for x in range(27,1705) if im.getpixel((x,1804))==(204,214,235))==ticks
    x0=sum(ticks)/len(ticks)
    d0=len(ticks)-1
    pxday=sum((2*i-d0)*(x-x0) for i,x in enumerate(ticks))/sum((2*i-d0)**2 for i in range(len(ticks)))
    assert all(abs(x-(x0+pxday*(2*i-d0)))<.6 for i,x in enumerate(ticks))
    samples=[]
    clocks=[r[0] for r in orders]
    for i,t in enumerate(range(START,END,DAY)):
        x=round(x0+pxday*(i-d0)+15)
        long=im.getpixel((x,1680))
        short=im.getpixel((x,1700))
        assert long in ((160,164,239),(255,255,255)) and short in ((245,133,160),(255,255,255))
        rendered=1 if long==(160,164,239) else -1 if short==(245,133,160) else 0
        iorder=bisect_right(clocks,t+DAY-1)-1
        side=orders[iorder][1] if iorder>=0 else "exit"
        model={"long":1,"short":-1,"exit":0}[side]
        samples.append({"day_utc_plus_8":datetime.fromtimestamp(t/1000,timezone(timedelta(hours=8))).date().isoformat(),
                        "x":x,"rendered":rendered,"modeled":model})
    assert len(samples)==30 and all(r["rendered"]==r["modeled"] for r in samples)
    # The main price chart is six pixels per 10-minute bar. Its leg positions are independently anchored to
    # displayed 09:10, 14:10 and 19:10 (x=1080, 1260, 1440) and the known 23:50 close candle at x=1608.
    expected_x=1608-(END-M10-e("2023-10-14T23:10:00"))/M10*6
    assert expected_x==1008
    blues=[(x,y) for y in range(710,729) for x in range(1005,1012)
           if (lambda rgb: rgb[2]>=220 and rgb[0]<100 and rgb[1]<150)(im.getpixel((x,y)))]
    assert len(blues)>=10
    return {"daily_chart_px_per_day":pxday,"axis_tick_columns":ticks,"matched_full_days":30,"days":samples,
            "terminal_price_chart_terminal_entry_x":expected_x,"arrow_blue_pixel_count":len(blues)}


def cash_inputs(symbol):
    funding={}
    mark={}
    archive={}
    for m in ("2023-09","2023-10"):
        for kind,cat,interval in (("trade","klines","1m"),("mark","markPriceKlines","1m"),("funding","fundingRate","fundingRate")):
            name=f"{symbol}-{interval}-{m}.zip"
            local=("mark-" if kind=="mark" else "")+name
            url=f"{BASE}/{cat}/{symbol}/"+("1m/" if interval=="1m" else "")+name
            archive[local]={"url":url,"sha256":md(ROOT/local)}
            data=readzip(local)
            if kind=="mark":
                mark.update({int(r[0]):tuple(map(D,r[1:5])) for r in data if START<=int(r[0])<END})
            if kind=="funding":
                funding.update({int(r[0]):D(r[2]) for r in data if START<=int(r[0])<END})
    assert len(funding)==90
    assert len(mark)==(END-START)//M
    return funding,mark,archive


def fees(sell, buy, rate):
    return (sell+buy)*rate


def cost_ledger(orders,funding,mark):
    holdings=[(a[0],b[0],1 if a[1]=="long" else -1) for a,b in zip(orders[::2],orders[1::2])]
    holdings.append((orders[-1][0],END,1 if orders[-1][1]=="long" else -1))
    transfers={}
    for start,stop,d in holdings:
        transfers[start]=[]
        for stamp,rate in sorted(funding.items()):
            if start<stamp<=stop:
                anchor=stamp//M*M
                value=mark[anchor][0]
                transfers[start].append({"utc":utc(stamp),"raw_settlement_timestamp_ms":stamp,
                                         "signed_rate":rate,"minute_mark_open":value,"credit":-d*rate*value})
    ledger=[]
    for a,b in zip(orders[::2],orders[1::2]):
        op=D(str(a[2]))
        cl=D(str(b[2]))
        direction=1 if a[1]=="long" else -1
        gross=direction*(cl-op)
        native_fee=fees(op,cl,D(".0001"))
        charge=fees(op,cl,D(".0005"))
        signed_funding=sum((r["credit"] for r in transfers[a[0]]),D(0))
        ledger.append({"entry_utc":utc(a[0]),"exit_utc":utc(b[0]),"side":a[1],
                       "entry":op,"exit":cl,"exit_reason":b[3],"size_base_units":1,"gross":gross,
                       "native_basis_commission":native_fee,"native_basis_net_with_public_funding":gross-native_fee+signed_funding,
                       "common_modeled_commission":charge,"after_fees":gross-charge,"funding":signed_funding,
                       "net":gross-charge+signed_funding,"funding_events":transfers[a[0]]})
    tail=orders[-1]
    px=D(str(tail[2]))
    mark_open=mark[END-M][3]
    open_pnl=(mark_open-px)*(1 if tail[1]=="long" else -1)
    open_fee=px*D(".0005")
    open_funding=sum((v["credit"] for v in transfers[tail[0]]),D(0))
    terminal={"entry_utc":utc(tail[0]),"direction":tail[1],"entry":px,"base_units":1,"end_mark_last_minute_close":mark_open,
              "gross_marked":open_pnl,"common_open_fee":open_fee,"pub_equiv_open_fee":px*D(".0001"),
              "funding":open_funding,"marked_after_common_open_fee_and_funding":open_pnl-open_fee+open_funding,
              "hypothetical_margin_at_current_fmz_10pct":px*D(".1"),"funding_events":transfers[tail[0]]}
    return ledger,terminal


def metrics(ledger,tail):
    totals={k:sum(x[k] for x in ledger) for k in ("gross","common_modeled_commission","after_fees","funding","net")}
    wins={}
    drawdowns={}
    for field in ("gross","after_fees","net"):
        peak=equity=SEED
        dd=D(0)
        for trade in ledger:
            equity+=trade[field]
            peak=max(peak,equity)
            dd=max(dd,peak-equity)
        wins[field]=sum(trade[field]>0 for trade in ledger)
        drawdowns[field]=dd
    return {"trades":len(ledger),"unsettled":int(bool(tail)), "gross_wins":wins["gross"],"fee_wins":wins["after_fees"],"net_wins":wins["net"],
            "gross":totals["gross"],"fees":totals["common_modeled_commission"],"after_fees":totals["after_fees"],
            "execution":D(0),"funding":totals["funding"],"net":totals["net"],
            "gross_dd":drawdowns["gross"],"fee_dd":drawdowns["after_fees"],"net_dd":drawdowns["net"],
            "net_dd_pct":drawdowns["net"]/SEED}


def write(name,obj):
    (ROOT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf8",newline="\n")


def main():
    structural=verify_source()
    prior={}
    results=[]
    detail={}
    for symbol in ("BTCUSDT","ETHUSDT"):
        _,official,fmz=probes(symbol)
        primary=[(k,official[k]) for k in range(START,END,M10)]
        second=[(k,fmz[k]) for k in range(START,END,M10)]
        assert [x[1][:4] for x in primary]==[x[1][:4] for x in second]
        if symbol=="BTCUSDT":
            assert [k for k,bar in official.items() if bar[:4]==(26885.4,26888.6,26882.2,26885.6)]==[END-M10]
        rows=signals(primary,"first")
        alternate=signals(second,"sma")
        first=sim(rows,START,END,50000,"next",.001,.0001,"close")
        assert first==sim(alternate,START,END,50000,"next",.001,.0001,"close")
        assert first==sim(rows,START,END,50000,"next",.001,.0005,"fee-embedded")
        assert first[2]==1
        timeline=first[0]
        prefixes={}
        for offset in (400,800,1500,2500,3000,4000):
            cropped=signals(primary[:offset],"first")
            end=START+offset*M10
            assert sim(cropped,START,end,50000,"next",.001,.0001,"close")[0]==[r for r in timeline if r[0]<end]
            prefixes[str(offset)]=sum(r[0]<end for r in timeline)
        day_span=max(x[2] for x in rows)-min(x[3] for x in rows)
        min_bracket=min(x[5] for x in rows if x[5])*500000*TICK_Q[symbol]
        assert min_bracket>day_span
        small=sim(rows,START,END,1000,"next",.001,.0001,"close")
        funding,mark,archive=cash_inputs(symbol)
        ledger,tail=cost_ledger(timeline,funding,mark)
        m=metrics(ledger,tail)
        total_native_fee=sum(x["native_basis_commission"] for x in ledger)
        total_native_net=sum(x["native_basis_net_with_public_funding"] for x in ledger)
        assert m["gross"]-m["fees"]+m["funding"]==m["net"]
        if symbol=="BTCUSDT":
            assert (len(ledger),m["gross"],total_native_fee)==(5,D("526.790"),D("26.70066"))
            assert timeline[-1]==(e("2023-10-14T23:10:00"),"long",26850.901,"signal")
            assert len(timeline)==11
            assert len(small[0])>len(timeline)
            proof=raster(timeline[:-1])
            reported_residual=SNAPSHOT_RETURN-(m["gross"]-total_native_fee)
            difference=SNAPSHOT_RETURN-total_native_net
            assert abs(difference)<D(".02")
            available=SEED+SNAPSHOT_RETURN-tail["hypothetical_margin_at_current_fmz_10pct"]-tail["pub_equiv_open_fee"]+tail["funding"]
            assert available.quantize(D(".1"))==D("47783.8")
            prior={"market":"Binance USD-M BTCUSDT perpetual","reported_initial_usdt":50000,
                   "reported_closed_events":10,"reported_closed_gross":"526.79","reported_commission":"26.70066",
                   "reported_terminal_position_pnl":"0","reported_terminal_margin":"0","reported_end_free_usdt":"47783.8",
                   "reported_terminal_estimated_return":SNAPSHOT_RETURN,"reported_marked_dd_pct":"2.751",
                   "published_gross_minus_fees_residual":reported_residual,"publisher_return_minus_public_funding_close_basis":difference,
                   "reconstructed_close_basis_after_public_funding_and_native_fee":total_native_net,
                   "reconstructed_end_free_usdt_using_published_closed_return_and_late_open_adjustments":available,
                   "chart_terminal_display":"2023-10-15T23:50:00+08:00","matching_binance_utc":utc(END-M10),
                   "matching_ohlc":official[END-M10][:4],"graphics":proof,
                   "interpretation":"The earnings/position report contains five completed pairs and stays flat across the last two plotted daily samples. The price panel shows a late 1-BTC long entry. Starting with initial funds and the published estimated return, subtracting 10% margin, native-model entry fee and that long's public funding gives 47,783.817485 USDT, matching the rounded terminal status panel FreeUSDT. The published upper account summary and the status panel are compatible with different settlement cuts."}
        else:
            assert len(ledger)==6 and len(timeline)==13
        result={"id":3820,"market":symbol,"group":"FMZ publisher-date equity-protector replay · common taker fees",
                "period":"2023-09-15 16:00 UTC through 2023-10-15 16:00 UTC exclusive",
                "exit":"Opposite confirmation or active 1% loss protector, next 10m open","interval":"10m","archive_interval":"1m",
                "currency":"USDT",**{k:float(v) if isinstance(v,D) else v for k,v in m.items()}}
        results.append(result)
        stress_min=min(v[2] for v in mark.values())
        stress_max=max(v[1] for v in mark.values())
        seed_surplus=SEED-(stress_max-stress_min)-stress_max-max(m["net_dd"],D(0))-m["fees"]-abs(m["funding"])-D(1)
        assert seed_surplus>0
        detail[symbol]={"public_data":archive,"fmz_10m_market_response_sha256":md(ROOT/f"{symbol}-q-10m.json"),
                        "exact_compared_ohlc_bars":len(primary),"identical_first_seed_and_sma_seed_orders":len(timeline),
                        "causal_prefix_fills":prefixes,"source_atr_bracket_min_notional_move_per_unit":min_bracket,
                        "absolute_price_span":day_span,"stress_surplus_assuming_full_notional_at_worst_mark":seed_surplus,
                        "common_fee_protector_variant_order_path_identical":True,
                        "1000_usdt_diagnostic":{"first_closed_legs":[(utc(ts),side,px,reason) for ts,side,px,reason in small[0][:4]],
                                                "filled_events":len(small[0]),"closed_trades":len(small[0])//2,"gross":small[1]},
                        "source_50000_usdt_orders":[(utc(ts),side,px,reason) for ts,side,px,reason in timeline],
                        "closed_trade_ledger":ledger,"open_terminal_marked_separately":tail,"comparison_metrics":m,
                        "sum_closed_net_and_late_marked_open":m["net"]+tail["marked_after_common_open_fee_and_funding"]}
        print(symbol,m["trades"],m["net_wins"],m["gross"],m["fees"],m["funding"],m["net"],m["net_dd"],
              "open marked",tail["marked_after_common_open_fee_and_funding"])
    write(EVIDENCE,{
        "id":3820,"source":"Multifactor Dynamic Money Management Strategy","source_sha256":SOURCE,
        "source_repository_commit":"7853bb2bf262c4567ac238d3552d97f0e50cb801","screenshot_sha256":PNG,
        "links":{"original_open_source_author":"https://www.tradingview.com/script/l7ELtgmb-Full-strategy-AllinOne-with-risk-management-MACD-RSI-PSAR-ATR-MA/",
                 "fmz":"https://www.fmz.com/strategy/429479","publisher_receipt":"https://www.fmz.com/upload/asset/1efccebef172067cffb.png",
                 "fmz_pine_capital_and_order_settings":"https://www.fmz.com/doc/9293",
                 "official_funding_rate_timestamp":"https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History",
                 "official_archives":"https://github.com/binance/binance-public-data"},
        "authoritative_publication_evidence":prior,"source_analysis":structural,
        "scope":{"market":"Author Binance BTC USD-M, with a fixed same-rule ETH USD-M transfer","settlement_unit":"USDT",
                 "bar_clock":"Binance one-minute trade candles aggregated into left-aligned 10m UTC bars. Tested entry cutoff matches the author's UTC+8 publication calendar. Exact 4320 bars in each market. FMZ republished candles agree on all OHLC.",
                 "logic":"PSAR trend, 10 EMA cross of 17 SMA, 5 Wilder RSI threshold and 12/26/9 SMA MACD histogram sign. Opposite confirmation exits unless the protective exit is triggered. Active lone position gate prevents stacked entries. Native and alternate charge treatments agree on the completed order path.",
                 "capital":"Publisher proves 50,000 USDT as initial assets. The saved source redundantly assigns 50,000 after a 1,000 initializer inherited from original FX source. Round 40 strict literal portability defect still applies. The two capital paths are separately tested; the 50,000 source-derived path is constrained by publisher exact dates, amounts and commission.",
                 "risk_limits":"1% floating loss relative to seed plus realized balance triggers a market close at next open. Its threshold is not a guaranteed loss cap because opens may gap. The 2% equity TP and explicit dynamic order amount calls are commented out. Active bracket uses ATR times 500,000 minimum ticks on each side; throughout these scopes the minimum bracket exceeds the full archive price excursion.",
                 "fills":"Next 10m open of completed-bar order, fixed one base unit, 0.001 adverse adjustment per fill calibrated by exact publisher gross and commission. The adjustment is already embedded in gross. Closed rows preserve separately the pair and its fees/funding. Late exposures remain marked via public exchange data.",
                 "fees":"Common comparison 5 bps simulated per side. On BTC published closed totals reproduce exactly at 1 bp per side. ETH uses the same common basis and lacks a standalone publisher receipt.",
                 "funding":"Signed public Binance settled rates multiplied by the contemporaneous official one-minute mark open and signed base exposure. At exact execution boundary apply prior exposure, then fill; later raw milliseconds apply new exposure. Quote at settlement is modeled from public archive. The native cash difference remains reported without attributing the unexplained part.",
                 "drawdown":"Closed gross/fee/net equity drawdowns use high-water mark in USDT. Workbook percent divides by 50,000 seed, while publisher marked drawdown is a separate display. Both scopes retain an unclosed ending long and no synthetic liquidation."},
        "markets":detail,"results":results,
        "artifact_sha256":{name:md(ROOT/name) for name in ("fetch3820.py","model3820.py","verify3820.py","reproduce3820.md")}})
    checksum=md(ROOT/EVIDENCE)
    write(MAIN,{"classification":"Verified source-derived BTC closed cohort with author-clock corroboration and ETH transfer",
                "coverage":[[3820,"Tested · author-anchored equity protector and same-rule ETH transfer",
                              "Publisher's 50,000 initial funds, 30/30 position days, 10 closed legs, 526.79 USDT gross and 26.70066 USDT native commission reproduce on 10m Binance histories. Six closed ETH comparison trades and estimated fee/funding metrics are available, with one remaining long per market marked separately. Native estimated return has a distinct source-verified accounting caveat."]],
                "results":results,"source_report":EVIDENCE,"source_report_sha256":checksum,"verifier":"verify3820.py"})
    print("EVIDENCE",checksum,"COMPANION",md(ROOT/MAIN))


if __name__=="__main__":
    main()
