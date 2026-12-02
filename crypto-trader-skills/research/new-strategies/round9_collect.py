"""Capture individual event windows using previously verified BLS release headers."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import gzip
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from basket_replay import SYMBOLS
from collect import page

ROOT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
STREAMS = (*SYMBOLS, *("MARK:" + s for s in SYMBOLS))
CAPTURE = ROOT / "round9-delta.json.gz"


def calendar():
    events = []
    for source in json.loads((ROOT / "round9-bls.json").read_bytes()):
        header = source["header"].replace("a.m.", "AM").replace("p.m.", "PM")
        d = datetime.strptime(header, "%I:%M %p (ET) %A, %B %d, %Y")
        d = d.replace(tzinfo=NY)
        match = re.fullmatch(r"https://www\.bls\.gov/news\.release/archives/(cpi|empsit)_(\d{8})\.htm", source["url"])
        if not match or d.strftime("%m%d%Y") != match[2] or d.strftime("%A,") not in source["header"]:
            raise ValueError(source)
        events.append((d, match[1]))
    enrolled = {d for d, _ in events}
    if len(enrolled) != len(events):
        raise ValueError("Simultaneous event")
    result = []
    for d, name in sorted(events):
        control = d - timedelta(days=7)
        while control in enrolled:
            control -= timedelta(days=7)
        result.append((name, int(d.timestamp()), int(control.timestamp())))
    return result


def collect():
    starts = sorted({t for _, event, control in calendar() for t in (event, control)})
    jobs = [(symbol, t, t + 1200, "5m") for t in starts for symbol in STREAMS]
    raw = {str(t): {} for t in starts}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for job, (symbol, rows) in zip(jobs, pool.map(page, jobs)):
            raw[str(job[1])][symbol] = sorted(rows, key=lambda r: r["time"])
    data = json.dumps(raw, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    if CAPTURE.exists():
        if gzip.decompress(CAPTURE.read_bytes()) != data:
            raise ValueError("Capture changed")
    else:
        with CAPTURE.open("xb") as f:
            f.write(gzip.compress(data, mtime=0))


if __name__ == "__main__":
    collect()
