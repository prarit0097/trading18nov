import csv
import gzip
import json
from datetime import datetime
from pathlib import Path

root = Path(__file__).resolve().parent
report = json.loads((root / "fmz-native-round95-643-expiry-warmup.json").read_bytes())
frames = json.loads((root / "rollover-frames.json").read_bytes())
assert report["results"] == []
assert report["coverage"][0][1].startswith("Pending")
hour = 3_600_000_000

def timestamp(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1_000_000)

for coin, market in report["market_evidence"]["raw_dated_markets"].items():
    with gzip.open(root / f"{coin}-USD-191115-trades.csv.gz", "rt", encoding="ascii") as stream:
        records = [(int(r["timestamp"]), int(r["local_timestamp"])) for r in csv.DictReader(stream)]
    groups = set(event // hour for event, arrival in records)
    assert len(groups) == market["new_nonempty_hours"] == 16
    assert timestamp(market["minimum_hour_cut_if_forming_bar_is_included_utc"]) == (min(groups) + 50) * hour
    assert timestamp(market["minimum_hour_cut_if_only_closed_bars_utc"]) == (min(groups) + 51) * hour
    if coin == "BSV":
        first = {}
        for event, arrival in records:
            key = event // hour
            first[key] = min(first.get(key, arrival), arrival)
        for frame in frames:
            clock = frame["utc_us"]
            admitted = sum(value <= clock for value in first.values())
            assert frame["new_next_week_H1_count_including_forming"] == admitted
            for role in ("this_week", "next_week", "quarter"):
                assert frame[role]["receive_us"] <= clock

replay = report["unchanged_BSV_replay"]
assert replay["actual"]["newHistorySkips"] == len(frames) == 18_799
assert replay["actual"]["positionReads"] == 0
assert replay["actual"]["simulatedHelperOrderCalls"] == []
assert replay["actual"]["fixture_unmatched_end"] == 100
assert replay["positive_control"]["fixture_unmatched_end"] == 0
print("Independently verified archive H1 clocks, 18,799 gated polls and Pending status")
