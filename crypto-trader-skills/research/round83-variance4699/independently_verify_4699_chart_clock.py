from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime
from decimal import Decimal
import io
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image


OUT = "fmz-native-round83-4699-publisher-clock-evidence.json"
HOUR = 3_600_000


def components(points):
    out = []
    while points:
        rest = [points.pop()]
        seen = []
        while rest:
            x, y = rest.pop()
            seen.append((x, y))
            neighbors = {(x-1, y), (x+1, y), (x, y-1), (x, y+1)} & points
            points.difference_update(neighbors)
            rest.extend(neighbors)
        out.append(seen)
    return out


def check_image(path):
    image = Image.open(path).convert("RGB")
    canvas = image.load()
    found = {}
    for kind, signal in (("long", (57, 96, 248)), ("close", (194, 41, 243))):
        points = {(x, y) for y in range(395, 844) for x in range(50, 1615) if canvas[x, y] == signal}
        column_pairs = []
        for component in components(points):
            columns = {}
            for x, _ in component:
                columns[x] = columns.get(x, 0) + 1
            peaks = sorted(x for x, n in columns.items() if n >= 8)
            if peaks:
                assert len(peaks) == 2 and peaks[0] + 1 == peaks[1]
                column_pairs.append(peaks)
        found[kind] = sorted(column_pairs)
        assert len(found[kind]) == 5
    return found


def verify(folder):
    j = json.loads((folder / OUT).read_bytes())
    assert j["strategy_id"] == 4699 and j["results"] == []
    e = j["publisher_terminal_and_arrows_unscored"]
    assert e["display_offset_hours_for_matched_candle"] == 8
    by_kind = check_image(folder / "fmz-author.png")
    market = {}
    with ZipFile(folder / "BTCUSDT-1h-2023-10.zip") as z, z.open(z.namelist()[0]) as raw:
        for row in csv.DictReader(io.TextIOWrapper(raw)):
            market[int(row["open_time"])] = [Decimal(row[x]) for x in ("open", "high", "low", "close", "volume")]
    separated = {"long": [], "close": []}
    for arrow in e["raster_long_and_close_arrows"]:
        separated[arrow["kind"]].append(arrow["pixel_columns"])
        pixel_center_doubled = sum(arrow["pixel_columns"])
        offset, remainder = divmod(pixel_center_doubled - 1575, 12)
        assert remainder == 0
        anchor = int(datetime(2023, 10, 23, 22, tzinfo=UTC).timestamp() * 1000)
        time = anchor + offset * HOUR
        assert time == arrow["utc_ms"]
        assert arrow["candle"]["utc"] == datetime.fromtimestamp(time / 1000, UTC).isoformat()
        assert market[time] == [Decimal(arrow["candle"][x]) for x in ("open", "high", "low", "close", "volume_base")]
    assert separated == by_kind
    sum_p = e["summary"]
    residual = Decimal(sum_p["estimated_return_usdt"]) + Decimal(sum_p["commission_usdt"]) - Decimal(sum_p["closeout_usdt"])
    assert str(residual) == sum_p["estimated_minus_closeout_plus_commission"] == "-4.149449416999"
    for control in j["prior_native_diagnostics"]["scopes"].values():
        assert control["terminal_prior_simulator_size"] > 0
        assert control["exact_matching_raster_hours"] < 10
    print("Independent connected components and alternate candle anchor verified all ten chart arrows and summary arithmetic.")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    verify(a.parse_args().folder)
