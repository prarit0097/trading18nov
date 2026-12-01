"""Seal #3828 source and author-account reconciled workbook results."""
from decimal import Decimal as D
import json
import sys

sys.dont_write_bytecode=True
from probe_fmz3828_r92 import START, STOP, ROOT, SRC_SHA, RUNTIME_SHA, h
from replay_fmz3828_r92 import WARM, SEED, Q

EVIDENCE="fmz-native-round92-3828-swap-factor-evidence.json"
COMPANION="fmz-native-round92-3828-swap-factor.json"

def read(name):
    return json.loads((ROOT/name).read_bytes())

def put(name,x):
    (ROOT/name).write_text(json.dumps(x,ensure_ascii=False,default=str,indent=2)+"\n",encoding="utf8",newline="\n")

def main():
    journal=read("r92-3828-verified-market-ledger.json")
    raster=read("r92-3828-raster-price-bands.json")
    model=read("r92-3828-pine-swap-probe.json")
    target=raster["calibrations"]
    expected={"PredictedPrice":162,"Üst Band":80,"Alt Band":96}
    for k,n in expected.items():
        cell=target[k]["(0, 0)"]
        assert cell["within_2"]==cell["n"]==n
    rows=[]
    markets={}
    for pair,data in journal.items():
        r=data["baseline"]
        stats=data["baseline_stats"]
        values=r["totals"]
        dd=stats["closed_drawdown"]
        wins=stats["win_counts"]
        assert r["terminal"] is None
        assert len(r["trades"])==len(r["orders"])//2
        assert D(values["net"])==D(values["after"])+D(values["funding"])
        assert D(values["gross"])-D(values["fees"])==D(values["after"])
        rows.append({
            "id":3828,"market":pair,
            "group":"FMZ matched BTC perpetual SWAP alias" if pair=="BTCUSDT" else "FMZ self-perpetual SWAP alias · ETH transfer",
            "period":"2024-12-16 16:00 UTC to 2025-01-15 16:00 UTC exclusive",
            "exit":"FMZ simulated quote at first qualifying hourly bracket",
            "interval":"1h","archive_interval":"1m/1h","currency":"USDT",
            "trades":len(r["trades"]),"unsettled":0,
            "gross_wins":wins["gross"],"fee_wins":wins["after"],"net_wins":wins["net"],
            "gross":float(D(values["gross"])),"fees":float(D(values["fees"])),"after_fees":float(D(values["after"])),
            "execution":0.0,"funding":float(D(values["funding"])),"net":float(D(values["net"])),
            "gross_dd":float(D(dd["gross"]["absolute"])),"fee_dd":float(D(dd["after"]["absolute"])),
            "net_dd":float(D(dd["net"]["absolute"])),"net_dd_pct":float(D(dd["net"]["fraction_of_start"])),
        })
        markets[pair]={
            "hourly_trade_archives":data["archives"],"funding_archive":data["funding_archive"],
            "minute_price_witnesses":data["guard_price_minutes"],"native_order_model":r["orders"],"closed":r["trades"],
            "totals":values,"peak_relative_drawdown":dd["net"]["peak_fraction"],
            "marked_dd":stats["marked_dd"],"baseline_quote":"FMZ venue simulation uses one quote tick outside the reference price.",
            "0.05_percent_commission_replay":data["higher_fee_case"]["totals"],
            "0.05_percent_compounded_sizes":[x["qty"] for x in data["higher_fee_case"]["orders"]],
            "decimal_rolling_series_rows_verified":data["independently_reconciled_bands"],
            "crosscheck_pine_exact_stop_geometry_control":data["default_engine_order_stat"],
        }
    witness=markets["BTCUSDT"]["totals"]
    assert (D(witness["gross"]),D(witness["fees"]))==(D("1162.9719"),D("123.37363611"))
    assert round(100*D(markets["BTCUSDT"]["peak_relative_drawdown"]),3)==D("7.170")
    assert SEED+D("1151.69148123")==D("51150.69148123")
    source={
        "publisher":"https://www.fmz.com/strategy/478722",
        "publisher_chart":"https://www.fmz.com/upload/asset/17a976a8997f5e784bb.png",
        "fmz_simulated_matching":"https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching",
        "fmz_default_initial_history_reference":"https://www.fmz.com/user-guide/backtesting-system/overview-and-starting-a-backtest",
        "funding":"https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History",
    }
    local={
        name:h(ROOT/name) for name in (
            "source-3828.md","fmz-author.png","fmz-page.html","probe_fmz3828_r92.py","digitize_fmz3828_r92.py",
            "replay_fmz3828_r92.py","assemble_fmz3828_r92.py","r92-3828-pine-swap-probe.json",
            "r92-3828-raster-price-bands.json","r92-3828-verified-market-ledger.json",
        )
    }
    assert local["source-3828.md"]==SRC_SHA
    native_funding=D("112.09321734")
    funded_residual=native_funding-D(witness["funding"])
    interpreted={
        "original_market":"Futures_Binance.BTC_USDT.swap","reference_tab":"Futures_Binance.BTC_USDT.SWAP",
        "scope_utc_ms":[START,STOP],"initial_quote_cash_usdt":SEED,"source_contract_qty_increment":Q,
        "percent_equity_order_size":D(200),"native_chart_drawdown_pct":"7.170",
        "author_prices":["98243.4","93300.2","97915.5","94480.6"],
        "author_reconstructed_sizes":["1.017","1.017","1.125","1.125"],
        "author_published_native_order_count":4,"author_marked_position_pnl":"0","author_margin_end":"0",
        "author_closeout_pnl_usdt":"1162.9719","author_commission_usdt":"123.37363611",
        "author_funding_usdt_signed":native_funding,"author_total_net_estimate":"1151.69148123",
        "independent_funding_vs_author_difference_usdt":funded_residual,
        "terminal_hour_bar_open_date":"2025-01-15T15:00:00+00:00","terminal_hour_bar_open_high_low_close":["99382.3","99746.6","98916.3","98943.4"],
        "local_chart_display_zone":"UTC+08",
        "sampled_pixels_within_two_by_series":expected,
        "entry_marker_signal_time_and_lot":"2025-01-07 15:00 UTC, 1.125 BTC long",
        "lineage_scope":"The archived literal SWAP factor on this page resolves behaviorally to the chart instrument's same-hour close. The uppercase active instrument tab and aligned publisher prediction series establish this mapping for the recovered profile.",
    }
    put(EVIDENCE,{
        "id":3828,"classification":"Chart- and cash-reconciled publisher BTC native synthetic scope with separate tested ETH transfer.",
        "references":source,"artifact_sha256":local,"pine_runtime_sha256":RUNTIME_SHA,
        "author_evidence":interpreted,
        "raster":raster,
        "scope_assumptions":{
            "history":"300 completed historical hours warm the host. This matches the default documented first-history count and the four-fill native lifecycle. Zero history returns one native-model BTC position while 350 and 700 hours yield three; the longer alternatives have an extra early loss. Both alternate histories are preserved as diagnostics.",
            "indicator_and_factor":"Default windows and filters of the pinned source. The factor used by the authored SWAP request is the same contract close, with base-asset volume, first lag, volume interaction and log-volume. Each beta is a marginal covariance slope. The independent Decimal regression validates Pine's prediction, bands, RSI, factor and flags.",
            "entry":"Signal uses the completed current hour. Entry uses the next opening quote with the venue simulator side adjustment. Sizing floors 200% of modeled net equity divided by the new simulated fill price to 0.001 base units. Capital starts at the explicit saved 49,999 USDT.",
            "exit":"Source enables 3% stop and 5% target after the entry hour closes. When its bracket first qualifies in an hourly synthetic tick sequence, quote is the observed opening gap or observed hourly high/low plus the simulator side adjustment. Every price is witnessed in official minute candles. Native BTC stop witness 11:40 is six minutes after actual first threshold touch 11:34, showing why its hourly simulated fill differs from an immediate stop-market fill on real prints. ETH also has a one-minute difference. The performance rows use the native synthetic model.",
            "execution":"Reconstructed one tick adverse adjustment in each direction, 0.10 USDT BTC and 0.01 USDT ETH, embedded in gross. First take-profit hour and first stop hour match the archive. Source default stop/target applies after entry-bar completion, so potential prior extrema are excluded. No hour hits both armed brackets in this sample.",
            "costs_funding":"0.03% per-fill commission reconciles native BTC exactly. The public Binance rate/mark settlement is independently interval-joined. Funding at the order hour boundary is applied before simulated entry, based on the scheduled settlement event and observed same-hour timing. Native positive funding exceeds the independently rebuilt amount by about 0.05830 USDT. This discrepancy stays visible.",
            "drawdown":"Closed and hourly net marks measured independently. Net closed drawdown divided by the starting seed goes in the workbook. BTC's additional peak-equity-relative figure rounds to the native 7.170%.",
            "ETH_transfer":"Apply the same configuration and same-contract factor to the Binance ETH perpetual. It has one closed trade in the recovered clock. An alternate 0.05% commission run compounds its own fees and size for each trade. Tick size is transferred according to the official execution price precision.",
        },
        "warmup_and_native_batch_controls":{
            k:{case:{"entry_count":sum(a["id"] in ("Long","Short") for a in result["strategy"]["orders"]),"filled_orders":len(result["strategy"]["orders"])}
               for case,result in v["tape"].items() if case in ("0-0.03","300-0.03","350-0.03","700-0.03")}
            for k,v in model.items()
        },
        "markets":markets,"results":rows})
    put(COMPANION,{
        "classification":"Native BTC chart and four fill economics reconciled, same-contract ETH model tested.",
        "coverage":[[3828,"Tested · publisher SWAP mapping and native fill economics",
            "The uppercase SWAP alias tracks the trading contract's hourly close. All 338 visible prediction/band pixels matched. Four reconstructed BTC fills give exact native gross and fees, and the funding tape leaves a 0.0583 USDT estimate residual. Independent source math and venue candles support the distinct same-contract ETH transfer."]],
        "results":rows,"source_report":EVIDENCE,"source_report_sha256":h(ROOT/EVIDENCE),"verifier":"assemble_fmz3828_r92.py"})
    for row in rows:
        print(row["market"],row["trades"],row["net_wins"],row["gross"],row["net"],row["net_dd"],flush=True)
    print("Companion",h(ROOT/COMPANION),"Evidence",h(ROOT/EVIDENCE),flush=True)

if __name__=="__main__":
    main()
