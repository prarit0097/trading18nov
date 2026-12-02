"""Collect read-only forward observations from Delta India testnet.

Run with --directory LOCAL_DIR --once or --poll NUMBER_OF_FIVE_MINUTE_SLOTS.
The SQLite ledger stores version hashes, exact input bars and observed signals.
Missed decisions stay missed. No fill, execution return or order is inferred.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sqlite3
import sys
import time

import compression
import crosscoin
import reversal

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from crypto_skills.delta_candidate_capture import BASE, public_result


BAR = 300
RECENT_SECONDS = 60
SYMBOLS = ("BTCUSD", "ETHUSD")
RULES = (compression, crosscoin, reversal)
WINDOW = max(compression.LOOKBACK, crosscoin.LOOKBACK, reversal.LOOKBACK + 1)


def initialize(db):
    versions = {rule.__name__: sha256(Path(rule.__file__).read_bytes().replace(
        b"\r\n", b"\n")).hexdigest() for rule in RULES}
    identity = json.dumps(dict(venue=BASE, resolution="5m", symbols=SYMBOLS,
                               version=1, rules=versions), sort_keys=True)
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS identity (id INTEGER PRIMARY KEY, config TEXT NOT NULL)")
        db.execute("INSERT OR IGNORE INTO identity VALUES (1, ?)", (identity,))
        if db.execute("SELECT config FROM identity WHERE id=1").fetchone()[0] != identity:
            raise ValueError("Stored rules or venue differ. Choose a new evidence directory.")
        db.execute("CREATE TABLE IF NOT EXISTS decisions "
                   "(close_time INTEGER PRIMARY KEY, status TEXT NOT NULL, observation TEXT NOT NULL)")
        db.execute("CREATE TABLE IF NOT EXISTS gaps "
                   "(first_close INTEGER PRIMARY KEY, last_close INTEGER NOT NULL)")


def candle_window(symbol, close_time, fetch):
    start = close_time - WINDOW * BAR
    rows = fetch("/history/candles", symbol=symbol, resolution="5m",
                 start=start - 2 * BAR, end=close_time - 1)
    by_time = {}
    for row in rows:
        stamp = int(row["time"])
        if not start <= stamp < close_time:
            continue
        if stamp % BAR or stamp in by_time:
            raise ValueError(f"{symbol} returned overlapping or misaligned candles")
        bar = {key: float(row[key]) for key in ("open", "high", "low", "close", "volume")}
        if not all(isfinite(value) for value in bar.values()):
            raise ValueError(f"{symbol} returned a nonfinite candle")
        low, high = bar["low"], bar["high"]
        if not (0 < low <= bar["open"] <= high and low <= bar["close"] <= high and bar["volume"] >= 0):
            raise ValueError(f"{symbol} returned an invalid candle")
        by_time[stamp] = dict(time=stamp, **bar)
    if len(by_time) != WINDOW:
        raise ValueError(f"{symbol} provided {len(by_time)} of {WINDOW} contiguous completed bars")
    return [by_time[stamp] for stamp in range(start, close_time, BAR)]


def scan(db, *, fetch=public_result, clock=time.time):
    started = clock()
    close_time = int(started // BAR) * BAR
    existing = db.execute("SELECT status FROM decisions WHERE close_time=?", (close_time,)).fetchone()
    if existing:
        return dict(close_time=close_time, status="already_recorded", original=existing[0])
    record = dict(close_time=close_time, started_at=started, type="shadow_signal_observation")
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = {symbol: pool.submit(candle_window, symbol, close_time, fetch) for symbol in SYMBOLS}
            bars = {symbol: task.result() for symbol, task in futures.items()}
        record["bars"] = bars
        observed = clock()
        if not 0 <= observed - close_time <= RECENT_SECONDS:
            record["status"] = "late_observation"
        else:
            record["status"] = "observed"
            record["signals"] = {symbol: {rule.__name__: rule.signal(bars[symbol], bars[peer])
                                          for rule in RULES}
                                 for symbol, peer in (SYMBOLS, SYMBOLS[::-1])}
    except (OSError, TypeError, ValueError, RuntimeError, KeyError, ArithmeticError) as error:
        observed = clock()
        record.update(status="unavailable", error=str(error))
    record["observed_at"] = observed

    # A transient failure within the observation window can still recover.
    # Older unavailable or late slots are permanently excluded from forward evidence.
    retry = record["status"] == "unavailable" and observed - close_time < RECENT_SECONDS
    if not retry:
        with db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute("SELECT MAX(close_time) FROM decisions WHERE close_time < ?",
                                  (close_time,)).fetchone()[0]
            if previous is not None and previous + BAR < close_time:
                db.execute("INSERT OR IGNORE INTO gaps VALUES (?,?)", (previous + BAR, close_time - BAR))
            saved = db.execute("INSERT OR IGNORE INTO decisions VALUES (?, ?, ?)",
                               (close_time, record["status"], json.dumps(record, allow_nan=False)))
            if saved.rowcount == 0:
                return dict(close_time=close_time, status="already_recorded")
    return {k: v for k, v in dict(record, retry=retry).items() if k != "bars"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--once", action="store_true")
    choice.add_argument("--poll", type=int, metavar="SLOTS")
    args = parser.parse_args()
    if args.poll is not None and args.poll < 1:
        parser.error("--poll requires a positive slot count")
    args.directory.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.directory / "forward.sqlite", timeout=20)) as db:
        initialize(db)
        for index in range(args.poll or 1):
            result = scan(db)
            while args.poll and result.get("retry"):
                time.sleep(4)
                result = scan(db)
            print(json.dumps(result, sort_keys=True), flush=True)
            if args.poll and index + 1 < args.poll:
                next_close = result["close_time"] + BAR
                time.sleep(max(0, next_close + 4 - time.time()))


if __name__ == "__main__":
    main()
