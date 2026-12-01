from collections import Counter
from csv import reader
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from io import TextIOWrapper
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile
import json

from PIL import Image
from probe_clock_2954_r92 import BASE, PUBLIC, HOUR, DAY, stamp, iso

GROSS=D("-1817.107444")
OPEN_PNL=D("25952.724064")
FEES=D("24.740128461")
ESTIMATE=D("23091.300544357")
MARGIN=D("4400.5803936")
SIZE=D("2.336")
CHART="https://www.fmz.com/upload/asset/195b667574c43be95b7.png"
EXPECTED={
    "pinned2954.md":"dcff70ee9a791c692b4a102b90ef28f0f5b7ee8336442bc0db7b8b61925ab070",
    "chart2954.png":"ed099604f8541a3a733814fcbcc6391c4d82f3d147bd61ff65ed85ba15c3ba36",
    "settings-2023.png":"e28f04926c27fae5690df7eba0590c2af21167045e0170b576f5ed0273cb8ed5",
}
AUTHOR="https://www.tradingview.com/script/6VfA6sTZ-noro-s-zz-strategy-v1-0/"


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def records(name):
    with ZipFile(PUBLIC/name) as z, z.open(z.namelist()[0]) as s, TextIOWrapper(s,encoding="ascii") as b:
        for r in reader(b):
            if r[0].isdigit():
                yield r


def candle_map(pattern):
    return {int(r[0]):tuple(D(x) for x in r[1:5])
            for p in sorted(PUBLIC.glob(pattern)) for r in records(p.name)}


def raster():
    image=Image.open(PUBLIC/"chart2954.png").convert("RGB")
    assert image.size==(1750,1899)
    p=image.load()
    groups={}
    for label,rgb in (("volume",(247,163,92)),("short",(245,133,160)),("long",(160,164,239))):
        obs=[(x,tuple(y for y in range(1648,1725) if p[x,y]==rgb)) for x in range(27,1709)]
        clean=[]
        for ys,g in groupby(obs,key=lambda x:x[1]):
            span=[x for x,_ in g]
            if ys and len(span)>1:
                clean.append({"x":[span[0],span[-1]],"rows":[ys[0],ys[-1]],"solid_rows":len(ys)})
        groups[label]=clean
    assert [(c["x"],c["solid_rows"]) for c in groups["short"]]==[([53,186],11),([197,833],11)]
    assert [(c["x"],c["solid_rows"]) for c in groups["long"]]==[([190,194],10),([837,1692],26)]
    c=Counter(x for x in range(27,1709) for y in range(1648,1725) if p[x,y]==(247,163,92))
    packs=[]
    for _,seq in groupby(enumerate(sorted(c)),key=lambda z:z[1]-z[0]):
        order=[x for _,x in seq]
        packs.append([order[0],order[-1]])
    assert packs==[[50,54],[166,170],[185,189],[195,199],[832,836]]
    return {
        "same_solid_height_short_paths":groups["short"],"long_paths":groups["long"],
        "orange_activity_cohorts":packs,
        "geometry_boundary":"The two red paths have identical position-height color and the ending blue path is about 26/11 as tall, agreeing with the picture's separately labeled one-BTC short and 2.336-BTC final long at raster resolution. Orange bands aggregate activity and cannot isolate every one of the publisher's 11 events.",
    }


def terminal():
    entry_hour=stamp("2023-01-13")
    valuation=stamp("2023-04-12T16:00")
    opening=MARGIN*10/SIZE
    mark=opening+OPEN_PNL/SIZE
    assert opening==D("18838.101") and mark==D("29948.00")
    minute=candle_map("BTCUSDT-1m-*.zip")
    hour=candle_map("BTCUSDT-1h-*.zip")
    assert minute[entry_hour][0]+D(".001")==opening
    assert minute[valuation-60_000][3]==minute[valuation][0]==hour[valuation][0]==mark
    residual=ESTIMATE-GROSS-OPEN_PNL+FEES
    assert residual==D("-1019.575947182")
    trades=[]
    for r in records("BTCUSDT-aggTrades-2023-01-13.zip"):
        t=int(r[5])
        if t>=entry_hour+5000:
            break
        assert t>=entry_hour
        trades.append({"aggregate_id":int(r[0]),"utc":iso(t),
                       "price_usdt":r[1],"base_quantity":r[2],"is_buyer_maker":r[6]=="true"})
    assert trades and trades[0]["utc"]=="2023-01-13T00:00:03.551000+00:00"
    same_buy=sum(D(row["base_quantity"]) for row in trades if
                 not row["is_buyer_maker"] and D(row["price_usdt"])==D("18838.10"))
    same_sell=sum(D(row["base_quantity"]) for row in trades if
                  row["is_buyer_maker"] and D(row["price_usdt"])==D("18838.10"))
    depth_name="BTCUSDT-bookDepth-2023-01-13.zip"
    with ZipFile(PUBLIC/depth_name) as z, z.open(z.namelist()[0]) as f:
        header=f.readline().decode().strip().split(",")
        quote=f.readline().decode().strip().split(",")
    return {
        "source_identified_ending_size_btc":SIZE,
        "conditioned_historic_template_leverage":10,
        "native_margin_usdt":MARGIN,
        "reported_unrealized_pnl_usdt":OPEN_PNL,
        "inferred_entry_price":opening,
        "entry_source_minute_archive_boundary":iso(entry_hour),
        "public_opening_minute":minute[entry_hour],
        "inferred_valuation_price":mark,
        "exact_older_hour_boundary_utc":iso(valuation),
        "exact_older_hour_boundary_prev_1m_close":minute[valuation-60_000][3],
        "exact_older_hour_boundary_1m_open":minute[valuation][0],
        "exact_older_hour_boundary_1h_open":hour[valuation][0],
        "valuation_clock_inference":"The value is exactly observed across a UTC+8 midnight trade boundary before the Apr13 00:00 UTC account update. This is a stronger clock witness than a later coincidental signed print. It does not expose the host valuation call or mean the chart terminal candle and account were sampled simultaneously.",
        "order_capacity_first_5s": {
            "first_12_aggregate_rows":trades[:12],"aggregate_rows":len(trades),
            "public_same_reference_price_aggressive_buy_base":same_buy,
            "public_same_reference_price_aggressive_sell_base":same_sell,
            "conditional_full_reversal_quantity_from_one_short_to_terminal_long_btc":"3.336",
            "daily_depth_columns":header,"first_daily_depth_row":quote,
            "boundary":"The official daily bookTicker archive returns 404 for January 13. The available percent-distance bookDepth is aggregated band liquidity, while signed trades show realized prints rather than displayed size or entitlement. Neither proves the full historical marketable reversal at the synthetic ask increment or its exact fee.",
        },
        "native_account_difference_usdt":residual
    }


def main():
    manifest=json.loads((BASE/"staged2954.json").read_bytes())
    for n,h in EXPECTED.items():
        assert digest(PUBLIC/n)==manifest[n]["sha256"]==h
    code=(PUBLIC/"pinned2954.md").read_text(encoding="utf-8")
    assert "//@version=2" in code and "request.security(syminfo.tickerid, tf, zigzag())" in code
    assert "change(time(tf)) != 0" in code and "tf = input('W'" in code
    assert "needshort = input(false" in code and "needshort == false ? 0 : lot" in code
    assert "needlong = input(true" in code and "strategy.equity / close" in code
    assert "28e144a607cf6db6c50f6.png" in (PUBLIC/"manual-2023.html").read_text(encoding="utf-8")
    primitive=BASE/"r92-zigzag-clock-sensitivity.json"
    fit=json.loads(primitive.read_bytes())
    assert fit["compared_candidates"]==11444
    assert fit["spline"][0]["grid_phase_px"]==13 and fit["spline"][0]["max_abs_error_px"]<1
    top=fit["best_by_capture"][0]
    assert top["within3"]==206 and top["pixels"]==879
    doc={
        "id":2954,
        "title":"ZigZag Based Trend Following Strategy",
        "coverage":[[2954,"Pending · native Thursday chart phase, earlier mark and branch sizing corroborated",
                     "A new 879-pixel raster analysis locks the ZigZag plot's chart gate to Thursday. Independent Binance archives reproduce the precise 29,948 valuation at Apr12 16:00 UTC. Repeated red bands corroborate the one-BTC short, and the older FMZ template documents 1 default/minimum unit and 10x. Decoupled search across 11,444 numerical context variants did not recover the weekly levels. Exact earlier orders, zero handling and executable market capacity remain unverified."]],
        "results":[],
        "metrics":[],
        "source":manifest["pinned2954.md"]["url"],
        "source_sha256":EXPECTED["pinned2954.md"],
        "publisher_chart":CHART,
        "publisher_chart_sha256":EXPECTED["chart2954.png"],
        "legacy_source_and_settings": {
            "cited_author_original_locator":AUTHOR,
            "observed_author_locator_http_status":manifest["author-link.html"]["status"],
            "wayback_exact_available":bool(json.loads((PUBLIC/"author-wayback.json").read_bytes()).get("archived_snapshots")),
            "native_logic":"The pinned source requests weekly ZigZag pivots at a change of the weekly time gate, carries upper and lower pivots as stop levels and enters with a ternary qty. The explicit default qty for Short is zero. Screenshot shows native short exposure and a label of 1. The historical FMZ template displays Default Open Lot 1, minimum futures volume 1 and leverage size 10, without proving how the exact saved planner handled explicit zero.",
            "documented_version_boundary":"The source declares Pine v2 and calls request.security. Pine v2 documentation uses security and legacy lookahead shifting, which can project unfinished HTF data historically. FMZ also documents defaults that vary by Pine version. No lookahead candidate is used as performance evidence.",
            "documented_template_url":manifest["settings-2023.png"]["url"],
            "documented_template_sha256":EXPECTED["settings-2023.png"],
            "backtest_clock_notes":manifest["manual-2023.html"]["url"],
        },
        "new_gate_evidence": {
            "market_gate_method":"Hold observed calendar orientation fixed, fit independent continuous splines with weekly spacing 42 pixels and offsets 0 through 41. Orange source-color pixels only. All material bends in the best fit lie on Thursday date columns measured using the 6-pixel daily scale. This measures the plot gate, not the context aggregation for each numeric value.",
            "observed_raster_pixels":879,"best_spline":fit["spline"][0],"runner_up":fit["spline"][1],
            "candidate_count":fit["compared_candidates"],
            "numerical_candidate_method":"Separate fixed Thursday gates from independently phased 24h and 168h context bars. Compare previous fully closed context, causal developing context, and noncausal current complete-history context. Check a set of hour alignment and raster phases independently. Preserve late and conflicting branches with no numeric native equivalence.",
            "best_overall":{k:v for k,v in top.items() if k!="bars"},
            "best_by_execution_mode":{mode:{k:v for k,v in fit[mode].items() if k!="bars"}
                                      for mode in ("previous_confirmed","current_historical_lookahead","current_developing")},
            "diagnostic_sha256":digest(primitive),
        },
        "native_raster":raster(),
        "terminal_market_evidence":terminal(),
        "native_metrics_unscored":{"event_count_field":11,"closed_gross":GROSS,
                                    "fees":FEES,"ending_open_pnl":OPEN_PNL,"estimated_return":ESTIMATE},
        "archive_manifest":{n:v for n,v in manifest.items() if n.endswith(".zip")},
    }
    out=BASE/"fmz-native-round92-2954-weekly-mark-capacity.json"
    out.write_bytes((json.dumps(doc,indent=2,default=str,ensure_ascii=False)+"\n").encode())
    print(out.name,digest(out))
    print("January prints",doc["terminal_market_evidence"]["order_capacity_first_5s"])


if __name__=="__main__":
    main()
