"""Match the publisher's daily order-limit plot to Binance BTCUSDT minute bars."""

import argparse
import csv
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from hashlib import sha256
import io
import json
import math
from pathlib import Path
from zipfile import ZipFile

from PIL import Image

MONTHS = {
    "2023-10": "153f1322695d16a12cab261b7798045323d9f893b19d35d95ffe94a62530b4de",
    "2023-11": "63aa156170b2316927ae4c4928cc78866934a02b4bbc14c730b5fe4790383a80",
}
IMAGE_SHA = "344748d52267e5e4fe1f728dfce0b525be5fd66a30ac1468734e3f559c47e3ae"
SOURCE_SHA = "f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c"
ROUND97_SHA = "6c0afe88bbaae5f1b3e329446fd3f7a04246a4b765145218489016ee72128937"
END_LABEL = datetime(2023, 11, 8, tzinfo=UTC)
MINUTE = 60_000
DAY = timedelta(days=1)
LINE = {(54, 58, 69), (105, 108, 116), (154, 156, 162), (205, 206, 208)}


def verified(path, expected):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == expected, path.name
    return raw


def read_minutes(october, november):
    bars, manifest = {}, []
    for path, (month, expected) in zip((october, november), MONTHS.items(), strict=True):
        data = verified(path, expected)
        filename = f"BTCUSDT-1m-{month}.zip"
        manifest.append({
            "file": filename, "sha256": expected,
            "url": f"https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1m/{filename}",
        })
        with ZipFile(io.BytesIO(data)) as archive, archive.open(archive.namelist()[0]) as raw:
            rows = csv.reader(io.TextIOWrapper(raw, encoding="ascii", newline=""))
            assert next(rows)[:6] == ["open_time", "open", "high", "low", "close", "volume"]
            last = None
            for row in rows:
                t = int(row[0])
                assert last is None or t == last + MINUTE
                assert t not in bars
                last = t
                bars[t] = tuple(map(D, row[1:6]))
    return bars, manifest


def ohlcv(bars, start, hours):
    t = int(start.timestamp()) * 1000
    samples = [bars[t + m * MINUTE] for m in range(hours * 60)]
    return (samples[0][0], max(row[1] for row in samples), min(row[2] for row in samples),
            samples[-1][3], sum((row[4] for row in samples), D(0)))


def signal(bars, day, hour_offset):
    clock_start = day + timedelta(hours=hour_offset)
    ohlc4 = [sum(ohlcv(bars, clock_start - lag * DAY, 24)[:4]) / 4 for lag in (1, 2, 3)]
    return sum(ohlc4) * D(".95") / 3


def display_y(price):
    # Right price axis gridlines at y=412 and y=767 are 36,000 and 21,000.
    return D(412) + (D(36000) - price) * D(355) / D(15000)


def observe(raster, x):
    selected = [(y, raster.getpixel((x, y))) for y in range(461, 645)
                if raster.getpixel((x, y)) in LINE]
    weights = [(y, 255 - rgb[0]) for y, rgb in selected]
    assert weights and all(prev[0] + 1 == n[0] for prev, n in zip(weights, weights[1:]))
    return D(sum(y*w for y, w in weights)) / D(sum(w for _, w in weights))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publisher-png", type=Path, required=True)
    parser.add_argument("--pinned-document", type=Path, required=True)
    parser.add_argument("--round97-report", type=Path, required=True)
    parser.add_argument("--october-zip", type=Path, required=True)
    parser.add_argument("--november-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    cfg = parser.parse_args()
    source = verified(cfg.pinned_document, SOURCE_SHA).decode()
    assert "ma = sma(ohlc4, 3)" in source and 'lo = input(-5.0' in source
    assert "plot(long, offset = 1, color = color.black" in source and "period: 1d" in source
    assert all(f'strategy.entry("{label}", strategy.short, 0,' in source for label in ("Take", "Stop"))
    raster = Image.open(io.BytesIO(verified(cfg.publisher_png, IMAGE_SHA))).convert("RGB")
    assert raster.size == (1748, 1886)
    bars, manifest = read_minutes(cfg.october_zip, cfg.november_zip)

    # November 8 chart tooltip, with the final partial bar rendered through 16:00 UTC.
    image_ohlcv = tuple(map(D, ("35406.5", "35485", "35073", "35231.3", "122465.23")))
    utc = ohlcv(bars, END_LABEL, 16)
    local = ohlcv(bars, END_LABEL - timedelta(hours=8), 24)
    assert utc[:4] == image_ohlcv[:4] and local[:4] != image_ohlcv[:4]

    # Uniform six-pixel daily cadence. The black line ends at x=1608 beside the final candle.
    samples = []
    for lag in range(15, -1, -1):
        day = END_LABEL - lag * DAY
        x = 1608 - lag * 6
        y = observe(raster, x)
        values = {clock: signal(bars, day, offset) for clock, offset in (("UTC", 0), ("UTC+8", -8))}
        predictions = {clock: display_y(price) for clock, price in values.items()}
        samples.append({"day": day.date().isoformat(), "x": x, "observed_y": y, "model_limits_usdt": values,
                        "predicted_y": predictions, "absolute_error_px": {clock: abs(value-y) for clock,value in predictions.items()}})
    errors = {name: [float(row["absolute_error_px"][name]) for row in samples] for name in ("UTC", "UTC+8")}
    metrics = {name: {"mae_px": sum(data)/len(data), "rmse_px": math.sqrt(sum(x*x for x in data)/len(data))}
               for name, data in errors.items()}

    # Crosscheck the two existing one-unit scenarios without rerunning the ledger.
    accepted = json.loads(verified(cfg.round97_report, ROUND97_SHA))
    context = {}
    for clock in ("utc", "utc_plus8"):
        row = accepted["markets"]["BTCUSDT"][f"{clock}|one|True"]
        context[clock] = {key: row[key] for key in ("trades", "realized_gross", "fees", "terminal_fee")}
        context[clock]["terminal_side"] = row["terminal"]["side"]

    assert metrics["UTC"]["rmse_px"] < metrics["UTC+8"]["rmse_px"]
    report = {"clock_fit_pixels":metrics, "samples":samples,
              "publisher_input":{"sha256":IMAGE_SHA,"url":"https://www.fmz.com/upload/asset/d761aeb2d9d27ca74e.png"},
              "pinned_document_sha256":SOURCE_SHA,"round97_report_sha256":ROUND97_SHA,
              "market_inputs":manifest,
              "terminal_tooltip":{"publisher_ohlcv":image_ohlcv,"utc_minute_ohlcv":utc,"utc_plus8_minute_ohlcv":local},
              "previous_one_unit_reversal_diagnostics":context}
    cfg.output.write_text(json.dumps(report,indent=2,default=str,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    print(json.dumps(metrics))
    print("Reconstructed terminal session", utc, local, flush=True)


if __name__ == "__main__":
    main()

