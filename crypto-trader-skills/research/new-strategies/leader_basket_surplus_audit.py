"""Recompute every frozen leader decision using rational arithmetic and original candle files."""
from collections import Counter, defaultdict
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
from statistics import mean
import gzip
import json


ROOT = Path(__file__).resolve().parent
COINS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
QTY = tuple(map(F, (".003", ".03", "3", "3")))
COST = F(267, 200000)


def load(path):
    return json.loads(gzip.decompress((ROOT/path).read_bytes()), parse_float=F)


def at(tapes, t):
    if any(tapes[s].get(t-600, {}).get("volume", 0) <= 0 for s in COINS):
        return "missing_feature", None, 0, None
    series = [tapes["MARK:"+s] for s in COINS]
    if any(not all(u in tape for u in (t-1200, t-900, t-600)) for tape in series):
        return "missing_feature", None, 0, None
    start, end = [[tape[u]["close"] for tape in series] for u in (t-1200,t-600)]
    absolute = [abs(y-x) * q for x,y,q in zip(start,end,QTY)]
    surplus = {s: gain-COST*(x+y)*q for s,gain,x,y,q in zip(COINS,absolute,start,end,QTY)}
    best = sorted(surplus, key=lambda s:(-surplus[s],s))[0]
    idx = COINS.index(best)
    d = 1 if end[idx] > start[idx] else -1 if end[idx] < start[idx] else 0
    breadth = sum((y-x)*d>0 for x,y in zip(start,end))
    if breadth < 3 or surplus[best] <= 0:
        return "leader_or_breadth_veto", best, d, end
    return "direction", best, d, end


def restamp(d):
    return {s: {r["time"]:r for r in rows} for s,rows in d.items()}


def verify():
    from datetime import datetime, timezone

    result = load("leader_basket_surplus_results.json.gz")
    p = ROOT/"leader_basket_surplus_protocol.md"
    assert sha256(p.read_bytes().replace(b"\r\n",b"\n")).hexdigest() == result["protocol"]["sha256"]
    for source, digest in result["protocol"]["files"].items():
        assert sha256((ROOT/source).read_bytes()).hexdigest() == digest
    bank = defaultdict(lambda: defaultdict(list))
    history = load("delta-round2.json.gz")
    for month, name in enumerate(("may","june","july"),5):
        tape = restamp(history[name])
        begin = int(datetime(2026,month,1,tzinfo=timezone.utc).timestamp())
        for t in range(begin,begin+15*86400,600):
            if t%3600 not in (600,1200,1800,2400):
                continue
            state, best, direction, _ = at(tape,t)
            if state != "direction":
                continue
            deadlines = [[tape["MARK:"+s].get(u) for s in COINS] for u in (t,t+600)]
            if all(all(x) for x in deadlines):
                a,b = deadlines
                bank[best][t//86400].append(tuple(direction*(y["open"]/x["open"]-1) for x,y in zip(a,b)))
    daily = {s:{day: tuple(map(mean,zip(*vals))) for day,vals in d.items()} for s,d in bank.items()}
    assert {s:len(vals) for s,vals in daily.items()} == {s:len(vals) for s,vals in result["daily"].items()}
    coefficients = {s:tuple(map(mean,zip(*ds.values()))) for s,ds in daily.items() if len(ds)>=5}
    for s, d in daily.items():
        assert set(map(str,d)) == set(result["daily"][s])
        for date, a in d.items():
            b = result["daily"][s][str(date)]
            assert all(abs(x-F(y))<F("1e-24") for x,y in zip(a,b))
    other = load("delta-basket-repeat.json.gz")
    for month, x in result["evaluation"].items():
        tape = restamp(other[month])
        counts = Counter()
        for r in x["records"]:
            state,leader,side,ending = at(tape,r["t"])
            if state == "direction":
                assert r["side"]==side
                coef = coefficients[leader]
                room = [q * p * (frac-COST*(2+frac*side)) for q,p,frac in zip(QTY,ending,coef)]
                expected = sum(room)
                assert abs(expected-F(r["total"])) < F("1e-24")
                state = "signal" if expected > 0 else "basket_cost_veto"
                assert r["each_leg_room_positive"] == all(v>0 for v in room)
            assert state == r["status"]
            counts[state]+=1
        assert counts == Counter(x["counts"])
        print(month, dict(counts))


if __name__ == "__main__":
    verify()
