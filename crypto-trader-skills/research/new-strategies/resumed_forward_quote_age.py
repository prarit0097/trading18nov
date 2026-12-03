"""Diagnose where the frozen three-second quote window elapsed using recorded clocks."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from round6_live import SYMBOLS, file_hash
from round6_live_status import check


def diagnose(folder):
    schedule = json.loads((folder / "schedule.json").read_bytes())
    counts = Counter()
    slot_rows = []
    by_symbol = {symbol: [] for symbol in SYMBOLS}
    for slot in range(schedule["first"], schedule["last"] + 1, 300):
        path = folder / f"{slot}.json"
        if not path.exists():
            continue
        row = json.loads(path.read_bytes())
        if row["slot"] != slot:
            raise ValueError("Slot identity mismatch")
        if "external" not in row:
            counts["missed"] += 1
            continue
        check(row)
        books = row["books"]
        if set(books) != set(SYMBOLS):
            counts["partial_books"] += 1
            continue
        clocks = [books[s] for s in SYMBOLS]
        if any(not (b["exchange_at"] <= b["received_at"] <= row["observed_at"]
                    and slot <= b["received_at"] and b["bid"] < b["ask"]) for b in clocks):
            counts["invalid_clocks_or_crossed_quotes"] += 1
            continue
        last_receipt = max(b["received_at"] for b in clocks)
        expires = min(b["exchange_at"] + 3 for b in clocks)
        stale_on_arrival = []
        for s in SYMBOLS:
            age = books[s]["received_at"] - books[s]["exchange_at"]
            by_symbol[s].append(age)
            if age > 3:
                stale_on_arrival.append(s)
        if stale_on_arrival:
            category = "at_least_one_stale_at_own_receipt"
        elif last_receipt > expires:
            category = "individually_fresh_no_common_window"
        elif row["observed_at"] > expires:
            category = "common_window_elapsed_before_decision"
        else:
            category = "all_fresh_at_decision"
        original = all(b["fresh"] for b in clocks)
        if original != (category == "all_fresh_at_decision"):
            raise ValueError("Freshness decomposition disagrees with original")
        counts[category] += 1
        slot_rows.append(dict(slot_utc=row["slot_utc"], classification=category,
                              stale_on_arrival=stale_on_arrival,
                              available_common_seconds=round(expires-last_receipt, 3)))
    age_report = {s: dict(n=len(ages), stale=sum(a > 3 for a in ages),
                          median_age_seconds=round(median(ages), 3))
                  for s, ages in by_symbol.items() if ages}
    return dict(registered=schedule["slots"], coverage=sum(counts.values()),
                schedule_hash=file_hash(folder / "schedule.json"), categories=dict(counts),
                quote_receipt_age=age_report, rows=slot_rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = diagnose(args.folder)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(result["categories"], result["quote_receipt_age"])
