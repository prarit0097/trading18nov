"""Check whether ETH futures observations permit the original KuMEX cycle from flat."""
import argparse
from bisect import bisect_right
from datetime import UTC, datetime
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import inf, nextafter
from pathlib import Path
import sys

def detail(module, obs):
    return {key:str(obs[key]) for key in ("raw_price","price","low","high","width")} | {
        "observation_utc":module.utc(obs["receipt"]),"bar_open_utc":module.utc(obs["boundary"])
    }

def inspect_day(module, code, root, receipt):
    date=receipt["date_utc"]
    module.START=int(datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp())*module.SECOND
    module.END=module.START+86400*module.SECOND
    path=root/receipt["file"]
    assert path.stat().st_size==receipt["bytes"] and module.digest(path)==receipt["sha256"]
    rows,extrema,stats=module.trade_census(path)
    assert stats["event_after_receipt"]==0
    for row in rows:
        low,high=map(float,(row["low"],row["high"]))
        row["width"]=(high-low)/(high+low)
    upper=[i for i,row in enumerate(rows) if row["price"]>row["high"]]
    lower=[i for i,row in enumerate(rows) if row["price"]<row["low"]]
    limit=inf
    first_long=[]
    earlier_floor=None
    blocked=[]
    pairs=[]
    short_witnesses=0
    prior=None
    for index,row in enumerate(rows):
        if row["price"]>row["high"]:
            if earlier_floor is not None and row["width"] >= limit:
                assert earlier_floor["boundary"] < row["boundary"]
                valve=nextafter(row["width"],inf)
                sell=module.exact_source(code,earlier_floor,extrema,0,valve)
                buy=module.exact_source(code,row,extrema,0,valve)
                signed_close=module.exact_source(code,row,extrema,-1,valve)
                assert sell==[(module.MARKET,"sell",3,1,earlier_floor["price"])]
                assert buy==[(module.MARKET,"buy",3,1,row["price"])]
                assert signed_close==[(module.MARKET,"buy",3,-1,row["price"]),
                                      (module.MARKET,"buy",3,1,row["price"])]
                blocked.append({"candidate":detail(module,row),"earlier_flat_sell":detail(module,earlier_floor),
                                "tested_first_float_above_candidate_width":repr(valve),
                                "admit_candidate_valve_must_exceed":repr(row["width"]),
                                "block_earlier_sell_valve_at_most":repr(limit),
                                "exact_earlier_flat_calls":sell,"exact_candidate_flat_calls":buy,
                                "exact_candidate_held_short_calls":signed_close})
            if prior is not None and prior<row["boundary"]:
                short_witnesses+=1
                calls=module.exact_source(code,row,extrema,-1,row["width"])
                assert len(calls)==1 and calls[0][1:]==("buy",3,-1,row["price"])
            if row["width"]<limit:
                first_long.append(index)
                j=bisect_right(lower,index)
                if j<len(lower):
                    exit_=rows[lower[j]]
                    ceiling=min(exit_["width"],limit)
                    if exit_["boundary"]>row["boundary"] and row["width"]<ceiling:
                        admitted=nextafter(row["width"],inf)
                        assert admitted<=ceiling
                        calls_in=module.exact_source(code,row,extrema,0,admitted)
                        calls_out=module.exact_source(code,exit_,extrema,1,admitted)
                        assert len(calls_in)==len(calls_out)==1
                        assert calls_in[0][1:]==("buy",3,1,row["price"])
                        assert calls_out[0][1:]==("sell",3,1,exit_["price"])
                        pairs.append({"entry":detail(module,row),"first_later_lower":detail(module,exit_),
                                      "valve_interval":{"strictly_above":str(row["width"]),"at_most":str(ceiling)},
                                      "exact_calls":[calls_in,calls_out]})
        if row["price"]<row["high"] and prior is None:
            prior=row["boundary"]
        if row["price"]!=row["high"] and row["width"]<limit:
            earlier_floor=row
            limit=row["width"]
    chronological=sum(1 for i in upper for j in lower if rows[j]["boundary"]>rows[i]["boundary"])
    return {"date_utc":date,"input":receipt,"archive_validation":stats,
            "first_second_observations":len(rows),"above_upper_observations":len(upper),
            "below_lower_observations":len(lower),"chronological_long_candidates_ignoring_earlier_orders":chronological,
            "can_be_the_first_long_count":len(first_long),"valid_flat_start_long_signal_paths":pairs,
            "longs_blocked_by_earlier_flat_sell":blocked,
            "potential_negative_size_short_exits_after_short_candidate":short_witnesses,
            "first_upper":detail(module,rows[upper[0]]) if upper else None,
            "first_lower":detail(module,rows[lower[0]]) if lower else None}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("scratch","prior","source"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    s=spec_from_file_location("exact_kucoin_history",a.prior)
    m=module_from_spec(s)
    s.loader.exec_module(m)
    assert m.digest(a.source)==m.SOURCE_DOC
    fence=chr(96)*3
    source=a.source.read_text(encoding="utf-8").split(f"{fence} python\n",1)[1].split(f"\n{fence}",1)[0]+"\n"
    assert sha256(source.encode()).hexdigest()==m.SOURCE_CODE
    code=compile(source,"pinned-fmz-207155","exec")
    m.MARKET="ETHUSDTM"
    staged=json.loads((a.scratch/"archive-receipts.json").read_bytes())
    assert m.digest(a.scratch/"protocol.md")==staged["protocol_sha256"]
    assert [r["date_utc"] for r in staged["tapes"]]==[f"2024-{month:02d}-01" for month in range(7,13)]
    reports=[inspect_day(m,code,a.scratch,r) for r in staged["tapes"]]
    assert reports[1]["date_utc"]=="2024-08-01"
    assert sum(r["first_second_observations"] for r in reports)==5623
    assert [len(r["longs_blocked_by_earlier_flat_sell"]) for r in reports]==[0,10,0,0,0,0]
    assert not any(r["valid_flat_start_long_signal_paths"] for r in reports)
    output={"id":5661,"source_document_sha256":m.SOURCE_DOC,"source_python_sha256":m.SOURCE_CODE,
            "protocol_sha256":staged["protocol_sha256"],"market":"ETHUSDTM","sessions":reports,"results":[],
            "coverage":[[5661,"Pending · earlier short gate blocks August ETH longs",
                          "Six fixed July–December 2024 ETHUSDTM sessions contributed 5,623 first-second observations. In August all ten upper observations came before later lower observations, but every valve permitting those longs also admits an earlier exact-source sell from flat. Held-short exits send quantity -1. The original settings, poll times and actual fills remain unavailable."]],
            "references":["https://www.fmz.com/strategy/207155","https://docs.tardis.dev/historical-data-details/kucoin-futures"],
            "scope":"Same-day symbolic signal chronology for the exact pinned strategy and a flat start. This archive stage neither assumes an order fill nor patches the original negative short exit."}
    path=a.scratch/"eth5661-late-signal-paths.json"
    path.write_text(json.dumps(output,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps([{k:v for k,v in item.items() if k in {"date_utc","first_second_observations","above_upper_observations",
                      "below_lower_observations","chronological_long_candidates_ignoring_earlier_orders",
                      "can_be_the_first_long_count","potential_negative_size_short_exits_after_short_candidate","valid_flat_start_long_signal_paths"}} for item in reports]))
