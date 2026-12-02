import argparse
import csv
import datetime as dt
import hashlib
import io
import json
from collections import defaultdict
from decimal import Decimal as D, ROUND_DOWN
from pathlib import Path
from zipfile import ZipFile

parser = argparse.ArgumentParser()
parser.add_argument("--input", type=Path, required=True)
args = parser.parse_args()

def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()

def parse_hourly(folder):
    bars = defaultdict(list)
    hashes = {}
    for month in ["2022-12"] + [f"2023-{i:02d}" for i in range(1, 12)]:
        path = folder / f"BTCUSDT-1h-{month}.zip"
        expected = path.with_suffix(".zip.CHECKSUM").read_text().split()[0]
        assert checksum(path) == expected
        hashes[path.name] = expected
        with ZipFile(path) as archive:
            stream = io.TextIOWrapper(archive.open(archive.namelist()[0]), encoding="utf8")
            for row in csv.reader(stream):
                if not row[0].isdigit():
                    continue
                start = dt.datetime.fromtimestamp(int(row[0]) // 1000, dt.UTC)
                assert start.minute == 0 and start.second == 0 and row[6] == str(int(row[0])+3_599_999)
                bars[start.date()].append((start,) + tuple(D(x) for x in row[1:5]))
    for day, hours in bars.items():
        assert [x[0].hour for x in hours] == list(range(24)), day
    for a,b in zip(sorted(bars), sorted(bars)[1:]):
        assert b-a == dt.timedelta(days=1)
    return bars, hashes

def daily_ohlc4(hours):
    return (hours[0][1] + max(h[2] for h in hours) + min(h[3] for h in hours) + hours[-1][4])/4

bars, hashes = parse_hourly(args.input)
days = sorted(bars)
warm = {day: daily_ohlc4(bars[day]) for day in days}
limits = {day: (sum(warm[x] for x in days[i-3:i])/3 * D("0.95")).quantize(D("0.1"),rounding=ROUND_DOWN)
          for i,day in enumerate(days) if i >= 3}
start, end = dt.date(2023,1,1), dt.date(2023,11,8)
cohorts = []
possible_closes_on_free_archive_dates = []

def possible_cycle(day):
    limit = limits[day]
    entry_hour = next((h for h in bars[day] if h[3] <= limit), None)
    if entry_hour is None:
        return None
    entry_price = limit  # Conservative diagnostic bound for a resting buy, without assuming better open.
    take = entry_price * D("1.05")
    stop = entry_price * D("0.98")
    first = next((h for date in days if day < date <= end
                  for h in bars[date] if h[2] >= take or h[3] <= stop), None)
    result = {"activation_day":day, "entry_limit":limit, "entry_hour":entry_hour,
              "fee_exclusive_stop":stop, "fee_exclusive_take": take,
              "first_eligible_protection_hour": day + dt.timedelta(days=1),
              "first_possible_protective_cross_hour":first}
    if first:
        result["potential_exit"] = ["Stop"]*(first[3] <= stop) + ["Take"]*(first[2] >= take)
    return result

for day in days:
    if not(start<=day<=end):
        continue
    case = possible_cycle(day)
    if day.day == 1:
        hours = bars[day]
        cohorts.append({"day": day, "limit": limits[day], "low": min(h[3] for h in hours), "candidate":case})
    if case and case["first_possible_protective_cross_hour"] and case["first_possible_protective_cross_hour"][0].day == 1:
        possible_closes_on_free_archive_dates.append(case)
out = {"sources_sha256": hashes,"predeclared_entry_cohorts":cohorts,
       "diagnostic_nonfirst_entries_with_first_day_exit": possible_closes_on_free_archive_dates,
       "notes":"OHLC limit crossing screens, without claiming fills. Protection first set following the entry day close. Entry price used as limit for gating. 0.10 quote tick rounded down for buy; actual size and protective tick need dated rules."}
p=Path(__file__).with_name("round121-4650-ohlc-screen.json")
p.write_text(json.dumps(out,indent=2,default=str)+"\n",encoding="utf-8",newline="\n")
print(checksum(p))
for x in cohorts:
    print(x)
print("Diagnostics")
for x in possible_closes_on_free_archive_dates:
    print(x)

