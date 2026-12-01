from collections import deque
from csv import reader
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile
import json
import statistics

from PIL import Image

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
MINUTE = 60_000
FIVE = 5 * MINUTE
HIGHER = 120 * MINUTE
HOUR = 60 * MINUTE


def ts(text):
    return int(datetime.fromisoformat(text).replace(tzinfo=timezone.utc).timestamp() * 1000)


def date(stamp):
    return datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat()


START, END = ts("2024-01-27T16:00"), ts("2024-02-03T16:00")
WARMUP = ts("2024-01-20")
VISIBLE = ts("2024-02-02T18:15")


def bars(market, interval):
    data = {}
    for f in sorted(PUBLIC.glob(f"{market}-{interval}-*.zip")):
        with ZipFile(f) as z:
            for r in reader(z.read(z.namelist()[0]).decode().splitlines()):
                if r[0].isdigit():
                    data[int(r[0])] = tuple(D(x) for x in r[1:6])
    assert data
    return data


def aggregate(rows):
    return (rows[0][0], max(r[1] for r in rows), min(r[2] for r in rows), rows[-1][3], sum(r[4] for r in rows))


def line_inputs(high, low, close, past_close):
    tr = max(high - low, abs(high - past_close), abs(low - past_close))
    half = (high + low) / 2
    return half - tr, half + tr, close


def supertrend(up, dn, close, past):
    if past is None:
        return up, dn, close, 1, up
    p_up, p_dn, p_close, p_state, _ = past
    choose_up = max(up, p_up) if p_close > p_up else up
    choose_down = min(dn, p_dn) if p_close < p_dn else dn
    state = 1 if close > p_dn else -1 if close < p_up else p_state
    return choose_up, choose_down, close, state, choose_up if state == 1 else choose_down


def strategy_paths(market):
    fast, higher, minute = (bars(market, x) for x in ("5m", "2h", "1m"))
    assert all(aggregate([minute[stamp + i * MINUTE] for i in range(5)])[:4] == fast[stamp][:4]
               for stamp in range(WARMUP, END, FIVE))
    assert all(aggregate([fast[stamp + i * FIVE] for i in range(24)])[:4] == higher[stamp][:4]
               for stamp in range(WARMUP, END, HIGHER))

    standard, confirmed, legacy, developing = None, None, None, None
    close_12, close_26, macd_9 = deque(maxlen=12), deque(maxlen=26), deque(maxlen=9)
    paths = []
    for stamp in range(WARMUP, END, FIVE):
        group_start = stamp // HIGHER * HIGHER
        prev_close = higher[group_start - HIGHER][3]
        open_, high, low, close, volume = fast[stamp]
        prior_state = standard[3] if standard else 1
        standard = supertrend(*line_inputs(high, low, close, fast[stamp - FIVE][3]), standard)

        if stamp == group_start or stamp == WARMUP:
            current_high, current_low = high, low
        else:
            current_high, current_low = max(current_high, high), min(current_low, low)
        developing = supertrend(*line_inputs(current_high, current_low, close, prev_close), developing)

        pick = group_start if stamp + FIVE == group_start + HIGHER else group_start - HIGHER
        hn, ln, cn = higher[pick][1:4]
        confirmed = supertrend(*line_inputs(hn, ln, cn, higher[pick - HIGHER][3]), confirmed)
        values = higher[group_start][1:4]
        legacy = supertrend(*line_inputs(*values, prev_close), legacy)

        close_12.append(close)
        close_26.append(close)
        macd = sum(close_12) / 12 - sum(close_26) / 26 if len(close_26) == 26 else None
        if macd is not None:
            macd_9.append(macd)
        signal = sum(macd_9) / 9 if len(macd_9) == 9 else None
        flags = {}
        for name, values in (("confirmed", confirmed), ("developing", developing), ("projected", legacy)):
            mstate = values[3]
            entry = 0
            if signal is not None:
                if standard[3] == mstate == 1 and prior_state == -1 and macd > signal:
                    entry = 1
                if standard[3] == mstate == -1 and prior_state == 1 and macd < signal:
                    entry = -1
            flags[name] = {"trend": mstate, "line": values[4], "entry": entry}
        if stamp >= START:
            paths.append({"time": stamp, "close": close, "chart_line": standard[4], "chart_trend": standard[3],
                          "macd": macd, "signal": signal, **flags})
    return paths


def screenshot_probe(paths):
    path = PUBLIC / "chart-1985.png"
    with Image.open(path) as source:
        img = source.convert("RGB")
    assert img.size == (1751, 1892)
    pixels = img.load()
    data = {p["time"]: p for p in paths}
    colors = {"htf": {1: (33, 150, 243), -1: (255, 152, 0)},
              "local": {1: (76, 175, 80), -1: (255, 82, 82)}}
    x_start, stride = 52, 6
    results = {}
    for mode in ("chart", "confirmed", "developing", "projected"):
        charts = {}
        for shift in (-2, -1, 0, 1, 2):
            nearest = []
            for i in range(258):
                p = data[VISIBLE + (i + shift) * FIVE]
                if mode == "chart":
                    value, color = p["chart_line"], colors["local"][p["chart_trend"]]
                else:
                    value, color = p[mode]["line"], colors["htf"][p[mode]["trend"]]
                y = 359 + (43500 - float(value)) * (464 / 900)
                x = x_start + i * stride
                coords = [j for j in range(356, 825) if pixels[x, j] == color or pixels[x + 1, j] == color]
                distance = min((abs(j - y) for j in coords), default=500)
                nearest.append(distance)
            charts[shift] = [sum(a <= 2.5 for a in nearest), sum(a <= 5 for a in nearest), sum(a <= 10 for a in nearest), statistics.median(nearest)]
        results[mode] = charts
    return results


if __name__ == "__main__":
    out = {}
    for sym in ("BTCUSDT", "ETHUSDT"):
        rows = strategy_paths(sym)
        print(sym, {mode:sum(x[mode]["entry"] != 0 for x in rows) for mode in ("developing", "confirmed", "projected")})
        out[sym] = rows
    print(screenshot_probe(out["BTCUSDT"]))
    (ROOT / "paths1985.json").write_bytes((json.dumps(out, separators=(",", ":"), default=str) + "\n").encode("utf-8"))
