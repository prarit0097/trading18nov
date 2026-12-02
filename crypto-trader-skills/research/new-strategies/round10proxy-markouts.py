"""Independent offline replay of force features and descriptive Binance candle markouts."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
QTY = dict(BTCUSD=Decimal(".003"), ETHUSD=Decimal(".03"), SOLUSD=Decimal(3), XRPUSD=Decimal(3))
SIDE_COST = Decimal(".00089")
LIMIT = Decimal("109.44")


def need(condition, text):
    if not condition:
        raise ValueError(text)


def date_key(t):
    return datetime.fromtimestamp(t, timezone.utc).date().isoformat()


def csv_rows(path):
    with ZipFile(path) as archive:
        name, = archive.namelist()
        with archive.open(name) as binary, TextIOWrapper(binary, encoding="utf-8-sig") as stream:
            yield from csv.DictReader(stream)


def qualify(rows, times, t):
    lo, split, hi = [bisect_left(times, (t + offset) * 1000) for offset in (-1860, -360, -60)]
    early = rows[lo:split]
    late = rows[split:hi]
    for winner, other, direction in [("SELL", "BUY", 1), ("BUY", "SELL", -1)]:
        winner_size = max((q for _, s, q in early if s == winner), default=0)
        opposite_size = max((q for _, s, q in early if s == other), default=0)
        if winner_size >= 2 * max(1, opposite_size) and all(s != winner for _, s, _ in late):
            return direction
    return 0


def load_inputs(manifest, cache):
    prices = {s: {} for s in QTY}
    events = defaultdict(list)
    dates = defaultdict(set)
    counts = Counter()
    for item in manifest:
        filename = item["url"].split("/")[-1]
        path = cache / filename
        if item["status"] == "no_daily_zip":
            need(not path.exists() and "_PERP-" in filename, "Unexpected cached missing file")
            counts["missing_zip"] += 1
            continue
        need(item["status"] == "verified" and sha256(path.read_bytes()).hexdigest() == item["sha256"],
             f"File checksum mismatch: {filename}")
        counts["verified_zip"] += 1
        if "_PERP-" not in filename:
            s = filename.split("-5m-")[0][:-1]
            for row in csv_rows(path):
                t = int(row["open_time"])
                need(t % 300000 == 0 and int(row["close_time"]) == t + 299999, "Unexpected candle clock")
                need(t // 1000 not in prices[s], "Repeated candle")
                prices[s][t // 1000] = tuple(Decimal(row[k]) for k in ["open", "close", "volume"])
            continue
        s = filename.split("_")[0]
        day = filename[-14:-4]
        dates[s].add(day)
        grouped = defaultdict(set)
        for row in csv_rows(path):
            counts["raw_rows"] += 1
            if date_key(int(row["time"])/1000) == day:
                grouped[int(row["time"])].add(tuple(sorted(row.items())))
        for t, cluster in grouped.items():
            if len(cluster) != 1:
                continue
            row = dict(next(iter(cluster)))
            size, orig, last = (Decimal(row[k]) for k in ("accumulated_fill_quantity", "original_quantity", "last_fill_quantity"))
            if (row["order_status"] == "FILLED" and row["side"] in ("BUY", "SELL")
                    and 0 < last <= size == orig and int(size) == size):
                events[s].append((t, row["side"], int(size)))
                counts["accepted_rows"] += 1
    events = {s:sorted(rows) for s, rows in events.items()}
    return prices, dates, events, counts


def summary(records):
    if not records:
        return {"n": 0}
    overlapping = sum(b["time"] - a["time"] < 600 for a, b in zip(records, records[1:]))
    out = {"n": len(records), "dates": len({date_key(r["time"]) for r in records}),
           "overlap_with_previous": overlapping,
           "same_as_long": sum(all(d == 1 for d in r["sides"].values()) for r in records)}
    for method in ("signal", "long", "reverse"):
        values = [Decimal(r[method]) for r in records]
        costs = [Decimal(r["allowance"]) for r in records]
        notionals = [Decimal(r["notional"]) for r in records]
        out[method] = {"gross_positive": sum(x > 0 for x in values),
                       "above_allowance": sum(x > c for x,c in zip(values,costs)),
                       "mean_gross_bp": float(sum(x/n for x,n in zip(values,notionals))*10000/len(values)),
                       "mean_after_allowance_bp": float(sum((x-c)/n for x,c,n in zip(values,costs,notionals))*10000/len(values))}
    out["signal_beats_long"] = sum(Decimal(r["signal"]) > Decimal(r["long"]) for r in records)
    out["signal_ties_long"] = sum(Decimal(r["signal"]) == Decimal(r["long"]) for r in records)
    return out


def evaluate(source, cache):
    study = json.loads(source.read_text())
    prices, dates, events, counts = load_inputs(study["source_files"], cache)
    times = {s:[t for t,_,_ in ev] for s,ev in events.items()}
    all_records, periods = [], []
    for p in study["periods"]:
        month = p["month"]
        start = int(datetime(2024,month,1,tzinfo=timezone.utc).timestamp())
        expected = {r["time"]:r for r in p["raw_proposals"]}
        records, observed, missing = [], {}, []
        coverage = 0
        for t in range(start+2100, start+15*86400-600, 300):
            if t % 3600 == 0 or (t+600)//3600 != t//3600:
                continue
            needed = {date_key(t-1860), date_key(t-60-0.001)}
            if any(not needed.issubset(ds) for ds in dates.values()):
                continue
            coverage += 1
            signs = {s:qualify(events[s],times[s],t) for s in QTY}
            if not all(signs.values()):
                continue
            observed[t] = signs
            floor = sum(QTY[s]*prices[s][t-300][1] for s in QTY)/5
            need(floor > LIMIT and abs(floor-Decimal(str(expected[t]["five_x_margin_before_buffers"]))) < Decimal("1e-9")
                 and expected[t]["status"] == "planning_veto", "Planning floor inconsistent")
            if any(t+dt not in prices[s] or prices[s][t+dt][2] <= 0 for s in QTY for dt in (0,600)):
                missing.append(t)
                continue
            dollars = {s:QTY[s]*(prices[s][t+600][0] - prices[s][t][0]) for s in QTY}
            gross = sum(signs[s]*dollars[s] for s in QTY)
            allowance = SIDE_COST*sum(QTY[s]*(prices[s][t][0]+prices[s][t+600][0]) for s in QTY)
            notional = sum(QTY[s]*prices[s][t][0] for s in QTY)
            records.append(dict(time=t, sides=signs, notional=str(notional), allowance=str(allowance),
                                signal=str(gross), long=str(sum(dollars.values())), reverse=str(-gross)))
        need(coverage==p["decisions"]["feature_covered"] and observed=={t:r["side"] for t,r in expected.items()}
             and p["settled"]==0 and p["metrics"] is None, "Frozen outcome or feature mismatch")
        periods.append(dict(month=month, funding_clear_covered=coverage, missing_endpoints=missing, **summary(records)))
        all_records.extend(records)
    return dict(input_sha256=sha256(source.read_bytes()).hexdigest(),counts=counts, periods=periods,
                pooled=summary(all_records), records=all_records)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    a.out.write_text(json.dumps(evaluate(HERE/"round10proxy-results.json", a.cache), sort_keys=True,
                                indent=2, allow_nan=False)+"\n",encoding="utf8")
