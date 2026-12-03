"""Independently reconstruct the unconditional endpoint ceiling on archived dates."""
from datetime import date
from decimal import Decimal as D
from hashlib import sha256
from math import isclose
from pathlib import Path
import gzip
import json

ROOT = Path(__file__).resolve().parent


def main():
    report = json.loads((ROOT / "residual_ceiling_results.json").read_bytes())
    cap = ROOT / "residual_newdays_capture.json.gz"
    assert sha256(cap.read_bytes()).hexdigest() == report["public_input_hashes"][cap.name]
    raw = json.loads(gzip.decompress(cap.read_bytes()))["march"]
    keys = ("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
    markets = {s:{r["time"]:D(str(r["open"])) for r in raw["MARK:" + s]} for s in keys}
    quantities = dict(zip(keys, map(D, ("0.003","0.03","3","3"))))
    earliest = date(1970, 1, 1)
    for date_iso, block in report["by_day"].items():
        date_start = (date.fromisoformat(date_iso) - earliest).days * 86400
        cnt = block["counts"]
        costs = ceiling = D(0)
        profitable = stress = 0
        for hour in range(24):
            for minute in (5,20,35):
                t = date_start + hour * 3600 + minute * 60
                gross = paid = D(0)
                for s in keys:
                    unit = quantities[s]
                    a, b = markets[s][t], markets[s][t + 600]
                    gross += unit * abs(a - b)
                    paid += unit * (a + b) * D(".00089")
                costs += paid
                ceiling += gross - paid
                profitable += gross > paid
                stress += gross > paid * D("1.5")
        assert cnt["clocks"] == 72 and profitable == cnt["all_oracle_positive"]
        assert stress == cnt["all_positive_stressed_oracle"]
        assert isclose(float(ceiling), block["sum_mark_net_usd"]["all_oracle"], abs_tol=1e-8)
        assert isclose(float(-costs), block["sum_mark_net_usd"]["all_uniform_mean"], abs_tol=1e-8)
        assert cnt.get("feasible_pattern_offers", 0) == 16 * cnt.get("feasible_sample", 0)
    counts = report["offers"]["counts"]
    assert counts["clocks"] == sum(counts.get("plan_" + k, 0) for k in ("any_feasible", "all_patterns_vetoed",
                                                                      "inactive_latest_trade", "missing_trade_history"))
    for subset in ("all", "feasible"):
        assert counts[subset + "_oracle_on_signals_positive"] >= counts[subset + "_candidate_on_signals_positive"]
    print("Verified closed-form ceilings and costs on", counts["clocks"], "clocks in",len(report["by_day"]), "days")


if __name__ == "__main__":
    main()
