from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from hashlib import sha256
from html.parser import HTMLParser
from collections import Counter
from itertools import groupby
from math import sqrt
from pathlib import Path
from statistics import mean
import json
import re

from PIL import Image

from model_4650_r91 import A, ROOT, H, DAY, archive, bars, agg, documented_ticks, iso, ts

NATIVE_CHART="https://www.fmz.com/upload/asset/d761aeb2d9d27ca74e.png"
ORIGINAL_AUTHOR_LOCATOR="https://www.tradingview.com/script/m2a04xmb-noro-s-shiftma-tp-sl-strategy/"
HISTORIC_MANUAL="https://web.archive.org/web/20230726054557id_/https://www.fmz.com/bbs-topic/9293"
HISTORIC_TEMPLATE="https://www.fmz.com/upload/asset/28e144a607cf6db6c50f6.png"
NATIVE_OPEN_LOSS=D("9767.301")
NATIVE_MARGIN=D("2496.1199")
NATIVE_GROSS=D("-9606.009416")
NATIVE_FEES=D("198.304677033")
NATIVE_ESTIMATED=D("-18640.641016474")
NATIVE_RESIDUAL=NATIVE_ESTIMATED-NATIVE_GROSS+NATIVE_OPEN_LOSS+NATIVE_FEES
LEVERAGE_HISTORIC_TEMPLATE=10

EXPECTED={
    "4650.md":"f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c",
    "publisher.png":"344748d52267e5e4fe1f728dfce0b525be5fd66a30ac1468734e3f559c47e3ae",
    "fmz-template-2023-en.png":"e28f04926c27fae5690df7eba0590c2af21167045e0170b576f5ed0273cb8ed5",
    "fmz-doc-2023-en.html":"a4d8415928a2d08a770bc96be3523f55fa8efae914f8cc9585fe3a84532f2921",
    "fmz-doc-2023-zh.html":"b0ca75be7494526c72d5aaa445f9388a3165d82284ed4ae3c61e3fc13e638ef4",
    "fmz-template-settings.png":"594ba864fceca7482dfcb8229b56fc720e3cdc8269c02117ac12d3475d1f0891",
}


class PreBlocks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.active=False
        self.blocks=[]

    def handle_starttag(self, tag, attrs):
        if tag=="pre":
            self.active=True
            self.blocks.append("")

    def handle_endtag(self, tag):
        if tag=="pre":
            self.active=False

    def handle_data(self, data):
        if self.active:
            self.blocks[-1]+=data


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def normalize(s):
    return "\n".join(line.rstrip() for line in s.splitlines()).strip()


def source_evidence():
    archive_2023=PreBlocks()
    archive_2023.feed((A/"publisher-2023.html").read_text(encoding="utf-8"))
    raw=next(x for x in archive_2023.blocks if x.startswith("/*backtest"))
    pinned=(A/"4650.md").read_text(encoding="utf-8")
    captured=re.search(r"^.{3}pine\n(/\*backtest.*)\n.{3}$",pinned,re.M|re.S)
    if captured is None:
        capture=pinned.index("/*backtest")
        extracted=pinned[capture:pinned.index(chr(96)*3,capture)]
    else:
        extracted=captured[1]
    assert normalize(extracted)==normalize(raw)
    pine_hash=sha256(normalize(raw).encode()).hexdigest()
    assert pine_hash=="9ef8c4bcbcb5e8c309609cc083599a47c482e44d5b67a4059b2f5e5b97b5c512"
    assert ORIGINAL_AUTHOR_LOCATOR in raw
    assert raw.count('strategy.entry("Take", strategy.short, 0,')==1
    assert raw.count('strategy.entry("Stop", strategy.short, 0,')==1
    assert "pyramiding = 0" in raw and "default_qty_value = 100" in raw
    assert "strategy.exit(" not in raw and "crossunder(" not in raw
    historical=(A/"fmz-doc-2023-en.html").read_text(encoding="utf-8")
    assert HISTORIC_TEMPLATE.rsplit("/",1)[1] in historical
    assert "Default open lot size: If the trade order does not specify the trade amount" in historical
    assert "Closing price model" in historical and "Real-time price model" in historical
    historic_picture=Image.open(A/"fmz-template-2023-en.png")
    assert historic_picture.size==(960,926)
    return {
        "native_pine_published_2023_normalized_sha256":pine_hash,
        "tradingview_upstream_locator":ORIGINAL_AUTHOR_LOCATOR,
        "public_origin_status": "The exact original link returned 404 in six TradingView locales. The Internet Archive exact availability and wildcard CDX, plus Arquivo.pt exact history, yielded no snapshot. Separately indexed Noro ShiftMA scripts lack the exact locator and cannot establish the protective semantics of this source.",
        "prior_origin_findings": {
            "tradingview_locales_checked":["www","in","ru","uk_redirects_www","br","es"],
            "internet_archive_availability":"https://archive.org/wayback/available?url="+ORIGINAL_AUTHOR_LOCATOR,
            "internet_archive_wildcard":"https://web.archive.org/cdx/search/cdx?url=*tradingview.com/script/m2a04xmb*&output=json",
            "arquivo_version_history":"https://arquivo.pt/textsearch?versionHistory="+ORIGINAL_AUTHOR_LOCATOR,
            "limitation":"The observations are about recoverability from the checked public endpoints, not a proof that no copies exist. Common Crawl returned service errors for most tested catalogs.",
        },
        "pinned_directions_and_size":"The native source always prepares a positive-SMA long limit with omitted size at 95% of SMA(OHLC4,3). That declaration uses 100% of quote equity and no pyramiding. The Take and Stop are independently named short entry orders with literal qty=0, at average price times 1.05 and 0.98. While flat the function cancels both.",
        "publisher_prose_boundary":"The prose describes stop-out, profit-taking, and cancellation after exit. It also mentions short on SMA crossing below zero, a signal absent from the actual executable source. The exact script and native screenshot do not establish a pure long-only stop/target lifecycle.",
        "documentation": {
            "archived_2023_07_26_manual":HISTORIC_MANUAL,
            "dated_template_image":HISTORIC_TEMPLATE,
            "dated_template_image_sha256":EXPECTED["fmz-template-2023-en.png"],
            "visually_read_fields":{
                "Run Model":"Bar",
                "Default Open Lot":"1",
                "Minimum futures volume":"1",
                "Leverage size":"10",
            },
            "documented_scope":"FMZ says the default lot is for a trade order that omits its size. The parameter screenshot establishes platform template values in the 2023 manual. The publication omits its effective account and planner settings and explicitly supplies zero to both opposite-entry calls.",
        },
    }


def runs(indices):
    for _,g in groupby(enumerate(indices),key=lambda p:p[1]-p[0]):
        yield [x for _,x in g]


def linefit(x,y):
    midx,midy=mean(x),mean(y)
    slope=sum((i-midx)*(j-midy) for i,j in zip(x,y,strict=True))/sum((i-midx)**2 for i in x)
    offset=midy-slope*midx
    rmse=sqrt(mean((k-slope*z-offset)**2 for z,k in zip(x,y,strict=True)))
    return rmse,slope


def raster(market,marks):
    image=Image.open(A/"publisher.png").convert("RGB")
    assert image.size==(1748,1886)
    px=image.load()
    tick_columns=[x for x in range(30,1710) if px[x,1792]==(204,214,235)]
    assert tick_columns==[77,152,227,302,378,453,528,603,678,753,828,904,979,1054,1129,1204,1279,1354,1430,1505,1580,1655]
    anchor=datetime(2023,1,9,tzinfo=timezone.utc)
    days_per_pixel=294/(tick_columns[-1]-tick_columns[0])

    def infer_day(x):
        offset=(x-tick_columns[0])*days_per_pixel
        return (anchor+timedelta(days=offset)).isoformat()

    short_rgb={(245,133,160),(247,163,183)}
    long_rgb={(160,164,239),(183,186,243)}
    bands={}
    for name,rgb in (("long",long_rgb),("short",short_rgb)):
        profiles=[(x,tuple(y for y in range(1675,1713) if px[x,y] in rgb)) for x in range(28,1707)]
        segments=[]
        for signature,g in groupby(profiles,key=lambda p:p[1]):
            columns=[x for x,_ in g]
            if signature and len(columns)>=4:
                segments.append({"x":[columns[0],columns[-1]],"rows":list(signature),"nearest_date_axis_onset_utc":infer_day(columns[0])})
        bands[name]=segments
    assert len(bands["short"])==9
    assert all(s["rows"]==[1696,1697,1698,1699] for s in bands["short"])
    assert bands["short"][-1]["x"]==[1394,1697]
    assert len({tuple(s["rows"]) for s in bands["long"]})>1
    activity=Counter(x for x in range(27,1706) for y in range(1635,1694) if px[x,y]==(247,163,92))
    assert max(activity)==1394
    last_short_glyph=[y for y in range(450,720) if px[1260,y]==(233,60,75)]
    assert any(z[0]==576 and z[-1]==589 for z in runs(last_short_glyph))
    terminal_hour_frame=ts("2023-11-08")
    native_chart_short=iso(terminal_hour_frame-((1608-1260)//6)*DAY)[:10]
    assert native_chart_short=="2023-09-11"
    assert iso(terminal_hour_frame-((1608-1200)//6)*DAY)[:10]=="2023-09-01"
    assert len([z for z in runs([y for y in range(650,800) if px[1200,y]==(57,96,248)]) if len(z)>=12])==1
    polychrome=[]
    for day in range(254,302):
        x=round(tick_columns[0]+day/days_per_pixel)
        candidates=[(y,c[2]-c[0]) for x2 in range(x-1,x+2) for y in range(1460,1540)
                    if (c:=px[x2,y])[2]-c[0]>=35 and c[1]-c[0]>=20 and c[2]>c[1]]
        if candidates:
            weighted_y=sum(y*w for y,w in candidates)/sum(w for _,w in candidates)
            dollars=(1414-weighted_y)*22500/(1556-1414)
            polychrome.append((day,x,weighted_y,dollars))
    assert len(polychrome)==48
    fit={}
    day_anchor=ts("2023-01-09")
    for name, feed in (("last_traded_candle",market),("official_mark_candle",marks)):
        fit[name]={}
        for version, observations in (("all",polychrome),("first_22",polychrome[:22]),("last_26",polychrome[22:])):
            search=[]
            for lag in range(-24,49):
                closes=[float(feed[day_anchor+day*DAY+lag*H][3]) for day,*_ in observations]
                matching=[p[-1] for p in observations]
                err,slope=linefit(closes,matching)
                search.append((err,lag,slope))
            err,lag,slope=min(search)
            assert lag==-9 and -.99<slope<-.9
            fit[name][version]={"close_hour_vs_axis_midnight_utc":lag+1,
                                "close_hour_candle_open_offset_hours":lag,"implied_directional_slope":round(slope,6),
                                "residual_rmse_usdt":round(err,6),"points":len(observations)}
    return {
        "native_source_img_sha256":EXPECTED["publisher.png"],
        "lower_horizontal_axis_anchor_jan9_2023_pixel":77,
        "date_axis_2week_tick_pixels":tick_columns,
        "all_native_position_band_profiles":bands,
        "first_signed_activity_exact_orange_column":min(activity),
        "last_native_volume_exact_orange_column":max(activity),
        "upper_exact_final_short_arrow_center":{"column":1260,"y":[576,589],"utc_candle_date":native_chart_short},
        "upper_prior_long_arrow_center":{"column":1200,"utc_candle_date":"2023-09-01"},
        "terminal_stop_target_line_pixels":{
            "samples_at_x":[1300,1400,1499,1599],
            "bright_green_solid_rows":[643,644],
            "bright_red_solid_rows":[684,685],
            "upper_price_axis_grid":{"row_30000":554,"pixels_per_3000_usdt":71},
            "boundary":"The graphic is within a pixel or less of 24,961.199 times 1.05 and 0.98. It cannot identify exact quote levels.",
        },
        "late_pnl_fit":fit,
        "raster_boundary":"All nine short-area bands have equal rendered heights. Pixel quantization alone does not establish exact sizes. The late unrealized-return slope is consistent with a roughly one-BTC exposure, model-dependent and sensitive to funding, path and date-axis pixel error.",
    }


def terminal(market,mark):
    start=ts("2023-09-11T14:00")
    end=ts("2023-11-07T16:00")
    chart_price=agg(market,ts("2023-11-08"),16)
    assert chart_price[:4]==(D("35406.5"),D("35485"),D("35073"),D("35231.3"))
    inferred_size=D(1)
    inferred_price=NATIVE_MARGIN*LEVERAGE_HISTORIC_TEMPLATE/inferred_size
    independent_native_last_traded_anchor=market[end][0]
    assert inferred_price==D("24961.199") and independent_native_last_traded_anchor==D("34728.5")
    assert independent_native_last_traded_anchor-inferred_price==NATIVE_OPEN_LOSS
    assert market[start][2]==D("24961.2") and market[start][2]-inferred_price==D(".001")
    rows=[]
    for aid,row in archive("BTCUSDT-aggTrades-2023-09-11.zip"):
        t=int(row[5])
        if start<=t<start+H and D(row[1])==market[start][2]:
            assert row[6]=="true"
            rows.append({"agg_id":aid,"utc":iso(t),"price":row[1],"quantity_btc":row[2],"is_buyer_maker":True})
    assert [x["agg_id"] for x in rows]==[1846629939,1846629945]
    assert sum(D(x["quantity_btc"]) for x in rows)==D("2.198")
    synth=[{"utc":iso(t),"unadjusted_tick":x,"illustrative_bid":x-D(".001")} for t,x in documented_ticks(start,market[start])]
    assert any(x["utc"]=="2023-09-11T14:46:00+00:00" and x["illustrative_bid"]==inferred_price for x in synth)
    funding=[]
    for t,row in archive("BTCUSDT-fundingRate-*.zip"):
        at=t//H*H
        if start<at<=end:
            funding.append((at,D(row[2])))
    assert len(funding)==172
    theoretical_mark=sum(rate*mark[t][0] for t,rate in funding)
    theoretical_last=sum(rate*market[t][0] for t,rate in funding)
    assert theoretical_mark==D("203.0410729418379034")
    return {
        "inferred_terminal_short_size_btc":inferred_size,
        "historical_template_leverage":LEVERAGE_HISTORIC_TEMPLATE,
        "implied_terminal_short_average_price":inferred_price,
        "last_open_state_raw_margin_usdt":NATIVE_MARGIN,
        "last_open_state_raw_loss_usdt":-NATIVE_OPEN_LOSS,
        "implied_account_valuation_trade_price":independent_native_last_traded_anchor,
        "account_valuation_anchor":iso(end),
        "account_valuation_anchor_definition":"Exact open of Binance hourly traded-price candle. This precedes the chart OHLC cutoff and is consistent with the separately fitted UTC+8 profit sampling boundary.",
        "separate_terminal_chart_ohlc":chart_price[:4],
        "final_short_market_witness_hour":iso(start),
        "final_short_market_witness_hour_ohlc":market[start][:4],
        "underlying_market_trade_proof":rows,
        "raw_same_price_signed_tape_capacity_btc":"2.198",
        "source_fmz_synthetic_path_sensitivity":synth,
        "final_short_public_funding_sensitivity": {
            "end_inclusive_period_events":len(funding),
            "official_hourly_mark_open_usdt_for_one_btc":theoretical_mark,
            "traded_hourly_open_usdt_for_one_btc":theoretical_last,
            "end_exclusive_official_mark_usdt":theoretical_mark-funding[-1][1]*mark[funding[-1][0]][0],
            "boundary":"Conditional final-short estimate only. Native account does not supply funding postings and the total native residual covers all holdings and fees.",
        },
        "boundary":"Terminal inference conditions are a single one-BTC position and notional divided by historical template leverage. Exact accounting and independent price anchors jointly corroborate the position. The lower synthetic quote, prior long size, native settlement records and previous closed executions are not printed in the screenshot.",
    }


def candidates():
    sidecar=ROOT/"r91-native-sensitivity-4650.json"
    alt=json.loads(sidecar.read_bytes())
    assert len(alt)==26
    l=alt["0utc_completed_next_hour_quote"]
    assert int(l["fill_count"])==63 and l["terminal_qty"]=="-1" and l["terminal_price"]=="24961.199"
    synth=next(f for f in reversed(l["fills"]) if f["action"]=="open")
    assert synth["utc"]=="2023-09-11T14:46:00+00:00"
    assert not l["rejected_long_attempts_below_picture_template_minimum"]
    assert all(alt[f"literal_zero_{hour}utc"]["closed_lots"]==0 for hour in (0,16))
    matches=[]
    for k,v in alt.items():
        if v["fill_count"]==59 and D(v["realized_price_pnl"])==NATIVE_GROSS and D(v["fees"])==NATIVE_FEES:
            matches.append(k)
    assert not matches
    comparator={}
    for name,row in alt.items():
        if row["fill_count"]==59 or name in (
                "0utc_completed_next_hour_quote","0utc_completed_next_day_quote",
                "0utc_completed_next_day_limit","literal_zero_0utc","literal_zero_16utc"):
            comparator[name]={key:value for key,value in row.items() if key not in ("fills","daily_diagnostic_snapshots")}
    p=D(l["realized_price_pnl"])
    q=D(l["fees"])
    f=D(l["funding"])
    u=D(l["final_pos_mark_at_chart_account_anchor"])
    return {
        "candidate_count":len(alt),
        "model_file_sha256":digest(ROOT/"model_4650_r91.py"),
        "generated_full_sensitivity_sha256":digest(sidecar),
        "reproduction":comparator,
        "completed_utc_next_hour_quote_residuals":{
            "order_count_above_native":l["fill_count"]-59,
            "closeout_gross_minus_native_usdt":p-NATIVE_GROSS,
            "fees_minus_native_usdt":q-NATIVE_FEES,
            "funding_minus_unassigned_native_cash_movement_usdt":f-NATIVE_RESIDUAL,
            "estimated_return_minus_native_usdt":p-q+f+u-NATIVE_ESTIMATED,
        },
        "model_boundary":"These are native-style sensitivities using the template's pictured one-unit minimum, not a rewrite assigning a native broker, planner, fee rate or order sequencing to the original. All market quotes here are generated from hourly OHLC. The 1bp fee, 0.001 simulated spread and quantity rounding are explicit study assumptions. Literal-zero remains separately tested and has no closed lots. Native figures cannot qualify from terminal/accounting agreement alone.",
    }


def main():
    manifest=json.loads((ROOT/"r91-staged-4650.json").read_bytes())
    for name, h in EXPECTED.items():
        assert manifest[name]["sha256"]==h==digest(A/name)
    market,mark=bars("BTCUSDT-1h-*.zip"),bars("mark-BTCUSDT-1h-*.zip")
    j={
        "id":4650,
        "title":"An Indicator-Driven Stop Loss and Take Profit Strategy",
        "coverage":[[4650,"Pending · historical template and exact terminal 1-BTC short reconstruction",
                     "July 2023 FMZ template shows one default/minimum unit and 10x leverage. The image's repeated fixed-height short, final stop-day signed tape, and exact native margin/floating-loss accounting independently corroborate an inferred one-BTC short from 24,961.199. A plausible public-data compatibility case recovers the terminal state and approximates the native residual but misses total fills, gross, fees and middle-month order sequence. Native planner and exact closed execution ledger remain missing."]],
        "results":[],
        "metrics":[],
        "source_and_lineage":source_evidence(),
        "observed_native_fields": {
            "source":NATIVE_CHART, "event_field":59, "initial_quote_balance":"50000",
            "reported_closeout_usdt":NATIVE_GROSS,"reported_open_pnl_usdt":-NATIVE_OPEN_LOSS,
            "reported_fees_usdt":NATIVE_FEES,"reported_estimated_return_usdt":NATIVE_ESTIMATED,
            "unassigned_cash_movement_after_fee_reconciliation_usdt":NATIVE_RESIDUAL,
            "reported_max_drawdown_pct":"38.862",
        },
        "independent_native_raster":raster(market,mark),
        "terminal_state_constraint":terminal(market,mark),
        "synthetic_reconstruction_sensitivities":candidates(),
        "native_qualification_boundary":"The 2023 compiled numeric-zero order conversion and total closed lifecycle are unobserved. A source-faithful score requires evidence of exact plan quantities, acceptance, and simultaneous/stale order priority and independent fills/costs. No synthetic candidate recovers native closed wins or drawdown. ETH has no author-native run or verified protective lifecycle within this research checkpoint.",
        "checked_archive_manifest":{name:v for name,v in manifest.items() if name.endswith(".zip")},
        "official_references":{n:manifest[n]["url"] for n in (
             "publisher.html","publisher-2023.html","fmz-doc-2023-en.html","fmz-doc-2023-zh.html",
             "fmz-matching.html","fmz-synthetic-ticks.html")},
    }
    out=ROOT/"fmz-native-round91-4650-template-terminal-short.json"
    out.write_bytes((json.dumps(j,indent=2,default=str,ensure_ascii=False)+"\n").encode("utf-8"))
    print(out.name,digest(out))
    print(j["synthetic_reconstruction_sensitivities"]["completed_utc_next_hour_quote_residuals"])


if __name__=="__main__":
    main()
