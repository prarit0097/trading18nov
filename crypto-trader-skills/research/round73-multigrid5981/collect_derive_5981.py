"""Collect public Derive history for #5981, keeping market-only fields."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen


URL = "https://api.derive.xyz/v3/public/"
INSTRUMENT = "ETH-PERP"
SESSIONS = ("2025-10-27", "2025-10-30", "2025-11-05")
FIELDS = (
    "instrument_name", "timestamp", "trade_id", "direction", "trade_price",
    "trade_amount", "mark_price", "index_price", "liquidity_role", "batch_status",
    "trade_fee", "expected_rebate",
)


def json_bytes(data):
    return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()


def request(base, route, data):
    call = Request(base + route, data=json_bytes(data), headers={
        "User-Agent": "public-market-research/1.0", "Content-Type": "application/json",
    })
    with urlopen(call, timeout=25) as response:
        return json.load(response)["result"]


def utc_bounds(day):
    start = datetime.combine(date.fromisoformat(day), time.min, timezone.utc)
    return (int(start.timestamp() * 1000), int((start + timedelta(days=1)).timestamp() * 1000) - 1)


def session(day):
    start, end = utc_bounds(day)
    params = {"instrument_name": INSTRUMENT, "from_timestamp": start, "to_timestamp": end,
              "page_size": 100}

    def page(i):
        return request(URL, "get_trade_history", {**params, "page": i})

    first = page(1)
    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = [first, *pool.map(page, range(2, first["pagination"]["num_pages"] + 1))]
    assert all(p["pagination"] == first["pagination"] for p in pages)
    source = [t for p in pages for t in p["trades"]]
    assert len(source) == first["pagination"]["count"]
    assert all(t["instrument_name"] == INSTRUMENT and start <= t["timestamp"] <= end for t in source)
    rows = [{**{k: t[k] for k in FIELDS}, "is_rfq": bool(t["rfq_id"]),
             "is_block_trade": bool(t["block_trade_id"])} for t in source]
    rows.sort(key=lambda r: (r["timestamp"], r["trade_id"], r["liquidity_role"]))
    return {"day_utc": day, "url": URL + "get_trade_history", "params": params,
            "pagination": first["pagination"], "rows": rows}


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    for day in SESSIONS:
        data = session(day)
        blob = json_bytes(data)
        (output / f"derive-eth-perp-prints-{day}.json").write_bytes(blob)
        print(day, len(data["rows"]), hashlib.sha256(blob).hexdigest())
    receipts = {}
    for day in (*SESSIONS, "2026-11-28"):
        start, end = utc_bounds(day)
        params = {"instrument_name": INSTRUMENT, "start_timestamp": start, "end_timestamp": end}
        result = request(URL, "get_funding_rate_history", params)
        rows = result["funding_rate_history"]
        assert all(start <= row["timestamp"] <= end for row in rows)
        receipts[day] = {"params": params, "rows": rows}
        print("funding", day, len(rows))
    (output / "derive-eth-perp-funding.json").write_bytes(json_bytes(receipts))


if __name__ == "__main__":
    import sys

    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent)
