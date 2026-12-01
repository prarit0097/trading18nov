"""Build the workbook coverage rows and matched spot-hedge diagnostics."""
from datetime import UTC,datetime
from decimal import Decimal as D
from pathlib import Path
import gzip
import json
import orjson
from screen60 import ROOT,FIX,digest

CASH=FIX**2
PUBLIC_ID={1256:302834,1257:298752}
TUTORIAL={1256:7666,1257:7593}
ARTICLES={
    1256:"https://www.fmz.com/digest-topic/7666",
    1257:"https://www.fmz.com/digest-topic/7593"
}

def read(file):
    return orjson.loads((ROOT/file).read_bytes())

def main():
    job=read("job60.json")
    proof=read("verified60.json")
    screen=read("rate-screen60.json")
    catalog=read("pinned-catalog.json")
    assert proof["input_job_sha256"]==digest(ROOT/"job60.json")
    assert proof["verifier_sha256"]==digest(ROOT/"verify60.py")
    assert proof["raw_depth_sources_and_fx"]==[{"slot":i,"raw_rows_matched_at_fill_polls":22} for i in range(3)]
    anchor=D(str(job["fx_anchor"]["mid_quote"]))
    term_quotes=[orjson.loads(gzip.decompress((ROOT/entry["name"]).read_bytes()))[5] for entry in job["prepared"]]
    observed_anchor=(D(term_quotes[2][1][0][0])+D(term_quotes[2][2][0][0]))/(2*FIX)
    assert observed_anchor==anchor
    assert len({len(proof["scores"][str(i)]["pairs"]) for i in (1256,1257)})==1
    results,coverage,audits,publish=[],[],{},{}
    for i in (1256,1257):
        key=str(i)
        one=read(f"native60-{i}-first.json")
        info=proof["scopes"][key]
        p=proof["scores"][key]
        assert info["receipt_sha"]==digest(ROOT/f"native60-{i}-repeat.json")
        assert (ROOT/f"native60-{i}-first.json").read_bytes()==(ROOT/f"native60-{i}-repeat.json").read_bytes()
        initial_wealth=sum(D(w[1])/CASH*rate + D(w[0])/FIX*(D(book[1][0][0])+D(book[2][0][0]))/(2*FIX)*rate
                           for w,book,rate in zip(info["initial"],term_quotes[:2],(anchor,D(1)),strict=True))
        before,fees,after=(D(p[k]) for k in ("gross","fees","net"))
        assert before-fees==after and p["gross_wins"]==p["net_wins"]==0
        assert D(p["fixed_anchor_reported_net"])>0 and after<0
        assert initial_wealth>20000
        row={"id":i,"group":"Exact authored FMZ spot / cross-quote with recorded FX",
             "period":"2021-06-01 UTC",
             "market":"OKX ETH/BTC + Huobi ETH/USDT; Huobi BTC/USDT valuation",
             "interval":"500 ms capture grid; source 1 s polling plus order wait",
             "exit":"Both spot hedge order quantities fully match; ETH inventory conserved",
             "quote_currency":"USDT","trades":len(p["pairs"]),"unsettled":0,
             "gross":float(before),"fees":float(fees),"after_fees":float(after),
             "execution":0,"funding":0,"net":float(after),
             "gross_wins":p["gross_wins"],"fee_wins":p["net_wins"],"net_wins":p["net_wins"],
             "gross_dd":float(D(p["gross_dd"])),"fee_dd":float(D(p["net_dd"])),"net_dd":float(D(p["net_dd"])),
             "net_dd_pct":float(D(p["net_dd"])/initial_wealth)}
        results.append(row)
        coverage.append([i,"Tested - unchanged cross-quote FMZ JS and recorded books",
                         "On a compatible OKX/Huobi historical day, 22 full spot hedge pairs replayed with timestamped depth on both execution venues and native BTC/USDT valuation. This scenario used a dated SetRate binding and ETH/BTC precision. The fixed-rate reported value differs from contemporaneous executable-currency P&L."])
        audits[key]={"first_order":one["orders"][:2],"first_fills":one["fills"][:2],
                     "replayed_scope_end":one["finalReason"],"replay_counts":one["counters"],
                     "ledger_receipt_sha256":info["receipt_sha"],
                     "valuation_usdt":{k:v for k,v in p.items() if k!="pairs"},
                     "initial_seed_marked_equity_usdt":str(initial_wealth),
                     "cash_holdings_native_atoms_end":info["final"],
                     "cash_holdings_native_atoms_start":info["initial"],
                     "per_pair_currency_valuation":p["pairs"]}
        publish[key]={"author_page":f"https://www.fmz.com/strategy/{PUBLIC_ID[i]}","tutorial":ARTICLES[i],
                      "pinned_document":catalog[key]["source"],
                      "source_sha256":job[key]["source_sha256"],"pinned_source_sha256":job[key]["pinned_markdown_sha256"],
                      "author_html_sha256":job[key]["author_html_sha256"],
                      "publisher_parameters":job[key]["default_params"],
                      "scenario_parameters":one["config"]}
    base=screen["fixed_vs_current_conversion"]
    out={
        "schema":"fmz_cross_quote_verified_causal_spot_replay_v1",
        "coverage":coverage,"results":results,"publisher":publish,
        "scope":{
            "scenario":"2021-06-01 UTC, spaced scans of reconstructed order books for OKX ETH/BTC, Huobi ETH/USDT and Huobi BTC/USDT. Starting balances were 3 ETH per venue plus 10,000 USDT equivalent per quote wallet.",
            "date_selection":"June 1 is a public archive day in the publisher's illustrated May to June period, with the same trial venues. The OKX quote leg was chosen as ETH/BTC to actually test cross-currency behavior.",
            "author_example":"The #1256 screenshots are a separate author simulation. They show May 8 to June 12 2021, simulated ticks, OKEX ETH/USDT and Huobi ETH/USDT, identity rates, 30/3 USDT absolute thresholds, slidePrice 10 and 0.15% maker/0.20% taker fields. The present scenario keeps the catalogued 4% trigger and catalogued risk/sizing defaults.",
            "scenario_overrides":"rateA is the first usable captured Huobi BTC/USDT quote midpoint (37,260.395 USDT/BTC). The OKX price precision is five decimal places, the observed ETH/BTC price grid. No runtime parameter-change commands. The JavaScript files were unchanged.",
            "setrate":"Source receives OKX quote Balance and book prices multiplied by rateA once at launch. Order prices are divided by the same value and truncated to native price increments. ETH amounts remain in base units, rounded down to 0.001 ETH.",
            "execution":"Modeled both author Go order submissions at the same causal book cut with zero added transmission delay, single-use recorded displayed capacity and 0.20% quote fee on each taker execution. Per-order exchange rejection from an unavailable private account or historical latency is outside the model. Each author 500 ms wait and follow-up balance refresh was preserved.",
            "gross_and_net":"Economic per-pair cash differences in BTC were valued against the correctly sided live-captured Huobi BTC/USDT depth at that order time. No third FX order is part of either strategy. Gross excludes the two modeled execution fees. Net includes them. Terminal valuation uses the final capture for the accumulated BTC quote balance change and reflects BTC exposure retained after the hedge.",
            "drawdown":"Maximum cumulative drawdown of event-time executable-FX valued pair outcomes. Percentage uses the initial marked USDT-equivalent value of both cash wallets and both ETH inventories.",
            "scope_limit":"This is one archived spot day with an explicitly captured launch fixing. It measures this replay scenario, with no probability estimate for future trading. Both sources depleted the same pre-funded 3 ETH selling inventory, leaving ETH transfer between venues unmodeled."
        },
        "conversion_screen":base,
        "quote_inputs":job["quotes"],"market_inputs":job["depth_trades"],
        "audits":{
            "raw_depth_rows_matched_at_order_times":proof["raw_depth_sources_and_fx"],
            "prepared_inputs":job["prepared"],"replays":audits,
            "source_first_usable_BTC_USDT":job["fx_anchor"],
            "verifier_sha256":proof["verifier_sha256"]
        },
        "references":[
            "https://www.fmz.com/syntax-guide/fun/exchange/exchange.setrate",
            "https://www.fmz.com/syntax-guide/fun/exchange/exchange.setprecision",
            "https://www.fmz.com/syntax-guide/fun/threads/exchange.go",
            "https://www.fmz.com/upload/asset/16ec60cc3fa9790ce6d0.png?width=1300",
            "https://www.fmz.com/upload/asset/1731f543e6e347d5e880.png?width=1300",
            "https://docs.tardis.dev/downloadable-csv-files/data-types#book_snapshot_5",
            "https://docs.tardis.dev/historical-data-details/okex",
            "https://docs.tardis.dev/historical-data-details/huobi.md"
        ],
        "reproduction_sha256":{n:digest(ROOT/n) for n in (
            "screen60.py","depth60.py","prepare60.py","run60.cjs","verify60.py",Path(__file__).name,
            "rate-screen60.json","job60.json","verified60.json","native60-1256-first.json","native60-1256-repeat.json",
            "native60-1257-first.json","native60-1257-repeat.json")}
    }
    output=ROOT/"fmz-native-round60-1256-1257-cross-quote.json"
    output.write_text(json.dumps(out,ensure_ascii=True,indent=2)+"\n",encoding="utf8",newline="\n")
    print(output.name,digest(output),flush=True)
    print(results,flush=True)

if __name__=="__main__":
    main()
