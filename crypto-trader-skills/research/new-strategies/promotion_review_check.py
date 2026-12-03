"""Recompute the price-veto comparison and audit its account and cohort boundaries."""
from collections import Counter
from datetime import datetime, timezone
import json
from math import isclose
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def source(name):
    return json.loads((ROOT / (name + ".json")).read_text(encoding="utf-8"))


def main():
    transfer = source("repricing_transfer_results")
    events = transfer["events"]
    assert len({e["t"] for e in events}) == len(events) == 140
    groups = Counter(e["group"] for e in events)
    assert groups == {"entry_unavailable": 94, "retained": 24, "rejected": 22}
    expected = {
        ("first", "retained"): (3, 4, 6.306605823),
        ("second", "retained"): (1, 1, 4.025952075),
        ("first", "rejected"): (0, 5, -29.595782412),
        ("second", "rejected"): (0, 3, -16.638156879),
    }
    dates = {"retained": set(), "rejected": set()}
    for (partition, group), (wins, count, net) in expected.items():
        priced = []
        for event in events:
            if (event["partition"], event["group"]) != (partition, group):
                continue
            outcome = event["models"]["candidate"]
            if outcome["net"] is None:
                continue
            legs = [leg["net"] for leg in outcome["legs"].values()]
            assert len(legs) == 4 and isclose(sum(legs), outcome["net"], abs_tol=1e-8)
            priced.append(outcome["net"])
            dates[group].add(datetime.fromtimestamp(event["t"], timezone.utc).date())
        assert (sum(p > 0 for p in priced), len(priced)) == (wins, count)
        assert isclose(sum(priced), net, abs_tol=1e-8)
    assert len(dates["retained"] & dates["rejected"]) == 2
    for group, bounds in (("retained", (16.7, 95.8)), ("rejected", (0, 63.6))):
        n = groups[group]
        winners = sum(w for (_, g), (w, _, _) in expected.items() if g == group)
        priced = sum(p for (_, g), (_, p, _) in expected.items() if g == group)
        assert (round(100*winners/n, 1), round(100*(winners+n-priced)/n, 1)) == bounds
    paired = transfer["all"]["retained"]["paired_admitted"]["long"]
    assert paired["n"] == 1 and paired["candidate"] < paired["control"]
    assert round(paired["candidate"], 2) == 4.03 and round(paired["control"], 2) == 4.30
    assert transfer["accounts"]["baseline"] == transfer["accounts"]["transfer"]
    assert transfer["accounts"]["baseline"]["counts"]["unresolved_exit"] == 1
    assert transfer["accounts"]["baseline"]["known"]["net"] is None

    window = source("admission_window3_checkpoint")
    assert window["registered_slots"] == window["receipts"] == 18
    assert all(r == {"no_signal": 18} for r in window["counts"].values())
    assert window["settled_or_filled_baskets"] == 0
    r6 = source("positioning_minute_results")
    matched = r6["matched"]["large_trader_divergence"]
    assert matched["baskets"] == 8 and max(matched[k] for k in ("trade", "original", "mark")) < 0
    blocks = source("account_edge_history")["blocks"].values()
    assert [(b["standalone"]["priced"]["wins"], b["standalone"]["priced"]["priced"]) for b in blocks] == [(5, 14), (4, 13)]
    pairs = [b["standalone"]["paired"] for b in source("basket_lock_results")["blocks"].values()]
    assert [sum(b[k] for b in pairs) for k in ("n", "baseline_wins", "adjusted_wins")] == [20, 4, 4]
    assert [round(sum(b[k] for b in pairs), 2) for k in ("baseline_net", "adjusted_net")] == [-34.71, -37.10]
    funding = source("funding_release_results")["blocks"].values()
    marks = [s["marks"]["candidate"] for b in funding for s in b["signals"]]
    assert (sum(x > 0 for x in marks), len(marks), sum(b["closed"] for b in funding)) == (1, 22, 0)
    analogue = source("day_analogue_results")["blocks"].values()
    assert [sum(b["marks"][k]["wins"] for b in analogue) for k in ("all_candidates", "all_long")] == [164, 217]
    assert sum(b["marks"]["all_candidates"]["n"] for b in analogue) == 1712
    print("Verified four transfer partitions, missing outcomes, date overlap, account counterfactuals, original cohort and matched family comparisons.")


if __name__ == "__main__":
    main()
