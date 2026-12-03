"""Evaluate the precommitted common-direction basket with frozen leader coefficients."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from statistics import mean
import gzip
import json

from market_runs import CASH, account_rows, empty_accounts, markout
from move_budget import PERIODS, SYMBOLS, UNITS, utc
from ridge_forecast import ARMS, agg, source
from round7_replay import index

ROOT = Path(__file__).resolve().parent
REG = ROOT / "leader_basket_surplus_protocol.md"
OUT = ROOT / "leader_basket_surplus_results.json.gz"
QTY = {s: D(str(UNITS[s])) for s in SYMBOLS}
COST = D(".001335")
DEVELOPMENT = ("may", "june", "july")
HOLDOUT = ("september", "october", "november")


def windows(month):
    first, end = (utc(f"2026-{PERIODS[month]:02}-{day:02}") for day in (1, 16))
    return (t for t in range(first, end - 600, 600)
            if t % 3600 != 0 and t // 3600 == (t + 600) // 3600)


def observation(t, tape):
    opens = (t - 1200, t - 900, t - 600)
    blocks = [[tape["MARK:" + s].get(u) for s in SYMBOLS] for u in opens]
    if (not all(all(row) for row in blocks)
            or any(tape[s].get(t - 600, {}).get("volume", 0) <= 0 for s in SYMBOLS)):
        return dict(status="missing_feature")
    closes = [dict(zip(SYMBOLS, (D(str(r["close"])) for r in rows))) for rows in blocks]
    a, _, b = closes
    moves = {s: b[s] - a[s] for s in SYMBOLS}
    room = {s: QTY[s] * (abs(moves[s]) - COST * (a[s] + b[s])) for s in SYMBOLS}
    leader = min(SYMBOLS, key=lambda s: (-room[s], s))
    side = (moves[leader] > 0) - (moves[leader] < 0)
    agreed = sum(side * x > 0 for x in moves.values())
    if room[leader] <= 0 or agreed < 3:
        return dict(status="leader_or_breadth_veto", leader=leader, bread=agreed)
    return dict(status="direction", leader=leader, side=side, bread=agreed,
                prior_leader_room=str(room[leader]), last={s: str(b[s]) for s in SYMBOLS})


def labels(t, tape):
    rows = [[tape["MARK:" + s].get(u) for s in SYMBOLS] for u in (t, t + 600)]
    return [[D(str(x["open"])) for x in line] for line in rows] if all(all(line) for line in rows) else None


def train(blocks):
    days = defaultdict(lambda: defaultdict(list))
    counts = {}
    for month in DEVELOPMENT:
        tape = index(blocks[month])
        c = Counter()
        for t in windows(month):
            f = observation(t, tape)
            c[f["status"]] += 1
            if f["status"] != "direction":
                continue
            p = labels(t, tape)
            if p is None:
                c["missing_mark_endpoint"] += 1
                continue
            a, b = p
            days[f["leader"]][t // 86400].append([f["side"] * (y / x - 1) for x, y in zip(a, b)])
        counts[month] = dict(c)
    daily = {s: {day: list(map(mean, zip(*items))) for day, items in sorted(values.items())}
             for s, values in days.items()}
    coefficients = {s: dict(zip(SYMBOLS, map(mean, zip(*d.values()))))
                    for s, d in daily.items() if len(d) >= 5}
    return daily, coefficients, counts


def predict(row, model):
    if row["status"] != "direction":
        return row
    coef = model.get(row["leader"])
    if coef is None:
        return dict(row, status="insufficient_leader_dates")
    rooms = {}
    for s, frac in coef.items():
        p = D(row["last"][s])
        end = p * (1 + row["side"] * frac)
        if end <= 0:
            return dict(row, status="invalid_terminal_forecast")
        rooms[s] = QTY[s] * (p * frac - COST * (p + end))
    total = sum(rooms.values())
    return dict(row, status="signal" if total > 0 else "basket_cost_veto",
                rooms={s: str(v) for s, v in rooms.items()}, total=str(total),
                each_leg_room_positive=all(v > 0 for v in rooms.values()))


def summarize_accounts(rows, key, account):
    totals = {}
    for arm in ARMS:
        counts = Counter(r[key][arm]["status"] for r in rows)
        settled = [r[key][arm] for r in rows if r[key][arm]["status"] == "settled"]
        totals[arm] = dict(counts=dict(counts), **agg(settled))
        if account is not None:
            state = account[arm]
            totals[arm].update(
                terminal_net=float(state["cash"]-CASH) if state["active"] else None,
                terminal_drawdown=float(state["dd"]) if state["active"] else None
            )
    return totals


def evaluate(month, market, meta, model):
    tape = index(market)
    base_accounts, stringent_accounts = empty_accounts(), empty_accounts()
    records = []
    for t in windows(month):
        row = predict(observation(t, tape), model)
        row["t"] = t
        if "total" in row:
            p = labels(t, tape)
            if p:
                row["marks"] = markout([[float(x) for x in line] for line in p], row["side"])
        if row["status"] == "signal":
            row["fixed"], row["account"] = account_rows(t, tape, meta, row["side"], base_accounts)
            if row["each_leg_room_positive"]:
                _, row["strict_account"] = account_rows(t, tape, meta, row["side"], stringent_accounts)
        records.append(row)
    admits = [r for r in records if r["status"] == "signal"]
    strict = [r for r in admits if r["each_leg_room_positive"]]
    shared = [r for r in admits if all(r["fixed"][k]["status"] == "settled" for k in ARMS)]
    marks = {k: agg([r["marks"][k] for r in records if "marks" in r]) for k in ARMS}
    return dict(records=records, counts=dict(Counter(r["status"] for r in records)),
                all_forecasts_mark_diagnostic=marks, standalone=summarize_accounts(admits, "fixed", None),
                matched_standalone=summarize_accounts(shared, "fixed", None),
                sequential=summarize_accounts(admits, "account", base_accounts),
                strictly_positive_leg_signals=len(strict),
                strict_standalone=summarize_accounts(strict, "fixed", None),
                strict_sequential=summarize_accounts(strict, "strict_account", stringent_accounts))


def main():
    raw = REG.read_bytes().replace(b"\r\n", b"\n")
    hist = json.loads(gzip.decompress((ROOT / "delta-round2.json.gz").read_bytes()))
    evaldata = source("delta-basket-repeat.json.gz")
    meta = source("shock_recovery_inputs.json.gz")["demo_products"]
    assert all(QTY[s] == 3*D(meta[s]["contract_value"]) for s in SYMBOLS)
    daily, coef, counts = train(hist)
    evaluation = {m: evaluate(m, evaldata[m], meta, coef) for m in HOLDOUT}
    protocol = dict(sha256=sha256(raw).hexdigest(), files={
        name: sha256((ROOT/name).read_bytes()).hexdigest()
        for name in ("delta-round2.json.gz", "delta-basket-repeat.json.gz", "shock_recovery_inputs.json.gz")
    })
    data = dict(protocol=protocol, training=counts, daily=daily, coefficients=coef,
                evaluation=evaluation, orders=0, account_pnl=None)
    content = json.dumps(data, sort_keys=True, allow_nan=False, default=str, separators=(",", ":")).encode()
    return data, content


if __name__ == "__main__":
    from argparse import ArgumentParser

    parser = ArgumentParser()
    parser.add_argument("--write", action="store_true")
    result, encoded = main()
    if parser.parse_args().write:
        OUT.write_bytes(gzip.compress(encoded, mtime=0))
    assert gzip.decompress(OUT.read_bytes()) == encoded
    print("training dates by leader", {s: len(d) for s,d in result["daily"].items()})
    for month, block in result["evaluation"].items():
        print(month, block["counts"], "strict", block["strictly_positive_leg_signals"])
