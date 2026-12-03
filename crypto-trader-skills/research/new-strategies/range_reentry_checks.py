"""Verify the screens with rational arithmetic and measure separate fixed endpoints."""
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
import sys

from grid_release import load, public_minutes, seal
from holdout_calendar import COINS, utc_date
from range_reentry import OUT, ROOT, PROTOCOL, PIN

MODES = ("candidate","reversed","all_long")
ENDPOINTS = ROOT / "range_reentry_endpoints.json.gz"
HURDLE = Q(1335,1_000_000)
BASE = Q(89,100_000)


def independent_state(trade, mark, t):
    source = []
    for pool, need_volume in ((trade,True),(mark,False)):
        original = tuple(pool.get(t - m*60) for m in range(26,6,-1))
        return_ = tuple(pool.get(t - m*60) for m in range(6,1,-1))
        all_rows = original + return_
        if any(x is None or need_volume and x["volume"] < 3 for x in all_rows):
            return None
        bottom = min(Q(str(x["low"])) for x in original)
        top = max(Q(str(x["high"])) for x in original)
        midpoint = (top+bottom)/2
        close = Q(str(return_[-1]["close"]))
        upside = any(Q(str(x["high"])) > top for x in return_)
        downside = any(Q(str(x["low"])) < bottom for x in return_)
        vote = 0
        if not downside and upside and midpoint < close < top:
            vote = -1
        if not upside and downside and bottom < close < midpoint:
            vote = 1
        source.append((midpoint,close,vote))
    return source


def net_endpoint(entry, end, units, side):
    gross = sum(side*units[s]*(end[s]-entry[s]) for s in COINS)
    expense = sum(units[s]*(entry[s]+end[s])*BASE for s in COINS)
    return gross,expense,gross-expense,gross-expense*Q(3,2)


def summarize(matrix):
    out = {}
    for m, rows in matrix.items():
        out[m] = dict(priced=len(rows), wins=sum(row[2]>0 for row in rows),
                      stress_wins=sum(row[3]>0 for row in rows),
                      **{key:float(sum(row[i] for row in rows)) if rows else None
                         for i, key in enumerate(("gross","modeled_cost","net","stress"))})
    return out


def audit():
    record = load(OUT)
    meta_path = ROOT/"openlot_802_market.json.gz"
    products = load(meta_path)["products"]["production"]
    units = {s:3*Q(products[s]["contract_value"]) for s in COINS}
    assert record["terms"] == sha256(meta_path.read_bytes()).hexdigest()
    assert record["protocol"] == PIN == sha256(PROTOCOL.read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    receipts, examined, summary = {}, 0, {}
    for date, block in record["blocks"].items():
        start = utc_date(date)
        days = range(start,start+15*86400,86400)
        tape = {}
        for s in COINS:
            for kind in ("mark","trade"):
                tape[s,kind] = {}
                for day in days:
                    tape[s,kind].update(public_minutes(day,kind,s,"production",receipts))
                    assert not public_minutes(day,kind,s,"demo",receipts)
        counts, observed = Counter(), {}
        for day in days:
            for hour in range(24):
                for minute in (5,20,35):
                    t = day+3600*hour+60*minute
                    examined += 1
                    states = {s:independent_state(tape[s,"trade"],tape[s,"mark"],t) for s in COINS}
                    if any(row is None for row in states.values()):
                        counts["incomplete_feature_window"] += 1
                        continue
                    v = [x[2] for s in ("BTCUSD","ETHUSD") for x in states[s]]
                    d = v[0]
                    if d == 0 or len(set(v)) > 1:
                        counts["no_joint_failed_break"] += 1
                        continue
                    offers = {s:sorted(x[0] for x in states[s])[int(d<0)] for s in COINS}
                    entry = {s:states[s][0][1] for s in COINS}
                    margin_floor = sum(units[s]*entry[s] for s in COINS)/5
                    estimate = sum(units[s]*(d*(offers[s]-entry[s])-HURDLE*(entry[s]+offers[s]))
                                   for s in COINS)
                    status = "eligible" if estimate>0 and all(d*(offers[s]-entry[s])>0 for s in COINS) else "midpoint_room_veto"
                    counts[status] += 1
                    observed[t] = (d,status,estimate,margin_floor)
        assert dict(counts) == block["counts"]
        assert set(observed) == {x["t"] for x in block["calls"]}
        for row in block["calls"]:
            direction,status,estimate,_ = observed[row["t"]]
            assert set(row["sides"].values()) == {direction} and row["status"] == status
            assert abs(Q(row["stress_net"])-estimate) < Q(1,10**20)
        for scope, calls in (("gated",{t:v for t,v in observed.items() if v[1]=="eligible"}),
                             ("room_unchecked",observed)):
            assert all(margin > Q("109.44") for _,_,_,margin in calls.values())
            for mode in MODES:
                assert block["models"][scope]["production"]["standalone"][mode]["statuses"] == {"planning_veto":len(calls)}
                assert block["models"][scope]["demo"]["standalone"][mode]["statuses"] == {"inactive_planning_minute":len(calls)}
            endpoint_results = {m:[] for m in MODES}
            for t,(direction,_,_,_) in calls.items():
                bar_pairs = {s:[tape[s,"trade"].get(k) for k in (t,t+600)] for s in COINS}
                if any(r is None or r["volume"]<3 for pair in bar_pairs.values() for r in pair):
                    continue
                e = {s:Q(str(pair[0]["open"])) for s,pair in bar_pairs.items()}
                x = {s:Q(str(pair[1]["open"])) for s,pair in bar_pairs.items()}
                for mode,sgn in zip(MODES,(direction,-direction,1)):
                    endpoint_results[mode].append(net_endpoint(e,x,units,sgn))
            summary.setdefault(date,{})[scope] = dict(offers=len(calls),
                margin_floor_min=float(min(v[3] for v in calls.values())),
                margin_floor_max=float(max(v[3] for v in calls.values())),
                endpoint_only=summarize(endpoint_results))
    assert receipts == record["original_responses"] and examined == 2160
    return dict(clock_checks=examined, original_pages=len(receipts), blocks=summary,
                source_result_sha256=sha256(OUT.read_bytes()).hexdigest(), orders=0, actual_pnl=None)


if __name__ == "__main__":
    result = audit()
    if "--write" in sys.argv:
        seal(ENDPOINTS,result)
    assert load(ENDPOINTS) == result
    print(result)
