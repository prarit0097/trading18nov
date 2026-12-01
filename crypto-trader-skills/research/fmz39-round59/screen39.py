"""Audit the original triangle threshold on preregistered captured spot quotes."""

import gzip
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import file_digest, sha256
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent
SHARED = ROOT.parent.parent / "round57" / "fmz30"
DATES = ("2019-12-01", "2020-04-01", "2021-09-01", "2022-06-01")
DIRECT = (("huobi", "ETHBTC"), ("bitfinex", "ETHBTC"), ("okex", "ETH-BTC"), ("binance", "ETHBTC"))
SYNTHETIC = (
    (("binance", "ETHUSDT"), ("binance", "BTCUSDT")),
    (("huobi", "ETHUSDT"), ("huobi", "BTCUSDT")),
)
QUOTE_URL = "https://datasets.tardis.dev/v1/{venue}/quotes/{day}/{symbol}.csv.gz"
PRECISION = 8
SCALE = 10 ** PRECISION
THRESHOLD = 7 * 10 ** (PRECISION - 4)


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def source():
    doc = (ROOT / "39.md").read_bytes()
    html = (ROOT / "author.html").read_bytes()
    js = doc.decode().split("\x60\x60\x60 javascript\n", 1)[1].split("\n\x60\x60\x60", 1)[0]
    assert sha256(doc).hexdigest() == "256e03f1cbd2f4338bda518c9ce5a1c43dab2a5f60d4852b5dca21261d277c3f"
    page = html.decode()
    next_marker = ".streamController.enqueue("
    envelope, _ = json.JSONDecoder().raw_decode(page.split(next_marker, 1)[1])
    bodies = [x for x in json.loads(envelope) if isinstance(x, str) and "var hedgeDiff" in x]
    assert bodies == [js]
    for phrase in ("var hedgeDiff = 0.0007", "var hedgeAmount = 0.1", "var marketSlideRate = 1", "Sleep(500)"):
        assert phrase in js
    return {"md_sha256": sha256(doc).hexdigest(), "html_sha256": sha256(html).hexdigest(),
            "js_sha256": sha256(js.encode()).hexdigest(), "url": "https://www.fmz.com/strategy/144257"}


def fetch(spec):
    day, venue, symbol = spec
    url = QUOTE_URL.format(venue=venue, day=day.replace("-", "/"), symbol=symbol)
    file = ROOT / f"{day}-{venue}-{symbol}-quotes.csv.gz"
    if day == "2021-09-01" and symbol == "BTCUSDT" and venue in ("binance", "huobi"):
        file = SHARED / f"{venue}-quotes.csv.gz"
    if file.is_file():
        return file, 200, url
    partial = file.with_suffix(".part")
    try:
        with urlopen(Request(url, headers={"User-Agent": "crypto-market-research/1.0"}), timeout=40) as response, partial.open("wb") as out:
            for blob in iter(lambda: response.read(1 << 20), b""):
                out.write(blob)
        with gzip.open(partial, "rb") as zipped:
            assert zipped.readline().startswith(b"exchange,symbol,")
        partial.replace(file)
    except HTTPError as error:
        return None, error.code, url
    except (URLError, OSError) as error:
        return None, str(error), url
    return file, 200, url


def price_atoms(raw):
    whole, dot, frac = raw.partition(b".")
    if (not frac or frac.isdigit()) and whole.isdigit() and len(frac) <= PRECISION:
        return int(whole) * SCALE + (int(frac.ljust(PRECISION, b"0")) if dot else 0)
    price = Decimal(raw.decode("ascii")) * SCALE
    assert price == price.to_integral_value(), raw
    return int(price)


def snapshots(item):
    spec, result = item
    path, status, url = result
    if path is None:
        return spec, None, {"status": status, "url": url}
    day, venue, symbol = spec
    start = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()) * 1_000_000
    step, end = 500_000, start + 86_400_000_000
    tick, previous, active, samples = start, 0, None, []
    seen, unpriced, crossed, remote_ahead, blank = 0, 0, 0, 0, 0
    native_symbol = {("ftx", "ETH-BTC"): "ETH/BTC"}.get((venue, symbol), symbol)
    venue_id, symbol_id = venue.encode(), native_symbol.encode()
    with gzip.open(path, "rb") as stream:
        header = stream.readline().strip().split(b",")
        assert header == [b"exchange", b"symbol", b"timestamp", b"local_timestamp",
                          b"ask_amount", b"ask_price", b"bid_price", b"bid_amount"], (path, header)
        for row in stream:
            line = row.strip()
            if not line:
                blank += 1
                continue
            ins, sym, exchange, received, aq, ap, bp, bq = line.split(b",")
            assert (ins, sym) == (venue_id, symbol_id)
            received, exchange = int(received), int(exchange)
            assert previous <= received
            while tick < min(received, end):
                samples.append(active)
                tick += step
            previous = received
            seen += 1
            remote_ahead += int(exchange > received)
            if not (ap and bp):
                active = None
                unpriced += 1
                continue
            ask, bid = price_atoms(ap), price_atoms(bp)
            if not (0 < bid <= ask):
                active = None
                crossed += 1
                continue
            active = (received, exchange, bid, ask, bq.decode("ascii"), aq.decode("ascii"))
        while tick < end:
            samples.append(active)
            tick += step
    assert len(samples) == 172800
    return spec, samples if seen else None, {
        "status": status, "url": url, "native_symbol": native_symbol, "sha256": digest(path), "bytes": path.stat().st_size,
        "rows": seen, "quote_neither_or_single_sided": unpriced, "crossed_or_zero_bbo": crossed,
        "exchange_clock_ahead_rows": remote_ahead, "blank_nonrecord_lines": blank,
    }


def scan(day, venue_a, venue_b, venue_c, feeds):
    start = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()) * 1_000_000
    choices = [feeds[(day, *pair)] for pair in (venue_a, venue_b, venue_c)]
    route = list(map(list, (venue_a, venue_b, venue_c)))
    if any(q is None for q in choices):
        return {"day": day, "legs": route, "status": "market archive missing"}
    evidence = {"day": day, "legs": route, "status": "scanned", "usable_polls": 0,
                "gaps": [None, None], "threshold_polls": [0, 0], "fresh_threshold_polls_1s": [0, 0],
                "fresh_threshold_polls_2s": [0, 0], "fresh_threshold_polls_5s": [0, 0],
                "fresh_threshold_polls_10s": [0, 0], "sample_witnesses": []}
    for i, (a, b, c) in enumerate(zip(*choices, strict=True)):
        if not (a and b and c):
            continue
        evidence["usable_polls"] += 1
        clock = start + 500000 * i
        ages = [clock - r[0] for r in (a, b, c)]
        assert min(ages) >= 0
        numerator = [(a[2] * c[2] - b[3] * SCALE), (b[2] * SCALE - a[3] * c[3])]
        denominator = (c[2], c[3])
        for direction, (num, den) in enumerate(zip(numerator, denominator, strict=True)):
            high = evidence["gaps"][direction]
            if high is None or num * high["denominator"] > den * high["numerator"]:
                evidence["gaps"][direction] = {"numerator": num, "denominator": den,
                    "difference_btc_per_eth": round(num / den / SCALE, 12), "receipt_time_us": clock, "ages_us": ages}
            if num <= THRESHOLD * den:
                continue
            evidence["threshold_polls"][direction] += 1
            for freshness in (1, 2, 5, 10):
                if max(ages) <= freshness * 1_000_000:
                    evidence[f"fresh_threshold_polls_{freshness}s"][direction] += 1
            if len(evidence["sample_witnesses"]) < 24:
                evidence["sample_witnesses"].append({"poll": i, "direction": direction, "receipt_time_us": clock,
                    "ages_us": ages, "difference_btc_per_eth": round(num / den / SCALE, 12),
                    "bid_ask_atoms_a_b_c": [list(r[2:4]) for r in (a, b, c)],
                    "bid_ask_size_raw_a_b_c": [list(r[4:6]) for r in (a, b, c)]})
    return evidence


def main():
    proof = source()
    all_pairs = tuple(dict.fromkeys(DIRECT + tuple(pair for syn in SYNTHETIC for pair in syn)))
    manifest, per_day = {}, []
    with ThreadPoolExecutor(max_workers=6) as workers:
        for day in DATES:
            specs = [(day, *pair) for pair in all_pairs]
            fetched = list(workers.map(fetch, specs))
            feeds = {}
            for spec, series, metadata in workers.map(snapshots, zip(specs, fetched, strict=True)):
                manifest["/".join(spec)] = metadata
                feeds[spec] = series
            tests = [scan(day, a, b, c, feeds) for a in DIRECT for b, c in SYNTHETIC if a[0] != b[0]]
            per_day.extend(tests)
            print(day, [(t["legs"], t.get("threshold_polls"), t.get("fresh_threshold_polls_1s")) for t in tests], flush=True)
            output = {"source": proof, "preselected_dates": DATES, "quote_inputs": manifest, "routes": per_day,
                      "method": "Public spot BBO arrival timestamps, aligned 500ms UTC polls, unchanged BTC/ETH threshold. No fills hypothesized from BBO alone."}
            (ROOT / "quote-screen.json").write_text(json.dumps(output, indent=2) + "\n", encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
