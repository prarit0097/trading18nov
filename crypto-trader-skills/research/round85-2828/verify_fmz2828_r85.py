"""Verify funded and fee-only metrics for the R85 portable Pine benchmark."""
from collections import deque
import csv
from datetime import datetime, UTC
from decimal import Decimal as D
from itertools import groupby
import json
from math import isclose
from pathlib import Path
from urllib.parse import urlencode
from zipfile import ZipFile
from PIL import Image
from replay_fmz2828_r85 import ROOT, DAY, HOUR, COHORT, RUNTIME_HASH, PINNED_MD, checksum, data, market_inputs, dt

EIGHT_HOURS = 8 * HOUR
INITIAL = D(50000)
STRATEGY = 2828
SCOPE = "2022-12-24 through 2023-12-05 UTC daily decisions, 45 day warmup"
MARKET_API = "https://fapi.binance.com/fapi/v1/fundingRate"
PUBLISHER = "https://www.fmz.com/lang/en/strategy/436501"
DOC_SHA = "9d705dcf6d9af84ed7afbc25e18c5d833aa5b0535f2bec43b54fdb01735581b8"
PLOT_SHA = "52c722a886cac4ad60c43f255f9ccc083f865a9ad496b43b626722f918834491"
REPORT = "fmz-round85-2828-rsi-rwma-evidence.json"
RESULTS = "fmz-round85-2828-rsi-rwma.json"


def read(path):
    return json.loads(path.read_bytes())


def relay(file, url):
    return {"filename": file.name, "sha256": checksum(file), "url": url}


def verify_indicators(chart, plots):
    gains, losses, true_ranges = [], [], []
    rsi = []
    atr = []
    ma = []
    prev = None
    for i, row in enumerate(chart):
        c, h, l = (row[x] for x in ("close", "high", "low"))
        true_ranges.append(h-l if prev is None else max(h-l, abs(h-prev), abs(l-prev)))
        if prev is not None:
            gains.append(max(c-prev, 0))
            losses.append(max(prev-c, 0))
        prev = c
        if i == 19:
            avg_range = sum(true_ranges)/20
        elif i > 19:
            avg_range = (avg_range*19+true_ranges[-1])/20
        atr.append(avg_range if i >= 19 else None)
        if i == 20:
            avg_gain, avg_loss = sum(gains)/20, sum(losses)/20
        elif i > 20:
            avg_gain = (avg_gain*19+gains[-1])/20
            avg_loss = (avg_loss*19+losses[-1])/20
        rsi.append(100-100/(1+avg_gain/avg_loss) if i >= 20 else None)
        if i >= 19:
            prices = [chart[i-j]["close"] for j in range(20)]
            ma.append(sum(prices[:4]+[1.3*c for c in prices[4:]])/(4+16*1.3))
        else:
            ma.append(None)
    roc = [(ma[i]/ma[i-20]-1)*100 if i>=39 else None for i in range(len(chart))]
    for d, name in ((rsi,"RSI"),(atr,"ATR"),(roc,"ROC")):
        for actual, expected in zip(plots[f"Diag {name}"],d,strict=True):
            assert (actual is None and expected is None) or (actual is not None and expected is not None and isclose(actual,expected,abs_tol=2e-10)), (name,actual,expected)
    return {"verified_rsi_points":sum(x is not None for x in rsi), "verified_atr_points":sum(x is not None for x in atr), "verified_roc_points":sum(x is not None for x in roc)}


def source_picture():
    p = ROOT / "fmz-author-plot.png"
    assert checksum(p) == PLOT_SHA
    im = Image.open(p).convert("RGB")
    assert im.size == (1749,1890)
    linear = []
    for side, c in (("long",(160,164,239)),("short",(245,133,160))):
        xs = [x for x in range(27,1707) if sum(im.getpixel((x,y))==c for y in range(1646,1716))>=18]
        for _, group in groupby(enumerate(xs), key=lambda t:t[1]-t[0]):
            coords = [v for _,v in group]
            if len(coords)>4:
                linear.append([coords[0],coords[-1],side])
    linear.sort()
    assert linear == [[128,133,"long"],[401,413,"short"],[426,557,"long"],[903,1173,"long"]]
    positions = []
    for x in (60,300,422,760,1390):
        pos = [y for y in range(1400,1560) if im.getpixel((x,y))==(124,181,236)]
        assert pos
        positions.append([x,(min(pos)+max(pos))/2])
    changes = [b[1]<a[1] for a,b in zip(positions,positions[1:])]
    assert changes == [True,False,True,False]

    q = ROOT / "BTCUSDT-1m-2023-12-05.zip"
    assert checksum(q) == q.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    with ZipFile(q) as ar:
        n, = ar.namelist()
        raw = csv.reader(ar.read(n).decode().splitlines())
        series = [[int(s[0]), *map(D, s[1:6])] for s in raw if s[0].isdigit()]
    assert len(series) == 1440
    ends = series[:21*60+30]
    matched = [ends[0][1], max(s[2] for s in ends), min(s[3] for s in ends), ends[-1][4], sum(s[5] for s in ends)]
    assert matched == [D("41993.10"),D("44191.60"),D("41393.50"),D("43819.60"),D("496404.376")]
    gross, commission, total = map(D,("4528.2983890000005","41.706641007","3558.7667807260004"))
    assert (100*total/INITIAL).quantize(D(".001")) == D("7.118")
    return {
        "first_party_results_screenshot": relay(p,"https://www.fmz.com/upload/asset/1234b37627725a57fb0.png"),
        "seed_usdt":50000,"venue":"Futures_Binance BTC_USDT swap","chart_trade_count_display":8,"flat_position_episodes":4,
        "volume_position_panel_pixels_x":linear,"pnl_plateau_pixel_coordinates":positions,
        "episode_net_signs_inferred_from_flat_plateaus":["positive","negative","positive","negative"],
        "publisher_reported": {"closeout_pnl_usdt":str(gross),"commission_usdt":str(commission),
                               "estimated_returns_usdt":str(total),"flat_terminal_position_pnl":0,"flat_terminal_margin":0,
                               "total_profit_pct":7.118,"max_drawdown_pct":14.342,"funding_and_other_difference_usdt":str(total-gross+commission),
                               "cost_note":"FMZ's FAQ confirms Binance futures funding in the profit curve. The residual cannot be identified independently as pure funding without original logs."},
        "ticker": {"screenshot_ohlc_volume":["41993.1","44191.6","41393.5","43819.6","496404.24"],
                   "exact_public_candle_minute_end_utc":dt(ends[-1][0]+60_000),"checksummed_archive_ohlc_volume":list(map(str,matched)),
                   "volume_difference_btc":"0.136",
                   "capture":relay(q,"https://data.binance.vision/data/futures/um/daily/klines/BTCUSDT/1m/"+q.name),
                   "time_note":"Matching OHLC and near-exact volume place the screenshot on a partial Dec 5 UTC candle. UTC+08 maps the source end 05:20 to Dec 5 21:20 UTC. The screenshot matches a minute sequence ten minutes later. Exact host cutoff behavior remains unresolved."},
        "scope":"Original publisher historical simulator screenshot. Net P&L signs are independently observable from flat segments. Precise fills and full component ledger are unavailable. Separately sourced portable replay has different outcomes.",
    }


def data_source_funding(market):
    rows = {}
    manifest = []
    for p in sorted(ROOT.glob(f"{market}-funding-*.json")):
        a,b = map(int,p.stem.split("-")[-2:])
        params = urlencode(dict(symbol=market,startTime=a,endTime=b-1,limit=1000))
        manifest.append(relay(p,MARKET_API+"?"+params))
        for row in read(p):
            t = row["fundingTime"]
            bucket = t//EIGHT_HOURS*EIGHT_HOURS
            assert 0<=t-bucket<=29 and row["symbol"]==market and bucket not in rows
            rows[bucket] = row
    assert sorted(rows)==list(range(min(rows),max(rows)+EIGHT_HOURS,EIGHT_HOURS))
    marks = {}
    for p in sorted(ROOT.glob(f"mark-{market}-*.zip")):
        name = p.name.removeprefix("mark-")
        assert checksum(p)==p.with_suffix(".zip.CHECKSUM").read_text().split()[0]
        manifest.append(relay(p,f"https://data.binance.vision/data/futures/um/monthly/markPriceKlines/{market}/1h/"+name))
        with ZipFile(p) as ar:
            n,=ar.namelist()
            for row in csv.reader(ar.read(n).decode().splitlines()):
                if row[0].isdigit():
                    t = int(row[0])
                    assert t not in marks
                    marks[t] = tuple(map(D,row[1:4]))
    assert rows and marks
    return rows, marks, manifest


def funding(leg, rows, marks):
    def ms(k):
        return int(datetime.fromisoformat(k).timestamp()*1000)
    entry=ms(leg["entry_utc"])
    exits=[r["hour"] for r in leg["hourly_checks"]]
    chosen=exits[0]
    signq=D(str(leg["qty"]))
    economy=[]
    low=D(0)
    high=D(0)
    for t,row in sorted(rows.items()):
        if not entry<=t<=max(exits):
            continue
        factor=-signq*D(row["fundingRate"])
        if row["markPrice"]:
            proxy, hi, lo = (D(row["markPrice"]),)*3
            method="venue funding-row mark"
        else:
            proxy, hi, lo = marks[t]
            method="contemporaneous hourly mark open proxy"
        a,b=sorted((factor*lo,factor*hi))
        strict=entry<t<chosen
        certain=entry<t<min(exits)
        low+=a if certain else min(D(0),a)
        high+=b if certain else max(D(0),b)
        economy.append({"funding_clock_utc":dt(t),"rate":row["fundingRate"],"mark":str(proxy),"price_method":method,
                        "nominal_signed_funding":str(factor*proxy if strict else D(0)),
                        "in_primary_internal_clock":strict,"uncertain_boundary_or_path":not certain})
    value=sum((D(r["nominal_signed_funding"]) for r in economy),D(0))
    assert low<=value<=high
    return value,low,high,economy


def dd(seq, initial=INITIAL):
    v=highest=initial
    money=fraction=D(0)
    for change in seq:
        v+=change
        highest=max(highest,v)
        money=max(money,highest-v)
        fraction=max(fraction,(highest-v)/highest)
    return money,fraction


def convert(mkt, case, ledger):
    assert case["case"]==["0.18",3,45,True]
    feed,_=data(mkt)
    chart,_=market_inputs(feed,45)
    calc=verify_indicators(chart,case["plots"])
    assert case["result"]["position"][-1]["size"]==0 and len(ledger)*2==len(case["result"]["orders"])
    rows,marks,basis=data_source_funding(mkt)
    gross,fees,gains,signed=[],[],[],[]
    trade=[]
    for l in ledger:
        raw, fee, gain=map(D,(l["gross"],l["fees"],l["after_fees"]))
        f,a,b,events=funding(l,rows,marks)
        assert all(c["matches_runtime"] for c in l["hourly_checks"])
        gross.append(raw)
        gains.append(gain)
        fees.append(fee)
        signed.append(f)
        trade.append({**l,"signed_funding_mark_model":str(f),"funding_min_max_with_boundary_and_hour_prices":[str(a),str(b)],
                      "net_pnl_including_funding_mark_model":str(gain+f),"funding_receipts":events})
    net=[g+f for g,f in zip(gains,signed,strict=True)]
    closed_gross_dd=dd(gross)[0]
    closed_fee_dd=dd(gains)[0]
    closed_net_dd,closed_peak_ratio=dd(net)
    assert len(trade)==4
    assert abs(sum(gains)-sum(gross)+sum(fees))<D("1E-18")
    # Workbook uses the starting-capital normalization consistently with earlier FMZ rows.
    metrics={"id":STRATEGY,"market":mkt,"group":"FMZ Pine Compat · verified publisher seed and Binance hourly bracket",
             "exit":"Authored static stop or armed trailing bracket","period":SCOPE,"archive_interval":"1h","interval":"1d","currency":"USDT",
             "trades":len(trade),"unsettled":0,"gross_wins":sum(g>0 for g in gross),"fee_wins":sum(g>0 for g in gains),"net_wins":sum(g>0 for g in net),
             "gross":float(sum(gross)),"after_fees":float(sum(gains)),"net":float(sum(net)),
             "fees":float(sum(fees)),"execution":0.0,"funding":float(sum(signed)),"gross_dd":float(closed_gross_dd),
             "fee_dd":float(closed_fee_dd),"net_dd":float(closed_net_dd),"net_dd_pct":float(closed_net_dd/INITIAL)}
    detail={"variation":"nearest-extreme primary with high-first and low-first controls",
            "indicator_checks":calc,"primary_source_sha256":case["source_hash"],"trade_ledger":trade,"funding_data":basis,
            "net_drawdown_by_previous_peak_ratio":str(closed_peak_ratio),"metrics":metrics}
    print(mkt,metrics,flush=True)
    return metrics,detail


def main():
    primary=read(ROOT/"fmz-2828-operator-model.json")
    fills=read(ROOT/"fmz-2828-independent-fills.json")
    verdict={}
    metrics=[]
    for market,model in primary.items():
        snap,tape=convert(market,model["runs"][4],fills[market])
        metrics.append(snap)
        verdict[market]={"model":tape,"futures_kline_sources":model["sources"],
                         "diagnostic_after_fees": [{"case":r["case"],"closed":len(r["result"]["trades"]),"after_fees":sum(x["profit"] for x in r["result"]["trades"])}
                          for r in model["runs"]]}
    detail={
        "strategy_id":STRATEGY,"independent_portable_qualification":"Complete portable recipe with provenance-backed 50,000 USDT, declared assumptions and checked gross/fees/funding branch. Original FMZ fill-level replay is separate and incomplete.",
        "publisher_page":relay(ROOT/"fmz-page.html",PUBLISHER),"archived_document_sha256":DOC_SHA,
        "publisher_screenshot_readout":source_picture(),"runtime_sha256":RUNTIME_HASH,"r38_input_reference":"fmz-round38-pine-capital-evidence.json",
        "source_dialect_edit":"Replace declaration capital 1,000 with publisher-confirmed 50,000, remove one invalid dotted property assignment and two presentation-only plotchar calls; preserve takes/stops, sizing thresholds, 0.18% commission and 3 tick slippage.",
        "fill_clock":"Source calculations use daily close. Orders fill next UTC session open. Marked bracket crossings are replayed over 24 sorted 1h bars. Primary intrahour route traverses nearer extreme before farther one. Alternate opposite routes confirm every fill price and holding day; one ETH close execution-hour candidate changes. Fixed stop prices quantize to nearest valid tick and trailing rounds against the trader in this tested grid.",
        "warmup_scope":"45 calendar days before the 2022-12-24 UTC active window, same prior R38 control. The 1D feed is aggregated from checksummed hour bars. Source inRange is gated during warmup only. Last active day 2023-12-05. The original publisher browser timezone and tick simulation had different outcomes.",
        "costs":"Gross and after-fee outcomes both use modeled transaction prices with declared 3-tick slippage. 0.18% per-side source commission updates the strategy's internal sizing. Payout net adds exchange historical funding only to a parallel accounting ledger. Funding sizing feedback and exact host funding book are outside this portable model. Rates with empty exchange mark field use corresponding hourly mark open; price and boundary alternatives are recorded.",
        "drawdown":"Closed-trade equity with percent divided by 50,000 initial capital. Previous-peak ratio is also in detail. Original FMZ reported marked drawdown is a separate metric.",
        "validation_sources":{
            "fmz_pine":relay(ROOT/"fmz-pine.html","https://www.fmz.com/doc/9293"),
            "fmz_saved_settings":relay(ROOT/"fmz-backtest-settings.html","https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving"),
            "fmz_funding_and_results_definitions":"https://www.fmz.com/bbs-topic/10145",
            "binance_funding_docs":"https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History",
        },
        "raw_pine_receipt_sha256":checksum(ROOT/"fmz-2828-operator-model.json"),"independent_fill_receipt_sha256":checksum(ROOT/"fmz-2828-independent-fills.json"),
        "market_verification":verdict,
    }
    det=ROOT/REPORT
    det.write_text(json.dumps(detail,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    wb={"classification":"Publisher-supported portable historical Pine replay. Native FMZ exact fill path remains unscored.",
        "coverage":[[STRATEGY,"Tested · 50,000 seed and Binance 1h brackets",
                     "FMZ's historical BTC screenshot establishes 50,000 initial USDT. Independent Binance futures funding records and hourly candles verify eight fully settled portable BTC/ETH positions with the original signal and cash-ratio logic. Source fees, slippage, warmup and funding estimates are documented. The original host account P&L remains reference evidence."]],
        "results":metrics,"source_report":REPORT,"source_report_sha256":checksum(det),
        "verifier":Path(__file__).name}
    (ROOT/RESULTS).write_text(json.dumps(wb,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    for name in (REPORT,RESULTS,Path(__file__).name):
        print(checksum(ROOT/name),name)

if __name__=="__main__":
    main()
