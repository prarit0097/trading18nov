"""Check whether three fixed KuCoin trade tapes contain a source-consistent paired signal."""
import argparse
from datetime import UTC, datetime
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import inf, nextafter
from pathlib import Path

def choose_pair(entries, exits):
    for exit_ in exits:
        for entry in entries:
            if entry["boundary"] >= exit_["boundary"]:
                break
            if entry["width"] < exit_["width"]:
                return entry, exit_
    return None

def sample(module, candidate):
    return {"utc":module.utc(candidate["receipt"]), "boundary_utc":module.utc(candidate["boundary"]),
            "truncated_price":candidate["price"], "raw_price":str(candidate["raw_price"]),
            "lower":str(candidate["low"]), "upper":str(candidate["high"]), "width":str(candidate["width"])}

def check(module, source, root, receipt):
    date = receipt["date_utc"]
    module.START = int(datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp()) * module.SECOND
    module.END = module.START + 86_400 * module.SECOND
    raw = root / receipt["file"]
    assert raw.stat().st_size == receipt["bytes"] and module.digest(raw) == receipt["sha256"]
    candidates, extrema, stats = module.trade_census(raw)
    assert stats["event_after_receipt"] == 0
    for item in candidates:
        top, bottom = float(item["high"]), float(item["low"])
        item["width"] = (top-bottom)/(top+bottom)
    above = [c for c in candidates if c["price"] > c["high"]]
    below = [c for c in candidates if c["price"] < c["low"]]
    short_entries = [c for c in candidates if c["price"] < c["high"]]
    chronological_long_pairs = sum(entry["boundary"] < close["boundary"] for close in below for entry in above)
    long_pairs = 0
    for close in below:
        long_pairs += sum(entry["boundary"] < close["boundary"] and entry["width"] < close["width"] for entry in above)
    long = choose_pair(above,below)
    confirmed = None
    if long:
        purchase, exit_ = long
        valve = nextafter(purchase["width"],inf)
        assert valve <= exit_["width"]
        entered = module.exact_source(source,purchase,extrema,0,valve)
        stopped = module.exact_source(source,exit_,extrema,1,valve)
        assert len(entered)==len(stopped)==1 and entered[0][1:]==("buy",3,1,purchase["price"])
        assert stopped[0][1:]==("sell",3,1,exit_["price"])
        confirmed = {"entry":sample(module,purchase),"later_exit":sample(module,exit_),
                     "fixed_common_valve_interval":{"lower_exclusive":str(purchase["width"]),"upper_inclusive":str(exit_["width"])},
                     "exact_source_intents": [entered,stopped]}
    short_controls=[]
    for cross in above:
        before = next((e for e in short_entries if e["boundary"] < cross["boundary"]),None)
        if before is None:
            continue
        ask = module.exact_source(source,cross,extrema,-1,cross["width"])
        assert len(ask)==1 and ask[0][1:]==("buy",3,-1,cross["price"])
        short_controls.append((cross,ask))
    closest_up = max(candidates,key=lambda x:x["price"]-x["high"])
    closest_down = min(candidates,key=lambda x:x["price"]-x["low"])
    return {"date_utc":date,"input":receipt,"market_validation":stats,
            "causal_prefixes":len(candidates),"above_upper":len(above),"below_lower":len(below),
            "chronological_long_entry_and_exit_pairs":chronological_long_pairs,
            "one_common_valve_distinct_boundary_long_candidates":long_pairs,
            "first_above_upper":sample(module,above[0]) if above else None,
            "first_below_lower":sample(module,below[0]) if below else None,
            "first_paired_long":confirmed,"negative_size_short_exit_controls":len(short_controls),
            "first_negative_size_exit":({"witness":sample(module,short_controls[0][0]),"call":short_controls[0][1]} if short_controls else None),
            "closest_upper_gap_usdt":str(closest_up["price"]-closest_up["high"]),
            "closest_lower_gap_usdt":str(closest_down["price"]-closest_down["low"])}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("scratch","prior","source"):
        p.add_argument(arg,type=Path)
    args=p.parse_args()
    spec=spec_from_file_location("historical_5661",args.prior)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.digest(args.source)==module.SOURCE_DOC
    fence=chr(96)*3
    source=args.source.read_text(encoding="utf-8").split(f"{fence} python\n",1)[1].split(f"\n{fence}",1)[0]+"\n"
    import hashlib
    assert hashlib.sha256(source.encode()).hexdigest()==module.SOURCE_CODE
    program=compile(source,"pinned-fmz-5661","exec")
    index=json.loads((args.scratch/"archive-receipts.json").read_bytes())
    assert module.digest(args.scratch/"protocol.md")==index["protocol_sha256"]
    assert [r["date_utc"] for r in index["tapes"]]==["2024-04-01","2024-05-01","2024-06-01"]
    reports=[check(module,program,args.scratch,tape) for tape in index["tapes"]]
    output={"strategy_id":5661,"sessions":reports,"results":[],
            "coverage":[[5661,"Pending · three more KuCoin sessions show no valid paired signals",
                          "April through June 2024 produced no long entry and later exit under one fixed valve. In May, 82 held-short exit probes pass a negative position quantity directly to the buy order. Exact original configuration, order semantics and a completed lifecycle remain unverified."]],
            "references":["https://www.fmz.com/strategy/207155","https://docs.tardis.dev/historical-data-details/kucoin-futures",
                          "https://www.kucoin.com/docs-new/rest/futures-trading/orders/add-order"],
            "scope":"Paired first-second price conditions only. The long entry valve is strict. The exit must not open a second sell immediately. The unchanged short exit passes the signed negative position as order size. No order placement or fill is modeled here."}
    path=args.scratch/"kucoin-spring5661.json"
    path.write_text(json.dumps(output,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps([{"day":x["date_utc"],"prefixes":x["causal_prefixes"],"up":x["above_upper"],"down":x["below_lower"],
                       "long":x["one_common_valve_distinct_boundary_long_candidates"],"negative_short":x["negative_size_short_exit_controls"]} for x in reports]))
