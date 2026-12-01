"""Certify current forming-hour TD values that are independent of earlier unseen bars."""

import csv
import gzip
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).parent
HOUR = 3600 * 1_000_000
STEP = HOUR // 4
SYMBOL = "BTC-USD-210326"
DATES = ("2021-01-01", "2021-02-01", "2021-03-01")
ENTRIES = frozenset((9, 13, 22))


def utc(stamp):
    return datetime.fromtimestamp(stamp / 1_000_000, tz=UTC).isoformat()


def reconstruct(date):
    day = int(datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp()) * 1_000_000
    archive = ROOT / f"{date}-trades.csv.gz"
    provenance = {
        "archive": archive.name,
        "url": f"https://datasets.tardis.dev/v1/okex-futures/trades/{date.replace('-', '/')}/{SYMBOL}.csv.gz",
        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "bytes": archive.stat().st_size,
    }
    snap = []
    bars = {}
    now = day
    count = 0
    earlier_local = 0
    earlier_receipt = 0

    def record():
        hours = sorted(bars)
        if not hours:
            return
        assert hours == list(range(day, hours[-1] + HOUR, HOUR))
        prefix = []
        for x in range(4, len(hours)):
            closer = bars[hours[x]][3]
            comparison = bars[hours[x - 4]][3]
            prefix.append((closer > comparison) - (closer < comparison))
        polarity = prefix[-1] if prefix else None
        reset = next(
            (i for i in reversed(range(len(prefix) - 1)) if prefix[i] != polarity), None
        )
        exact = None if reset is None else polarity * (len(prefix) - reset - 1)
        if polarity == 0:
            exact = 0
        snap.append(
            {
                "poll_us": now,
                "time_utc": utc(now),
                "latest_observed_hour_us": hours[-1],
                "latest_hour_close": bars[hours[-1]][3],
                "real_hours": len(hours),
                "compared_signs": prefix,
                "reset_index": reset,
                "independent_td": exact,
                "hourly": [[t, *bars[t]] for t in hours],
            }
        )

    with gzip.open(archive, "rt", newline="", encoding="utf-8") as store:
        for item in csv.DictReader(store):
            assert item["exchange"] == "okex-futures" and item["symbol"] == SYMBOL
            t, l = int(item["timestamp"]), int(item["local_timestamp"])
            receipt = max(t, l)
            assert l >= earlier_local and receipt >= earlier_receipt
            earlier_local, earlier_receipt = l, receipt
            while now < min(day + 24 * HOUR, receipt):
                record()
                now += STEP
            if t < day or t >= day + 24 * HOUR:
                continue
            stamp = t // HOUR * HOUR
            p, size = float(item["price"]), int(item["amount"])
            if stamp not in bars:
                bars[stamp] = [p, p, p, p, size]
            else:
                b = bars[stamp]
                b[1], b[2], b[3], b[4] = max(b[1], p), min(b[2], p), p, b[4] + size
            count += 1
    while now < day + 24 * HOUR:
        record()
        now += STEP
    return {
        "date": date,
        "day_start_us": day,
        "recorded_trade_rows": count,
        "market_archive": provenance,
        "polls": snap,
    }


def phase(case):
    t = case["day_start_us"]
    window = [p for p in case["polls"] if t + 12 * HOUR <= p["poll_us"] < t + 23 * HOUR]
    assert len(window) == 44
    return {
        "all_polls_exact": all(row["independent_td"] is not None for row in window),
        "certified_polls": sum(row["independent_td"] is not None for row in window),
        "active_entry_signals": [
            [row["time_utc"], row["independent_td"]]
            for row in window
            if row["independent_td"] is not None
            and abs(row["independent_td"]) in ENTRIES
        ],
    }


if __name__ == "__main__":
    all_days = [reconstruct(day) for day in DATES]
    for case in all_days:
        case["fixed_noon_scope"] = phase(case)
        print(case["date"], case["fixed_noon_scope"], flush=True)
    (ROOT / "td985-phase-certificate.json").write_bytes(
        (json.dumps(all_days, separators=(",", ":")) + "\n").encode()
    )
