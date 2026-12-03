"""Rebuild or verify the direction registry from release-vintage BLS table cells."""
import argparse
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "inflation_vintage_sources.json"
OUTPUT = HERE / "inflation_vintage_events.json"


def number(cell):
    return None if cell == "-" else float(cell)


def values(record):
    headline, core = [number(row[-1]) for row in record["table1_rows"]]
    if record["summary_type"] == "Table A":
        assert all(len(row) == 8 for row in record["summary_rows"])
        summary = [number(row[-2]) for row in record["summary_rows"]]
    else:
        summary = []
        for cell in record["summary_cells"]:
            action, amount = cell.split()
            assert action in {"rose", "decreased"}
            summary.append(float(amount) * (-1 if action == "decreased" else 1))
    assert summary == [headline, core], record["reference_month"]
    return headline, core


def registry():
    source = json.loads(SOURCES.read_text(encoding="utf-8"))
    records = source["records"]
    by_month = {record["reference_month"]: record for record in records}
    assert len(by_month) == len(records) == 23
    expected_months = {f"{y}-{m:02d}" for y, months in [(2024, range(11, 13)), (2025, range(1, 13)), (2026, range(1, 11))] for m in months}
    assert set(by_month) | set(source["unpublished_months"]) == expected_months
    events = []
    for record in records:
        month = record["reference_month"]
        month_start = date.fromisoformat(month + "-01")
        previous = (month_start - timedelta(days=1)).strftime("%Y-%m")
        headline, core = values(record)
        local = datetime.strptime(record["embargo"], "%I:%M a.m. (ET) %A, %B %d, %Y").replace(tzinfo=ZoneInfo("America/New_York"))
        assert local.strftime("%A") in record["embargo"]
        assert re.search(r"/cpi_" + local.strftime("%m%d%Y") + r"\.(htm|pdf)$", record["url"])
        if local.year < 2025:
            continue
        assert date(2025, 1, 1) <= local.date() <= date(2026, 12, 2)
        old_head, old_core = values(by_month[previous]) if previous in by_month else (None, None)
        side = None
        if None not in (headline, core, old_head, old_core):
            side = int(headline < old_head and core < old_core) - int(headline > old_head and core > old_core)
        payload = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        utc = local.astimezone(timezone.utc)
        events.append(dict(release_date=local.date().isoformat(), t=int(utc.timestamp()), embargo_utc=utc.isoformat(), reference_month=month, side=side, headline=headline, core=core, previous_reference_month=previous, previous_headline=old_head, previous_core=old_core, url=record["url"], source_sha256=hashlib.sha256(payload).hexdigest()))
    assert len(events) == 22 and all(a["t"] < b["t"] for a, b in zip(events, events[1:]))
    canonical_source = SOURCES.read_text(encoding="utf-8").encode("utf-8")
    return dict(units="Monthly seasonally adjusted CPI-U change, percent; side +1 long, -1 short, 0 abstain, null unknown.", baseline_reference_month="2024-11", unpublished_reference_months=source["unpublished_months"], source_file_sha256=hashlib.sha256(canonical_source).hexdigest(), events=events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = registry()
    if args.write:
        OUTPUT.write_bytes((json.dumps(result, indent=2, allow_nan=False) + "\n").encode())
    assert result == json.loads(OUTPUT.read_text(encoding="utf-8"))
    for year in (2025, 2026):
        subset = [e for e in result["events"] if e["release_date"].startswith(str(year))]
        print(year, {str(side): sum(e["side"] == side for e in subset) for side in (1, -1, 0, None)})

