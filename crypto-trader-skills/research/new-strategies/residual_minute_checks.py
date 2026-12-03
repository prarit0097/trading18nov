"""Reconcile public one-minute inputs and the four registered attempts."""
from decimal import Decimal as D
from hashlib import sha256
import json
from math import isclose
from residual_minute import ROOT, SOURCE, TAPE, SYMBOLS, FEE, DRAG, PRODUCTS, score


def verify():
    report = json.loads((ROOT/"residual_minute_results.json").read_bytes())
    assert report == score() and report["input_sha256"] == sha256(TAPE.read_bytes()).hexdigest()
    five = json.loads(SOURCE.read_bytes())["blocks"]["march"]
    reference = {r["entry"] for r in five["baskets"] + five["unresolved"]}
    assert len(reference) == len(report["attempts"]) == 4
    assert {r["clock"] for r in report["attempts"]} == reference
    raw = json.loads(TAPE.read_bytes())
    products = json.loads(PRODUCTS.read_bytes())["products"]
    sign = {r["t"]:r["sides"] for r in five["observations"]}
    for attempt in report["attempts"]:
        t = attempt["clock"]
        for variant in ("trade_trigger","mark_trigger_next_open"):
            model = attempt[variant]
            values = []
            for s in SYMBOLS:
                leg = model["legs"][s]
                if leg["status"] != "modeled":
                    continue
                q = 3 * D(products[s]["contract_value"])
                px, end = D(str(leg["entry"])), D(str(leg["exit"]))
                assert any(r["time"] == t and r["volume"] > 0 and D(str(r["open"])) == px
                           for r in raw[str(t)][s])
                assert t < leg["exit_evidence_clock"] <= t+600
                net = q * (sign[t][s]*(end-px) - (end+px)*(FEE+DRAG))
                assert isclose(float(net), leg["net"], abs_tol=1e-10)
                values.append(net)
            if len(values) == 4:
                assert isclose(model["net"],float(sum(values)),abs_tol=1e-10)
            else:
                assert model["net"] is None
    first, second, unknown_entry, unknown_exit = report["attempts"]
    assert first["trade_trigger"]["net"] < 0 and first["mark_trigger_next_open"]["net"] < 0
    xrp = first["trade_trigger"]["legs"]["XRPUSD"]
    assert xrp["exit"] == .0001 and any(r["open"] == xrp["exit"] and r["volume"] > 0
        for r in raw[str(first["clock"])]["XRPUSD"] if first["clock"] <= r["time"] < xrp["exit_evidence_clock"])
    assert second["trade_trigger"]["legs"]["SOLUSD"]["status"] == "missing_active_entry_minute"
    assert unknown_entry["trade_trigger"]["legs"]["XRPUSD"]["status"] == "missing_active_entry_minute"
    assert unknown_exit["trade_trigger"]["legs"]["XRPUSD"]["status"] == "missing_active_deadline"
    print("Four March attempts, exact clock coverage, observed XRP gap and all priced costs reconciled")


if __name__ == "__main__":
    verify()
