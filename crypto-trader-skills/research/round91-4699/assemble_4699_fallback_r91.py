"""Publish separate chart-evidenced #4699 proxy replay workbook rows."""
from decimal import Decimal as D
import json
from pathlib import Path
import sys

sys.dont_write_bytecode=True
from replay_fmz4699_fallback_r91 import ROOT, START, STOP, SOURCE_SHA, FMZ_SRC_SHA, RUNTIME_SHA, hash_

EVIDENCE="fmz-native-round91-4699-hourly-close-evidence.json"
COMPANION="fmz-native-round91-4699-hourly-close.json"

def save(name,d):
    (ROOT/name).write_text(json.dumps(d,ensure_ascii=False,default=str,indent=2)+"\n",encoding="utf8",newline="\n")

def main():
    journal=json.loads((ROOT/"r91-4699-verified-fallback-ledger.json").read_bytes())
    outcomes={}
    bounds={}
    rows=[]
    for pair,data in journal.items():
        replay=data["base_quote_model"]
        control=data["regular_taker_cost_control"]
        x=replay["closed"]
        dd=replay["closed_dd"]
        wins=replay["win_count"]
        t=replay["trades"]
        p=replay["terminal_position"]
        amount=lambda key:float(D(x[key]))
        assert len(data["independent_checks"]["prefixes"])==8 and len(replay["equity_marked"])==720
        assert D(x["after"])+D(x["funding"])==D(x["net"])
        assert D(x["gross"])-D(x["fees"])==D(x["after"])
        rows.append({
            "id":4699,"market":pair,
            "group":"FMZ Pine · publisher BTC hourly-close profile" if pair=="BTCUSDT" else "FMZ Pine · hourly-close profile ETH transfer",
            "period":"2023-09-29 16:00 UTC to 2023-10-29 16:00 UTC exclusive",
            "exit":"SL/TP wick trigger followed by close-price limit exit",
            "interval":"1h","archive_interval":"1h","currency":"USDT",
            "trades":len(t),"unsettled":int(p is not None),
            "gross_wins":wins["gross"],"fee_wins":wins["after"],"net_wins":wins["net"],
            "gross":amount("gross"),"fees":amount("fees"),"after_fees":amount("after"),
            "execution":0.0,"funding":amount("funding"),"net":amount("net"),
            "gross_dd":float(D(dd["gross"]["usdt"])),"fee_dd":float(D(dd["after"]["usdt"])),
            "net_dd":float(D(dd["net"]["usdt"])),"net_dd_pct":float(D(dd["net"]["start_fraction"])),
        })
        outcomes[pair]={
            "archive_receipts":data["manifest"],"verified_fill_clocks":data["fill_clocks"],
            "source_clock_witnesses":data["independent_checks"],"round_trip_closed_cashflows":t,
            "terminal_position":p,"terminal_marked_net":replay["terminal_marked_net"],
            "terminal_native_quote_mark":replay["native_final_quote_mark"],"marked_dd":replay["marked_dd"],
            "funding_settlement_events":replay["fund_events"],
            "funding_rate_tape":[{"actual_millisecond_timestamp":t,"signed_cash":amt,"mark_basis":source}
                                  for t,amt,source in replay["held_funding"]]
        }
        bounds[pair]={
            "0.01_percent_each_leg":x,"0.05_percent_each_leg":control["closed"],
            "0.05_percent_marked_drawdown":control["marked_dd"],
            "0.05_percent_terminal_marked_net":control["terminal_marked_net"],
        }
    btc=outcomes["BTCUSDT"]["source_clock_witnesses"]["source_marked"]
    assert btc["native_marker_matches"]==10
    assert D(btc["calculated_free_usdt"]).quantize(D(".1"))==D("50349.4")
    assert D(btc["source_funding_reconciliation_difference"])<D(".01")
    refs={
        "FMZ archive":"https://www.fmz.com/strategy/430668",
        "FMZ published chart":"https://www.fmz.com/upload/asset/124add98502a6f7844f.png",
        "Pine publisher":"https://www.tradingview.com/script/EmtrWuhL/",
        "Simulated-tick FMZ quote model":"https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching",
        "Binance funding history":"https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History",
        "Binance fee reference":"https://www.binance.com/en-AU/support/faq/detail/360033544231",
    }
    artifacts={
        f:hash_(ROOT/f) for f in ("source-4699.md","tradingview-author.pine","replay_fmz4699_fallback_r91.py",
           "assemble_4699_fallback_r91.py","funding-BTCUSDT.json","funding-ETHUSDT.json",
           "r91-4699-verified-fallback-ledger.json","fmz-native-round83-4699-publisher-clock-evidence.json")
    }
    assert artifacts["source-4699.md"]==FMZ_SRC_SHA and artifacts["tradingview-author.pine"]==SOURCE_SHA
    save(EVIDENCE,{
        "id":4699,
        "classification":"Publisher-reconciled hourly crypto close profile with exact native BTC closed gross and separate simulated ETH transfer. External USI:PCC execution profile remains Pending.",
        "references":refs,"artifact_sha256":artifacts,
        "previous_exact_provider_clock_evidence_sha256":"0914a8477e6a77b59cd1c8d7bc2886c7271d956fa72adec6c2fd06e70d6d1df8",
        "compiled_broker_sha256":RUNTIME_SHA,
        "publication_scope":{
            "earliest_utc_ms":START,"last_instant_exclusive_utc_ms":STOP,
            "fmz_display_time":"UTC+08", "perpetual":"Binance Futures USD-M", "bars":720,
            "source_size_cash_usdt":10000,"account_seed_usdt":50000,"order_quantity_step":"0.001",
            "external_feed":"The original Pine source requests daily USI:PCC. The archived exact external values and historical availability investigations were completed separately. The 24/7 availability clock and associated crypto order ledger are unresolved.",
            "observed_hourly_close_profile":"Replacing the request result with the current archived hourly contract close preserves the original 20-bar/30-bar band calculations and matches every digitized native BTC trade marker. Tested exact USI:PCC clock choices tied at most two marker times. The result establishes the chart-evidenced input/behavior over this interval. It does not identify the original FMZ implementation or provider switch.",
            "fill_time":"Signals evaluate after the candle closes. Market entry is next opening. The active limit exit uses the source exit order ID and full-position reservation. An independent Decimal state machine and Pine broker agree on all timestamps, sizes, entry signals, and rolling indicators. Eight chronological prefix runs per asset agree with full-history fills before their respective cutoffs.",
            "fills_and_cost":"Add 0.001 to raw opening print for long entry and subtract 0.001 for exit as a reconstructed FMZ simulated quote adjustment. Archived 15m opens corroborate each hourly opening print. The 0.01% simulation commission on transacted notional matches the BTC author bridge. The additional 0.05% fee case uses the same fills and market funding tape. Historical day-level hourly open quotes support the modeled fills and volume, with order queue or actual exchange execution outside scope.",
            "funding":"Binance published funding times and rates. When API settlement mark is absent, use the official Binance hourly mark opening value. An independent interval join checks funding per lot. A funding event at the exact fill millisecond is charged to the previously held position. The closed BTC net differs from the published display estimate by approximately 0.00206 USDT.",
            "closed_drawdown":"Max peak-to-trough on the closed equity path. Return percentage uses starting seed. BTC 0.509981032% rounds to the screenshot's 0.510%. Marked hourly equity drawdown and terminal positions are retained separately.",
            "terminal_native_inconsistency":"The publisher summary shows 20 counted events and flat position/margin fields, while the plotted final marker shows a long at 2023-10-29 03:00 UTC. The first 20 fills reconcile the 10 closed pairs. Including the final 0.293 BTC open, its entry fee and held funding, and 10% frozen margin gives free USDT 50349.44309, which rounds to the publisher displayed 50349.4. Terminal status and aggregate display fields are kept distinct; no terminal exit is introduced."
        },
        "verified_markets":outcomes,"cost_sensitivity":bounds,"results":rows,
    })
    save(COMPANION,{
        "classification":"Chart-evidenced hourly-close strategy verified. Original USI:PCC release behavior remains unresolved.",
        "coverage":[[4699,"Tested · publisher-matched hourly-close profile",
             "Archived crypto hourly close reproduces all 10 visible native BTC markers and exact closed gross. A native fee and quote witness, public funding proxy and free-balance reconciliation validate the scope. Independent BTC/ETH models settle 18 closed trades and keep the final BTC lot open. Literal USI:PCC availability remains unresolved."]],
        "results":rows,"source_report":EVIDENCE,"source_report_sha256":hash_(ROOT/EVIDENCE),
        "verifier":"assemble_4699_fallback_r91.py",
    })
    for x in rows:
        print(x["market"],x["trades"],x["net_wins"],x["gross"],x["net"],x["net_dd"],flush=True)
    print("Companion",hash_(ROOT/COMPANION),"Evidence",hash_(ROOT/EVIDENCE),flush=True)
if __name__=="__main__":
    main()
