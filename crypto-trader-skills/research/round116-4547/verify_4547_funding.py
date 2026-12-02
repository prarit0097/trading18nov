from argparse import ArgumentParser
from calendar import timegm
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import csv
import json
import zipfile

SYMBOLS = ("AXSUSDT", "SUSHIUSDT", "KSMUSDT", "ENSUSDT", "PEOPLEUSDT")
DAY = 1654041600000
MINUTE = 60000
ROWS = [(symbol, minute) for symbol, minute in
        (("AXSUSDT", 480), ("AXSUSDT", 960), ("PEOPLEUSDT", 960))]
API = "https://fapi.binance.com/fapi/v1/fundingRate"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def archive_rows(directory, symbol, kind, manifest):
    path = directory / symbol / (kind + "-file.body")
    receipt = manifest[symbol, kind]
    assert digest(path) == receipt["sha256"]
    checksum = (directory / symbol / (kind + "-checksum.body")).read_text()
    assert checksum.split()[0] == receipt["sha256"]
    with zipfile.ZipFile(path) as archive, archive.open(receipt["archive_member"]) as file:
        parsed = list(csv.reader(line.decode("utf-8") for line in file))
    if kind == "funding":
        assert parsed.pop(0) == ["calc_time", "funding_interval_hours", "last_funding_rate"]
    assert len(parsed) == receipt["row_count"]
    return parsed


def read_stream(path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        timestamp, encoded = line.split(" ", 1)
        second, fraction = timestamp.removesuffix("Z").split(".")
        receiver_ns = timegm(datetime.fromisoformat(second).utctimetuple()) * 10**9
        receiver_ns += int(fraction.ljust(9, "0"))
        parsed = json.loads(encoded)
        data = parsed["data"]
        assert data["e"] == "markPriceUpdate" and parsed["stream"].endswith("@markPrice@1s")
        assert data["E"] * 1_000_000 <= receiver_ns
        rows.append((receiver_ns, timestamp, data))
    assert len(rows) == 120
    assert sorted(rows) == rows
    return rows


def render_event(row):
    _, receipt_utc, data = row
    return {"event_ms": data["E"], "received_utc": receipt_utc, "mark_price": data["p"],
            "stream_funding_rate": data["r"], "stream_funding_target_ms": data["T"]}


parser = ArgumentParser()
parser.add_argument("--issuer", type=Path, required=True)
parser.add_argument("--captures", type=Path, required=True)
parser.add_argument("--selector", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
archive_manifest = {(r["symbol"], r["kind"]): r for r in
                    json.loads((args.issuer / "binance-session-receipts.json").read_text())}
stream_manifest = {(r["symbol"], r["offset"] + 1): r for r in
                   json.loads((args.captures / "tardis-mark-manifest.json").read_text())}
winner_by_time = {r["decision_ms"]: r["symbol"] for r in json.loads(args.selector.read_text())}

receipts, rates, proxies = [], {}, []
for symbol in SYMBOLS:
    path = args.captures / ("fundingRate-" + symbol + ".json")
    rows = json.loads(path.read_text())
    assert len(rows) == 3
    frozen_rates = {int(ts): (int(hours), rate)
                    for ts, hours, rate in archive_rows(args.issuer, symbol, "funding", archive_manifest)}
    expected_clock_ms = [DAY, DAY + 480 * MINUTE + 11, DAY + 960 * MINUTE]
    assert [row["fundingTime"] for row in rows] == expected_clock_ms
    for row in rows:
        assert row["symbol"] == symbol and row["rateType"] == "Regular" and row["markPrice"] == ""
        assert frozen_rates[row["fundingTime"]] == (8, row["fundingRate"])
        rates[symbol, row["fundingTime"] // MINUTE] = row
    receipts.append({"symbol": symbol, "file": path.name, "sha256": digest(path),
                     "url": f"{API}?symbol={symbol}&startTime={DAY}&endTime={DAY + 1440 * MINUTE - 1}&limit=10",
                     "funding_archive": archive_manifest[symbol, "funding"], "native_api_rows": rows})

for symbol, minute in ROWS:
    nominal = DAY + minute * MINUTE
    rate = rates[symbol, nominal // MINUTE]
    clock = rate["fundingTime"]
    symbol_rows = {int(r[0]): r for r in archive_rows(args.issuer, symbol, "mark", archive_manifest)}
    candle = symbol_rows[nominal]
    source = stream_manifest[symbol, minute]
    path = args.captures / source["file"]
    assert digest(path) == source["sha256"]
    stream = read_stream(path)
    assert all(row[2]["s"] == symbol for row in stream)
    exact, = [row for row in stream if row[2]["E"] == nominal]
    earlier = max(row for row in stream if row[0] <= clock * 1_000_000)
    assert exact[2]["p"] == candle[1]
    assert exact[2]["r"] == rate["fundingRate"]
    assert exact[0] > clock * 1_000_000
    sign = -Decimal(rate["fundingRate"])
    proxies.append({
        "symbol": symbol, "nominal_ms": nominal,
        "funding_time_ms": clock, "signed_rate": rate["fundingRate"], "internal_charge_mark": None,
        "mark_event_at_nominal_clock": render_event(exact),
        "latest_mark_received_by_funding_clock": render_event(earlier),
        "issuer_minute_mark_ohlc": dict(zip(("open", "high", "low", "close"), candle[1:5])),
        "public_mark_model_cash_usdt_for_one_long": str(sign * Decimal(exact[2]["p"])),
        "causal_received_mark_sensitivity_usdt_for_one_long": str(sign * Decimal(earlier[2]["p"])),
        "winner_at_adjacent_selector_times": {str(delta): winner_by_time[nominal + 500 + delta * MINUTE]
                                               for delta in (-15, 0, 15)},
        "tardis_receipt": source, "mark_archive_receipt": archive_manifest[symbol, "mark"],
    })

report = {
    "id": 4547,
    "date": "2022-06-01",
    "scope": "Funding inputs for scenario replay. A public mark proxy does not establish the internal mark at actual account settlement. Selector winners do not establish held positions. Apply signed funding only to quantities proven held at the applicable clock. If there is a position change near the clock, seek attributable settlement evidence or label the funding modeled and conditional.",
    "long_cash_formula": "-signed_funding_rate * mark * absolute_held_base_quantity; short cash has the opposite sign.",
    "pricing_docs": [
        "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History",
        "https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/Mark-Price-Stream",
        "https://www.binance.com/en-AE/support/faq/detail/360033525031",
        "https://docs.tardis.dev/historical-data-details/binance-futures"
    ],
    "venue_rule": "Binance describes possible divergence between the charging mark and the public pushed mark. Current documentation also warns account funding processing can take up to a minute. Current guidance is not a timestamp for the particular historical account.",
    "selector_sha256": digest(args.selector),
    "issuer_manifest_sha256": digest(args.issuer / "binance-session-receipts.json"),
    "tardis_manifest_sha256": digest(args.captures / "tardis-mark-manifest.json"),
    "signed_rate_receipts": receipts,
    "held_clock_mark_proxies": proxies
}
args.output.write_bytes((json.dumps(report, indent=2) + "\n").encode("utf-8"))
print(args.output.name, digest(args.output))
