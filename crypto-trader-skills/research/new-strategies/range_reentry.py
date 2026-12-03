"""Frozen causal range re-entry comparison on original archived Delta candle bytes."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

from grid_release import load, public_minutes, seal
from holdout_calendar import COINS, STARTS, utc_date
from openlot_802_transfer import evaluate

ROOT = Path(__file__).resolve().parent
PROTOCOL = ROOT / "range_reentry_protocol.md"
OUT = ROOT / "range_reentry_results.json.gz"
PIN = "e81e19f52d168b3d02584bb32d17bc65f2408acc37d32cfc26c135077b37fe60"
ANCHORS = ("BTCUSD", "ETHUSD")
VENUES = ("demo", "production")
MODES = ("candidate", "reversed", "all_long")
STRESS = D(".001335")


def dec(value):
    return D(str(value))


def inputs(tape, t, trade):
    rows = [tape.get(u) for u in range(t - 26*60, t - 60, 60)]
    if any(r is None or trade and r["volume"] < 3 for r in rows):
        return None
    assert len(rows) == 25 and rows[-1]["time"] + 60 == t - 60
    prior, sample = rows[:20], rows[20:]
    lo = min(dec(r["low"]) for r in prior)
    hi = max(dec(r["high"]) for r in prior)
    assert 0 < lo <= hi
    mid = (lo + hi)/2
    dipped = min(dec(r["low"]) for r in sample) < lo
    climbed = max(dec(r["high"]) for r in sample) > hi
    close = dec(sample[-1]["close"])
    side = 1 if dipped and not climbed and lo < close < mid else (
        -1 if climbed and not dipped and mid < close < hi else 0)
    return dict(mid=mid, close=close, side=side)


def proposal(maps, terms, t):
    state = {
        s: (inputs(maps["production","1m",s],t,True),
            inputs(maps["production","1m","MARK:"+s],t,False))
        for s in COINS
    }
    if any(e is None for both in state.values() for e in both):
        return dict(status="incomplete_feature_window")
    signs = {e["side"] for s in ANCHORS for e in state[s]}
    if len(signs) != 1 or 0 in signs:
        return dict(status="no_joint_failed_break")
    direction, = signs
    projected = {}
    net = D(0)
    signed = True
    for symbol, (trade, mark) in state.items():
        choice = min if direction > 0 else max
        target = choice(trade["mid"],mark["mid"])
        current = trade["close"]
        units = 3*dec(terms[symbol]["contract_value"])
        gross = units*direction*(target-current)
        signed &= gross > 0
        after = gross - STRESS*units*(target+current)
        net += after
        projected[symbol] = dict(entry=str(current), target=str(target), stress_net=str(after))
    status = "eligible" if signed and net > 0 else "midpoint_room_veto"
    return dict(status=status, sides=dict.fromkeys(COINS,direction), stress_net=str(net),
                prices=projected)


def comparisons(events, terms, maps, venue):
    histories = {m: evaluate(events,terms,maps,venue,m) for m in MODES}
    portable = {}
    for kind in ("standalone","account"):
        settled = {
            mode: {e["t"]:e[kind] for e in h["events"] if e[kind]["status"]=="modeled"}
            for mode,h in histories.items()
        }
        common = sorted(set.intersection(*(set(x) for x in settled.values())))
        portable[kind] = {
            mode:{**h[kind], "trading_utc_days":len({t//86400 for t in settled[mode]}),
                  "matched_baskets":len(common),
                  "matched_net":sum(settled[mode][t]["net"] for t in common) if common else None,
                  "matched_stress":sum(settled[mode][t]["stress"] for t in common) if common else None}
            for mode,h in histories.items()
        }
    portable["events"] = {
        mode:{str(e["t"]):{kind:{k:value for k,value in e[kind].items()
                               if k in ("status","net","gross","fee","drag","stress")}
                           for kind in ("standalone","account")}
              for e in h["events"]}
        for mode,h in histories.items()
    }
    return portable


def run():
    assert sha256(PROTOCOL.read_bytes().replace(b"\r\n",b"\n")).hexdigest() == PIN
    meta_path = ROOT / "openlot_802_market.json.gz"
    meta = load(meta_path)["products"]
    receipts, blocks = {}, {}
    for date in STARTS:
        begin = utc_date(date)
        end = begin + 15*86400
        maps = defaultdict(dict)
        for venue in VENUES:
            for s in COINS:
                for kind, symbol in (("trade",s),("mark","MARK:"+s)):
                    for day in range(begin,end,86400):
                        maps[venue,"1m",symbol].update(public_minutes(day,kind,s,venue,receipts))
        counts = Counter()
        calls = []
        for t in range(begin,end,60):
            if t % 3600 not in (300,1200,2100):
                continue
            state = proposal(maps,meta["production"],t)
            counts[state["status"]] += 1
            if "sides" in state:
                calls.append(dict(t=t,**state))
        assert sum(counts.values()) == 1080
        gated = [e for e in calls if e["status"] == "eligible"]
        variants = (("gated",gated),("room_unchecked",calls))
        blocks[date] = dict(counts=dict(counts),calls=calls,
                            models={kind:{v:comparisons(selected,meta[v],maps,v) for v in VENUES}
                                    for kind,selected in variants})
        print(date, dict(counts), flush=True)
    assert len(receipts) == 480 and all(n == (1440 if key.startswith("production_") else 0)
                                      for key,(_,n) in receipts.items())
    return dict(protocol=PIN, terms=sha256(meta_path.read_bytes()).hexdigest(),
                original_responses=receipts, blocks=blocks, orders=0, account_pnl=None)


if __name__ == "__main__":
    seal(OUT,run())
