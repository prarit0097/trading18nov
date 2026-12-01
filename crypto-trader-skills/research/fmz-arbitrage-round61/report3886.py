"""Create the workbook row for the independently audited historical BTC spot case."""
from datetime import UTC,datetime
from decimal import Decimal as D
from pathlib import Path
import json
from prepare4352 import ROOT,digest

def read(p):
    return json.loads((ROOT/p).read_bytes())

def main():
    ledger=read("verified3886.json")
    job=read("job3886.json")
    title=read("pinned-catalog.json")["3886"]
    assert ledger["verifier_sha"]==digest(ROOT/"verify3886.py")
    assert ledger["proof_sha"]==digest(ROOT/"native3886-first.json")==digest(ROOT/"native3886-repeat.json")
    assert ledger["exact_valid_both_leg_cycles"]==2 and len(ledger["rejections"])==1
    scores=ledger["pnl_USDT"]
    before,fees,after=[D(scores[n]) for n in ("gross","fees","net")]
    assert before-fees==after
    assert scores["gross_wins"]==scores["net_wins"]==2
    draw=D(scores["net_dd"])
    row={
        "id":3886,"group":"Authored FMZ spot / fee-aware paired order replay",
        "market":"Binance and Huobi BTCUSDT spot","period":"2020-04-01 UTC",
        "interval":"300 ms modeled callback; exchange-native quotes and captured book levels",
        "exit":"Both venue limits fully match recorded depth, followed by the original balance check",
        "quote_currency":"USDT","trades":2,"unsettled":0,
        "gross":float(before),"fees":float(fees),"after_fees":float(after),
        "execution":0,"funding":0,"net":float(after),
        "gross_wins":2,"fee_wins":2,"net_wins":2,
        "gross_dd":float(D(scores["gross_dd"])),"fee_dd":float(draw),"net_dd":float(draw),
        "net_dd_pct":float(draw/D(scores["initial_equity"]))
    }
    coverage=[3886,"Tested - exact spot hedge with recorded two-venue book",
              "Full recorded Apr 1 2020 BTCUSDT quote/book replay with unchanged source and author example funding. Two completed modeled hedge pairs with independently verified depth and balance, one rejected standalone buy. Source summary floors native BTC too early, so workbook P&L uses atom-level reconciled accounting."]
    raw=ledger["rejections"][0]
    output={
        "schema":"fmz_causal_btc_spot_two_venue_hedge_v1","coverage":[coverage],"results":[row],
        "source":{"author":"https://www.fmz.com/strategy/194150","pinned_document":title["source"],
                  **job["publisher_provenance"],"numeric_and_typed_defaults":job["defaults"]},
        "scope":{
            "assigned_venue_and_time":"Binance BTCUSDT and Huobi BTCUSDT on Apr 1 2020 UTC. This is the public recorded day following the first author publication. The author did not name the venue pair or dates.",
            "initial_seed":"The described example supplies quote cash to one exchange and BTC to the other. The replay assigns 3,000 USDT to Binance and 0.45 BTC to Huobi, with neither venue receiving the other asset.",
            "parameters":"All numeric and typed parameters match the author's HTML. The quoted-dollar illustration uses native USDT, so both legs use the same currency. The source has no exchange-rate API call.",
            "modeled_exchange_inputs":"Fee 0.10% Binance and 0.20% Huobi each side, buys charged in BTC and sells in USDT. Both venue minimums are modeled as 0.001 BTC and 10 USDT, with six order-amount decimals. Native price truncation follows the recorded cent grids. Historical private account fee tier and min-order payload were unavailable.",
            "execution":"Each exact limit order is submitted in source order at a 300ms recorded capture cutoff with no added transport delay. Available depth is filled only inside submitted limits and at recorded prices, and each consumed capacity is used once. Buy funds are reserved at the submitted limit. The original balance check runs on the next 300ms tick. The authored SMS setting is disabled and its callback is never exercised.",
            "pnl":"Pair gross P&L comprises USDT cash delta plus the gross BTC difference at the author's contemporaneous two-venue bid average. Buy fee inventory is valued using the same mark and quote fees are subtracted directly. Drawdown is over completed pairs. The rejected standalone attempt contributes zero and is preserved in the audit. These results describe a single small historical execution model.",
            "source_profit_issue":"After first pair the true total is 0.4499998 BTC. The strategy rounds down to 0.449 BTC before calculating its Profit display, making the first log negative and introducing roughly a 0.001 BTC valuation error. Exact balances provide economic scoring.",
            "rejected_attempt":"On the second opportunity the order required 1238.69766042 USDT at the submitted price. Huobi had 1237.95912 USDT. The source's cash sizing does not reserve the full proposed price after adding its hedge offset. Failed buy acknowledgement prevents the sell leg."
        },
        "rejected_event_utc":datetime.fromtimestamp(raw["time"]/1000000,UTC).isoformat(),
        "raw_quote_sources":job["seen_signal_reference"]["files"],"depth_and_trades":job["dataset_refs"],
        "staged_capture_manifest":job["prepared"],"independent_ledger":ledger,
        "references":[
          "https://www.fmz.com/strategy/194150",
          "https://docs.tardis.dev/historical-data-details/binance",
          "https://docs.tardis.dev/historical-data-details/huobi.md",
          "https://docs.tardis.dev/downloadable-csv-files/data-types#book_snapshot_5",
          "https://www.binance.com/en/support/announcement/detail/75e7ec0fd096403f9733e0e2688feb8b",
          "https://square.htx.com/huobi-global-lowers-fees-for-institutional-high-volume-traders/"
        ],
        "reproduction_sha256":{name:digest(ROOT/name) for name in ("download3886.py","prepare4352.py","screen3886.py","prepare3886.py",
               "run3886.cjs","verify3886.py",Path(__file__).name,"verified3886.json","job3886.json","native3886-first.json","native3886-repeat.json")}
    }
    to=ROOT/"fmz-native-round61-3886-binance-huobi-spot.json"
    to.write_text(json.dumps(output,ensure_ascii=True,indent=2)+"\n",encoding="utf8",newline="\n")
    print(to.name,digest(to),row,flush=True)

if __name__=="__main__":
    main()
