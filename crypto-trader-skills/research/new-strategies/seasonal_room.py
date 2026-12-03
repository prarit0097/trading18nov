"""Replay the frozen earlier-day, same-UTC-minute feasibility gate."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from statistics import median
import gzip
import json
import sys

import alt_public_capture as public
from basket_replay import SYMBOLS
from crosslead_v2 import load
from lag_response import clocks
from peer_public_capture import source_job
from residual_newdays import propose
from r6_session_transport import model
from shock_recovery import cut, indexed

BASE = Path(__file__).resolve().parent
SPEC = "017698a3027b03761ff711374414f7ff0f37da221991a7b9613fbaf2b0ceef06"
TRAIN, TEST = "nov11_20", "nov22_dec01"
DAY = 86400
NAMES = (*SYMBOLS, *("MARK:" + s for s in SYMBOLS))
ASSET_FILES = ("training", "features", "demo", "production")
HURDLE = Decimal(".00267")


def path(name):
    return BASE / ("seasonal_room_" + name + ".json.gz")


def read(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def save(p, value):
    raw = json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()
    if p.exists():
        assert gzip.decompress(p.read_bytes()) == raw
    else:
        p.write_bytes(gzip.compress(raw, mtime=0))
    assert p.stat().st_size < 3_000_000


def collect_venue(venue, frequency, stamps):
    public.CACHE = Path("F:/Trade-research-scratch/seasonal-room") / venue
    public.CACHE.mkdir(parents=True, exist_ok=True)
    public.API = {"demo": "https://cdn-ind.testnet.deltaex.org/v2/",
                  "production": "https://api.india.delta.exchange/v2/"}[venue]
    daily = defaultdict(set)
    for t in stamps:
        daily[t // DAY].add(t)
    jobs = [(s, frequency, daily[k]) for k in sorted(daily) for s in NAMES]
    with ThreadPoolExecutor(4) as pool:
        receipts = list(pool.map(source_job, jobs))
    return receipts


def collect():
    m = BASE / "crosslead_v2_manifest.json"
    manifest = json.loads(m.read_bytes())
    mhash = sha256(m.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if not path("training").exists():
        raw = load(TRAIN, manifest)
        slices = {}
        for t in clocks(TRAIN):
            basket = {}
            for s in SYMBOLS:
                bars = [raw["BIN:" + s].get(u) for u in range(t, t + 600, 60)]
                if all(b and b[3] > 0 for b in bars):
                    basket[s] = [bars[0][1], bars[-1][2]]
            slices[t] = basket
        save(path("training"), dict(source=mhash, data=slices))
    sampled = clocks(TEST)
    mins = {u for t in sampled for u in range(t - 60, t + 601, 60)}
    if not path("demo").exists():
        raw = load(TEST, manifest)
        save(path("demo"), dict(source=mhash, series={s: cut(raw[s], mins) for s in NAMES}))
    if not path("features").exists():
        mids = {u for t in sampled for u in range(t - 3900, t, 300)}
        save(path("features"), collect_venue("demo", "5m", mids))
    if not path("production").exists():
        save(path("production"), collect_venue("production", "1m", mins))


def decode(receipts):
    raw = defaultdict(list)
    for src in receipts:
        raw[src["symbol"]].extend(src["rows"])
    assert set(raw) == set(NAMES)
    assert all(len(a) == len({r[0] for r in a}) for a in raw.values())
    return indexed(raw)


def decimal(x):
    return Decimal(str(x))


def gate(train, units, train_clocks, test_clocks):
    values = defaultdict(list)
    assert set(map(int, train)) == set(train_clocks) and max(train_clocks) + 600 < min(test_clocks)
    for t in train_clocks:
        vals = train[str(t)]
        if set(vals) == set(SYMBOLS):
            start = sum(units[s] * decimal(a) for s, (a,b) in vals.items())
            move = sum(units[s] * abs(decimal(b) - decimal(a)) for s, (a,b) in vals.items())
            values[t % DAY].append(move / start)
    return {k: (median(values[k]) if len(values[k]) == 10 else None)
            for k in {t % DAY for t in train_clocks}}


def ceiling(t, tape, units):
    ranges = [(tape["MARK:" + s].get(t), tape["MARK:" + s].get(t + 600), q) for s,q in units.items()]
    if any(not a or not b for a,b,q in ranges):
        return None
    move = sum(q * abs(decimal(b["open"]) - decimal(a["open"])) for a,b,q in ranges)
    cost = sum(q * (decimal(b["open"]) + decimal(a["open"])) for a,b,q in ranges) * Decimal(".00089")
    return dict(base=move > cost, stress=move > cost * Decimal("1.5"))


def score(input_files=None, train_clocks=None, scheduled=None, protocol=SPEC):
    input_files = input_files or {s: path(s) for s in ASSET_FILES}
    train_clocks = train_clocks or clocks(TRAIN)
    scheduled = scheduled or clocks(TEST)
    history = {s: read(p) for s,p in input_files.items()}
    specs = read(BASE / "shock_recovery_inputs.json.gz")
    metadata = {k: specs[k + "_products"] for k in ("demo", "production")}
    units = {s: 3 * decimal(metadata["demo"][s]["contract_value"]) for s in SYMBOLS}
    assert all(units[s] == 3 * decimal(metadata["production"][s]["contract_value"]) for s in SYMBOLS)
    ref = gate(history["training"]["data"], units, train_clocks, scheduled)
    feature = decode(history["features"])
    tapes = {"demo": indexed(history["demo"]["series"]), "production": decode(history["production"])}
    states = {}
    arms = defaultdict(list)
    for t in scheduled:
        room = ref[t % DAY]
        passed = room is not None and room > HURDLE
        long = dict(t=t, sides=dict.fromkeys(SYMBOLS, 1))
        arms["long"].append(long)
        if passed:
            arms["gated_long"].append(long)
        label, proposal = propose(feature, t, metadata["demo"])
        states[t] = dict(room=str(room) if room is not None else None, passed=passed, residual=label)
        if proposal:
            event = dict(t=t, sides=proposal[0])
            arms["residual"].append(event)
            if passed:
                arms["gated_residual"].append(event)
                arms["reverse_gated"].append(event)
    out = {}
    for venue, tape in tapes.items():
        metrics = {}
        for arm in ("long", "gated_long", "residual", "gated_residual", "reverse_gated"):
            policy = "reverse" if arm == "reverse_gated" else "candidate"
            prices = model(arms[arm], tape, metadata[venue], policy)
            metrics[arm] = prices["summary"]
            metrics[arm]["by_clock"] = [[e["t"],a["status"],a.get("model", {}).get("net"),
                                         b["status"],b.get("model", {}).get("net")]
                                        for e,a,b in zip(arms[arm], prices["standalone"], prices["chronological"])]
        potential = defaultdict(Counter)
        for t, row in states.items():
            c = ceiling(t, tape, units)
            for group in ("all", "pass" if row["passed"] else "outside"):
                p = potential[group]
                p["clocks"] += 1
                if c is not None:
                    p["priced"] += 1
                    for k,v in c.items():
                        p[k] += int(v)
        out[venue] = dict(arms=metrics, ceilings=potential)
    return dict(protocol=protocol, sources={v: sha256(p.read_bytes()).hexdigest() for v,p in input_files.items()},
                prior_slot_medians={k: str(v) if v is not None else None for k,v in ref.items()},
                states=states, venues=out, orders=0)


if __name__ == "__main__":
    assert sha256((BASE/"seasonal_room_protocol.md").read_bytes().replace(b"\r\n", b"\n")).hexdigest() == SPEC
    if "--capture" in sys.argv:
        collect()
    result = score()
    save(path("results"), result)
    print("slots passing:", sum(v is not None and decimal(v)>HURDLE for v in result["prior_slot_medians"].values()))
    for name, market in result["venues"].items():
        print(name, market["ceilings"])
        for arm, v in market["arms"].items():
            print(arm, v["standalone"], v["chronological"])
