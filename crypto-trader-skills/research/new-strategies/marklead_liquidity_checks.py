"""Cross-check each one-minute result using the independent residual minute price engine."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from math import isclose
from pathlib import Path
from unittest.mock import patch
import gzip
import json

import residual_minute
from round2 import UNITS

ROOT=Path(__file__).resolve().parent


def round2_bracket(price, tick, side):
    return price*(1-side*D(".01")),price*(1+side*D(".02"))


def main():
    packed=(ROOT/"marklead_liquidity_inputs.json.gz").read_bytes()
    evidence=json.loads(gzip.decompress(packed))
    result=json.loads((ROOT/"marklead_liquidity_results.json").read_bytes())
    assert sha256(packed).hexdigest()==result["candle_sha256"]
    baseline=(ROOT/"round2.json").read_bytes()
    assert sha256(baseline).hexdigest()==result["round2_sha256"]
    original=json.loads(baseline)["blocks"]
    records=result["signals"]
    assert len({(r["symbol"],r["t"]) for r in records})==len(records)
    for name,block in original.items():
        rows=[r for r in records if r["block"]==name]
        expected=block["rules"]["mark_lead"]
        assert len(rows)==expected["counters"]["signals"]
        before={(r["symbol"],r["entry"]):r for r in expected["fills"]}
        for r in rows:
            ref=before.get((r["symbol"],r["t"]))
            if ref is None:
                assert r["baseline_net"] is None
            else:
                assert ref["side"]==r["side"]
                assert isclose(ref["gross"]-ref["fee"]-ref["drag"],r["baseline_net"],abs_tol=1e-12)
    labels={"missing_active_entry_minute":"missing_active_entry","missing_trigger_minute":"missing_trigger_minute",
            "missing_next_active_minute":"missing_active_exit","missing_active_deadline":"missing_active_exit"}
    counts=Counter()
    with patch.object(residual_minute,"levels",round2_bracket):
        for r in records:
            t,s=r["t"],r["symbol"]
            tr={q["time"]:q for q in evidence[f"{s}/{t}/1m"]}
            mk={q["time"]:q for q in evidence[f"MARK:{s}/{t}/1m"]}
            assert r["book_archives_at_clock"]==0
            for strategy,side in (("candidate",r["side"]),("mirror",-r["side"]),("long",1)):
                for mode in ("trade_trigger","mark_trigger"):
                    ref=residual_minute.leg(t,tr,mk,side,dict(tick_size="0.01",contract_value=str(D(str(UNITS[s]))/3)),
                                            mode=="mark_trigger")
                    actual=r[strategy][mode]
                    assert actual["status"]==labels.get(ref["status"],ref["status"])
                    counts[actual["status"]]+=1
                    if actual["status"]!="modeled":
                        continue
                    for key in ("entry","exit","gross","fee","drag","net"):
                        assert isclose(actual[key],ref[key],rel_tol=1e-12,abs_tol=1e-12),(r["t"],strategy,mode,key)
                    assert actual["reason"].removeprefix("gap_")==ref["reason"]
                    shift=60 if mode=="trade_trigger" and ref["reason"]!="deadline" else 0
                    assert actual["exit_minute"]==ref["exit_evidence_clock"]-shift
                    for minute,price,qty,classification in (
                            (t,actual["entry"],actual["entry_volume"],actual["entry_volume_status"]),
                            (actual["exit_minute"],actual["exit"],actual["exit_volume"],actual["exit_volume_status"])):
                        q=tr[minute]
                        assert qty==q["volume"]>0
                        if qty<3: expected="less_than_three_total"
                        elif not q["low"]<=price<=q["high"]: expected="price_outside_traded_range"
                        elif q["high"]==q["low"]: expected="three_at_one_reported_price"
                        else: expected="quantity_at_price_unknown"
                        assert classification==expected
    print(len(records),"original trigger clocks,",sum(counts.values()),"candidate and control evaluations,",
          counts["modeled"],"priced outcomes independently reconciled")


if __name__=="__main__":
    main()
