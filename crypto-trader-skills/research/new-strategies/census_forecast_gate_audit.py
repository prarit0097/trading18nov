"""Independent accounting and consensus checks on the frozen source-forecast files."""
from collections import Counter, defaultdict
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
from statistics import mean, median
import gzip
import json

ROOT = Path(__file__).resolve().parent
COST = Q(".001335")


def read(name):
    return json.loads(gzip.decompress((ROOT / name).read_bytes()), parse_float=Q)


def consensus(row):
    btc, eth = row["by"]["BTCUSD"], row["by"]["ETHUSD"]
    assert {side for book in (btc, eth) for side in book.values()} <= {-1, 1}
    members = len(btc.keys() | eth.keys())
    assert members == row["members"]
    a, b = sum(btc.values()), sum(eth.values())
    if members < 2 or row.get("missing") or a * b <= 0:
        return 0
    return 1 if a > 0 else -1


def verify():
    fit_name = "census_forecast_fit.json.gz"
    fit, holdout = read(fit_name), read("census_forecast_holdout.json.gz")
    reg = (ROOT / "census_forecast_protocol.md").read_bytes().replace(b"\r\n", b"\n")
    assert sha256(reg).hexdigest() == fit["protocol"] == holdout["protocol"]
    assert sha256((ROOT / fit_name).read_bytes()).hexdigest() == holdout["window"]["fit_sha256"]
    stored = fit["weights"]
    daily = defaultdict(lambda: defaultdict(list))
    for row in fit["observations"]:
        day, sign = row["t"] // 86400, row["sign"]
        btc, eth = row["by"]["BTCUSD"], row["by"]["ETHUSD"]
        assert consensus(dict(row, members=len(btc.keys() | eth.keys()))) == sign != 0
        assert row["prices"].keys() == stored.keys()
        for name, (entry, exit_) in row["prices"].items():
            daily[str(day)][name].append(sign * (exit_ / entry - 1))
    assert len(daily) == len(fit["days"]) == 11
    assert len(fit["observations"]) == fit["usable"] == 30
    computed = {day: {s: mean(rows) for s, rows in d.items()} for day, d in daily.items()}
    for day, d in computed.items():
        for sym, value in d.items():
            assert abs(value - fit["days"][day][sym]) < Q("1e-14")
    cap = {}
    for sym, value in stored.items():
        assert abs(median(d[sym] for d in computed.values()) - value) < Q("1e-14")
        # The short side pays the smallest turnover for the same absolute move.
        cap[sym] = abs(value) - COST * (2 - abs(value))
        assert cap[sym] < 0

    products = read("openlot_802_market.json.gz")["products"]["production"]
    clocks = holdout["window"]["clocks"]
    first = clocks[0]["t"] // 86400 * 86400
    assert [r["t"] for r in clocks] == [
        first + 3600 * hour + minute * 60 for hour in range(18) for minute in (5, 20, 35)
    ]
    counts = Counter()
    for row in clocks:
        sign = consensus(row)
        assert sign == row["sign"] and not row["missing"]
        gate = "no_consensus"
        if sign:
            gate = "forecast_cost_veto"
            projected = {}
            for sym, c in stored.items():
                turnover = (2 + sign * c) * row["reference_closes"][sym]
                amount = abs(c) * row["reference_closes"][sym]
                units = 3 * Q(products[sym]["contract_value"])
                projected[sym] = (amount - COST * turnover) * units
                assert abs(projected[sym] - row["scores"][sym]) < Q("1e-12")
            four = sorted(projected, key=lambda sym: (-projected[sym], sym))[:4]
            assert row["sides"] == {s: 1 if sign * stored[s] > 0 else -1 for s in four}
            assert abs(sum(projected[s] for s in four) - row["room"]) < Q("1e-12")
        assert gate == row["status"]
        counts[gate] += 1
    assert dict(counts) == holdout["counts"]
    assert holdout["account_orders"] == 0 and holdout["actual_account_pnl"] is None
    print(dict(counts), "best feasible surplus by market in bp:",
          {sym: round(float(val * 10000), 5) for sym, val in cap.items()})


if __name__ == "__main__":
    verify()
