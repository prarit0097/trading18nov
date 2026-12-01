"""Verify the one-shot plugin and emit its separate market evidence."""
from collections import Counter
from datetime import UTC,datetime
from decimal import Decimal as D
from pathlib import Path
import csv
import gzip
import json
import re
from prepare4352 import ROOT,CUT,digest,publisher

def load(p):
    return json.loads((ROOT/p).read_bytes())

def main():
    job=load("job4352.json")
    source,params,source_proof=publisher(4352)
    assert job["source"]==source and job["defaults"]==params and job["publisher"]==source_proof
    assert source.count("exchange.CreateOrder(")==2
    assert not re.search(r"\bwhile\b|\bSleep\s*\(|\bGetRecords\s*\(",source)
    assert all(c not in source for c in ("BTC_USDT","ETH_USDT","GetOrder(","GetTrades("))
    first=ROOT/"native4352-first.json"
    repeat=ROOT/"native4352-repeat.json"
    assert first.read_bytes()==repeat.read_bytes()
    native=load(first.name)
    assert native["job_sha256"]==digest(ROOT/"job4352.json") and native["host_sha256"]==digest(ROOT/"probe4352.cjs")
    assert native["source_sha256"]==source_proof["source_sha256"]
    for item in job["inputs"].values():
        if item["status"]==200:
            assert digest(ROOT/item["file"])==item["sha256"]
    verbs={}
    for label,probe in native["probes"].items():
        assert [x[0] for x in probe["traces"]][:5]==["SetContractType","SetMarginLevel","GetMarkets","GetTicker","GetTicker"]
        verbs[label]=[x["side"] for x in probe["orders"]]
    default=native["probes"]["publisher_default"]
    assert verbs=={"publisher_default":["buy","sell"],"alternate_direction":["sell","buy"],
                   "no_position_close_probe":[],"conditional_close_from_seed":["closebuy","closesell"],
                   "conditional_reverse_from_seed":["closebuy","sell","closesell","buy"],"cold_backtest_metadata_probe":[]}
    assert "AmountPrecision" in native["probes"]["cold_backtest_metadata_probe"]["error"]["message"]
    proof=[]
    for order in default["orders"]:
        inst=order["symbol"].replace("_","-").replace(".swap","-SWAP")
        table=job["market_rows"][inst]
        current={}
        for kind in ("book_snapshot_5","trades","quotes"):
            key=f"{inst}/{kind}"
            with gzip.open(ROOT/job["inputs"][key]["file"],"rt",encoding="ascii",newline="") as rows:
                prev=None
                for row in csv.DictReader(rows):
                    if int(row["local_timestamp"])>CUT:
                        assert int(row["local_timestamp"])==table[kind]["next_capture_us"]
                        break
                    prev=row
            assert prev==table[kind]["witness"]
            current[kind]=prev
        last=D(current["trades"]["price"])
        face=D(job["contract_face_base_assumption_by_symbol"][inst])
        precision=table["trades"]["amount_precision"]
        grain=D(10)**precision
        needed=int(D(params["VALUE"])/last/face*grain)/grain
        assert D(str(order["quantity"]))==needed
        side="asks" if order["side"]=="buy" else "bids"
        top=D(current["book_snapshot_5"][f"{side}[0].price"])
        cap=D(current["book_snapshot_5"][f"{side}[0].amount"])
        assert order["bbo"]["sufficient_visible_contracts"] and cap>=needed
        assert D(str(order["bbo"]["notional_if_crosses_visible_depth"]))==top*needed*face
        assert order["bbo"]["native_book_time"]==current["book_snapshot_5"]["local_timestamp"]
        proof.append({"symbol":order["symbol"],"side":order["side"],
                      "last_trade_price":str(last),"last_trade_id":current["trades"]["id"],
                      "quantity_contracts":str(needed),"quote_top_price":str(top),
                      "visible_side_quantity_contracts":str(cap),"conditional_notional_USDT":str(top*needed*face)})
    report={
        "schema":"fmz_manual_command_plugin_scope_diagnostic_v1",
        "coverage":[[4352,"Excluded candidate - one-shot TON/DOT order plugin",
                     "Exact publisher defaults are TON and DOT. A single externally supplied command opens, closes or reverses two positions. The source contains no autonomous timed entry/exit lifecycle. The dated order witness assesses commands and book capacity. Performance remains unmeasured."]],
        "results":[],
        "exclusion_candidate":{
            "id":4352,"publisher_page":"https://www.fmz.com/strategy/455638","classification":"FMZ Plugin",
            "default_markets":["TON_USDT.swap","DOT_USDT.swap"],
            "allow_caller_supplied_symbols":True,
            "author_strategy_lifecycle":"One invocation takes caller direction and returns after market order submission. It has no market-scanning loop, entry clock, scheduled hold, autonomous close, fill polling or execution confirmation.",
            "separate_chart": "The related author's chart shows BTC_USDT.swap as a display benchmark. This plugin places orders only on its two caller-selected symbols. A related chart or autonomous pair strategy is a separate source.",
            "win_rate":None,"gross_PnL":None,"net_PnL":None,"drawdown":None,
            "metric_status":"Unmeasured (original external invocation/settlement path absent)."
        },
        "publisher":{"exact_defaults":params,"exact_source":source_proof,
                     "pinned_document":load("pinned-catalog.json")["4352"]["source"]},
        "historical_command_evidence":{
            "day":"2024-08-01","cut_capture_utc":datetime.fromtimestamp(CUT/1000000,UTC).isoformat(),
            "venue":"OKX linear TON-USDT and DOT-USDT perpetual in modeled live GetMarkets layout",
            "origin":"Each ticker Last is the most recently received actual signed trade. Latest reconstructed depth and top-of-book receipts were independently re-read from the raw archives.",
            "mark_to_market_or_settlement":"Unmeasured",
            "default_order_capacity_witness":proof,"all_command_verbs":verbs,
            "market_binding":{
                "assumed_face_values":job["contract_face_base_assumption_by_symbol"],
                "size_grid":"Whole contract amount precision observed across the entire signed-print archive for both markets.",
                "limitation":"The 1 TON and 1 DOT face values come from public contract references. The actual Aug 1 GetMarkets payload and account position mode were not recovered. Metadata API was HTTP 401. Example intent quantities are conditional on this identified face-value binding. Separate seeded close/reverse probes are behavior controls, with hypothetical positions.",
                "cold_snapshot":"FMZ documents GetMarkets initially returns only a default market in backtests. The cold snapshot control submits zero orders and fails at AmountPrecision. The code caches this first map before GetTicker calls. Live catalog control supplies both markets."
            },
            "receipts_sha256":digest(first.name if first.is_file() and not first.is_absolute() else first)
        },
        "market_inputs":job["inputs"],
        "reproduction_sha256":{n:digest(ROOT/n) for n in ("download4352.py","prepare4352.py","probe4352.cjs",Path(__file__).name,
                    "job4352.json","native4352-first.json","native4352-repeat.json")},
        "references":[
            "https://www.fmz.com/strategy/455638",
            "https://www.fmz.com/strategy/455637",
            "https://www.fmz.com/syntax-guide/fun/market/exchange.getmarkets",
            "https://www.fmz.com/syntax-guide/fun/trade/exchange.createorder",
            "https://www.okx.com/id/help/okx-to-enable-margin-trading-savings-and-list-perpetual-for-ton",
            "https://www.okx.com/pt-pt/help/margin-trading-and-savings-for-dot-and-dotusdt-perpetual-swap-now-available-again",
            "https://docs.tardis.dev/historical-data-details/okex-swap"
        ]
    }
    out=ROOT/"fmz-native-round61-4352-manual-order-plugin.json"
    out.write_text(json.dumps(report,ensure_ascii=True,indent=2)+"\n",encoding="utf8",newline="\n")
    print(out.name,digest(out),proof,flush=True)

if __name__=="__main__":
    main()
