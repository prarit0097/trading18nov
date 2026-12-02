from argparse import ArgumentParser
from bisect import bisect_right
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
import csv
import gzip
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import inf, nextafter
from pathlib import Path
import sys

MARKET = "XBTUSDM"
DATES = [f"2024-{m:02d}-01" for m in range(2, 8)]


def load_candidates(module, path):
    buckets = defaultdict(list)
    stats = {"trade_rows": 0, "events_outside_utc": 0, "event_after_receipt": 0}
    last = module.START
    with gzip.open(path,"rt",encoding="ascii",newline="") as stream:
        for raw in csv.DictReader(stream):
            assert (raw["exchange"], raw["symbol"]) == ("kucoin-futures", MARKET)
            event, receipt = int(raw["timestamp"]), int(raw["local_timestamp"])
            assert last <= receipt < module.END
            assert raw["side"] in ("buy", "sell")
            last = receipt
            price = Decimal(raw["price"])
            assert price > 0 and int(raw["amount"]) > 0
            stats["trade_rows"] += 1
            stats["event_after_receipt"] += event > receipt
            stats["events_outside_utc"] += not module.START <= event < module.END
            if module.START <= event < module.END:
                buckets[event - event % module.WIDTH].append((event, receipt, price))
    assert stats["event_after_receipt"] == 0
    extrema = {t: (max(x[2] for x in b), min(x[2] for x in b), max(b)[2], max(x[1] for x in b))
               for t, b in buckets.items()}
    missing = sorted(set(range(module.START, module.END, module.WIDTH)) - set(buckets))
    cases = []
    for period in sorted(buckets):
        history_floor = max(module.START, period - 35 * module.WIDTH)
        history = [t for t in range(history_floor, period, module.WIDTH) if t in extrema]
        if len(history) < 30:
            continue
        window = history[-30:]
        high = max(extrema[t][0] for t in window)
        low = min(extrema[t][1] for t in window)
        lo, hi = float(low), float(high)
        good_through = max(extrema[t][3] for t in history)
        for event, receipt, price in buckets[period]:
            if good_through <= receipt < period + module.SECOND:
                cases.append({"boundary":period,"event":event,"receipt":receipt,
                              "raw_price":price,"price":int(price),"low":low,"high":high,
                              "history":history,"width":(hi-lo)/(hi+lo),
                              "contiguous":window[0] == period - 30 * module.WIDTH})
    assert all(a["receipt"] <= b["receipt"] for a,b in zip(cases,cases[1:]))
    return cases, extrema, stats, missing


def detail(module,r):
    return {"utc":module.utc(r["receipt"]),"bar_utc":module.utc(r["boundary"]),
            **{k:str(r[k]) for k in ("high","low","raw_price","price","width")}}


def screen(module, code, candidates, extrema):
    uppers = [r for r in candidates if r["price"] > r["high"]]
    lowers = [r for r in candidates if r["price"] < r["low"]]
    later_lowers = [r["boundary"] for r in lowers]
    prior_entry = inf
    earliest_longs = 0
    opposite_calls = 0
    paths = []
    extra_sell_blocks = []
    for r in candidates:
        if r["price"] > r["high"]:
            signed_call = module.exact_source(code,r,extrema,-1,r["width"])
            assert signed_call == [(MARKET,"buy",3,-1,r["price"])]
            opposite_calls += 1
            if r["width"] < prior_entry:
                earliest_longs += 1
                later = bisect_right(later_lowers,r["boundary"])
                if later < len(lowers):
                    close = lowers[later]
                    ceiling = min(prior_entry,close["width"])
                    if r["width"] < ceiling:
                        valve = nextafter(r["width"],inf)
                        assert valve <= ceiling
                        entry_call = module.exact_source(code,r,extrema,0,valve)
                        exit_call = module.exact_source(code,close,extrema,1,valve)
                        assert entry_call == [(MARKET,"buy",3,1,r["price"])]
                        assert exit_call == [(MARKET,"sell",3,1,close["price"])]
                        paths.append({"entry":detail(module,r),"exit":detail(module,close),
                                      "valve_strictly_above":repr(r["width"]),"valve_at_most":repr(ceiling),
                                      "exact_calls":[entry_call,exit_call]})
                    else:
                        extra_sell_blocks.append({"first_long":detail(module,r),"first_later_lower":detail(module,close),
                                                  "no_overlap":[repr(r["width"]),repr(ceiling)]})
        if r["price"] != r["high"]:
            prior_entry = min(prior_entry,r["width"])
    return {"prefixes":len(candidates),"above_upper":len(uppers),"below_lower":len(lowers),
            "ordered_upper_lower_pairs":sum(1 for a in uppers for b in lowers if a["boundary"]<b["boundary"]),
            "possible_first_long":earliest_longs,"original_held_short_negative_calls":opposite_calls,
            "valid_observed_signal_pairs":paths,"exit_reopening_threshold_conflicts":extra_sell_blocks}


def main():
    p=ArgumentParser()
    for name in ("root","prior","source"):
        p.add_argument(name,type=Path)
    a=p.parse_args()
    sys.dont_write_bytecode=True
    spec=spec_from_file_location("round106",a.prior)
    m=module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.digest(a.source)==m.SOURCE_DOC
    fence=chr(96)*3
    source=a.source.read_text(encoding="utf-8").split(f"{fence} python\n",1)[1].split(f"\n{fence}",1)[0]+"\n"
    assert sha256(source.encode()).hexdigest()==m.SOURCE_CODE
    code=compile(source,"pinned FMZ 207155","exec")
    staged=json.loads((a.root/"archive-receipts.json").read_bytes())
    assert m.digest(a.root/"protocol.md")==staged["protocol_sha256"]
    assert [r["date_utc"] for r in staged["tapes"]] == DATES
    m.MARKET=MARKET
    sessions=[]
    for receipt in staged["tapes"]:
        day=receipt["date_utc"]
        m.START=int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp())*m.SECOND
        m.END=m.START+86400*m.SECOND
        path=a.root/receipt["file"]
        assert path.stat().st_size==receipt["bytes"] and m.digest(path)==receipt["sha256"]
        candidates,extrema,stats,missing=load_candidates(m,path)
        sessions.append({"date_utc":day,"input":receipt,"trade_validation":stats,
                         "buckets_with_prints":288-len(missing),"buckets_without_prints":len(missing),
                         "empty_bucket_utc":[m.utc(t) for t in missing],
                         "contiguous_history":screen(m,code,[r for r in candidates if r["contiguous"]],extrema),
                         "sparse_history_if_no_trade_bars_omitted":screen(m,code,candidates,extrema)})
    output=a.root/"inverse5661-signal-paths.json"
    result={"id":5661,"market":MARKET,"protocol_sha256":staged["protocol_sha256"],
            "source_document_sha256":m.SOURCE_DOC,"source_python_sha256":m.SOURCE_CODE,
            "scope":"Published current futures candles omit intervals without ticks. It does not establish legacy Kitchen behavior. Contiguous screens use 30 adjacent observed bars; sparse screens use up to 35 calendar bars containing at least 30 nonempty bars. Gaps may affect whole-day flat state under either screen. No actual fills.",
            "issuer_kline_receipts":json.loads((a.root/"kucoin-kline-receipts.json").read_bytes()),
                        "coverage":[[5661,"Pending · no inverse BTC long and exit pair in fixed cohort",
                         "Six February–July 2024 XBTUSDM month starts provide 38 contiguous-history and 64 sparse-history opening-second observations. Seven May observations reach the signed negative short-close call, and no qualifying lower breach appears. All six public issuer candle queries return empty data."]],
            "sessions":sessions,"results":[],
            "references":{"original_inverse_launch":"https://www.kucoin.com/announcement/en-kumex-launches-the-contract-desk",
                          "issuer_candle_rules":"https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-klines",
                          "publisher":"https://www.fmz.com/strategy/207155"}}
    output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(output.name, m.digest(output))
    for r in sessions:
        print(r["date_utc"],r["buckets_with_prints"], r["contiguous_history"],r["sparse_history_if_no_trade_bars_omitted"])


if __name__=="__main__":
    main()

