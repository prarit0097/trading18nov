"""Stage public recorded ETH/BTC linear-perpetual bid and ask diagnostics."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import file_digest, sha256
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import gzip
import json

ROOT = Path(__file__).parent
DATES = ("2023-12-01", "2024-01-01", "2024-07-01")
MARKETS = {coin: (("okex-swap", f"{coin}-USDT-SWAP"), ("binance-futures", f"{coin}USDT")) for coin in ("ETH", "BTC")}
HUNDRED = 100
STEP = 700_000
DAY_US = 86400_000_000
URL = "https://datasets.tardis.dev/v1/{venue}/{kind}/{day}/{symbol}.csv.gz"


def digest(f):
    with f.open("rb") as src:
        return file_digest(src, "sha256").hexdigest()


def source():
    markdown = (ROOT / "4406.md").read_bytes()
    assert sha256(markdown).hexdigest() == "1923b579c0e923d6514ff8ff994ab285e6e60bcaa1e45c981f90f76d5bd174bd"
    html = (ROOT / "author.html").read_bytes()
    package = html.decode().split(".streamController.enqueue(", 1)[1]
    payload, _ = json.JSONDecoder().raw_decode(package)
    values = json.loads(payload)
    js = markdown.decode().split("\x60\x60\x60 javascript\n", 1)[1].split("\n\x60\x60\x60", 1)[0]
    assert [x for x in values if isinstance(x, str) and x.startswith("//") and "ice_amount" in x] == [js]
    params = json.loads(next(x for x in values if isinstance(x,str) and x.startswith('[["Direction",')))
    values = {field[0]: field[3] for field in params}
    assert values["Direction"].startswith("$$$__list__$$$")
    values["Direction"] = 0
    assert values == {
        "Direction": 0, "Amount": 100, "Ice_amount": 1, "Open_diff": 10,
        "Close_diff": 2, "Amount_N": 0, "Price_N": 2, "Multiplier": 10,
    }
    return js, {"md_sha256": sha256(markdown).hexdigest(), "html_sha256": sha256(html).hexdigest(),
                "js_sha256": sha256(js.encode()).hexdigest(), "defaults": values,
                "url": "https://www.fmz.com/strategy/437254"}


def fetch(spec):
    day, venue, symbol, kind = spec
    file = ROOT / f"{day}-{venue}-{symbol}-{kind}.csv.gz"
    url = URL.format(venue=venue, day=day.replace("-", "/"), symbol=symbol, kind=kind)
    if not file.is_file():
        partial = file.with_suffix(".part")
        try:
            with urlopen(Request(url, headers={"User-Agent": "historical-quote-research/1.0"}), timeout=60) as response, partial.open("wb") as dest:
                for chunk in iter(lambda: response.read(1<<20), b""):
                    dest.write(chunk)
            with gzip.open(partial, "rb") as sample:
                assert sample.readline().startswith(b"exchange,symbol,")
            partial.replace(file)
        except HTTPError as error:
            return spec, None, {"status": error.code, "url": url}
        except (URLError, OSError) as error:
            return spec, None, {"status": str(error), "url": url}
    return spec, file, {"status": 200, "url": url, "sha256": digest(file), "bytes": file.stat().st_size, "filename": file.name}


def price(value):
    q = Decimal(value.decode("ascii")) * HUNDRED
    assert q == q.to_integral_value(), value
    return int(q)


def stage(item):
    spec, file, meta = item
    day, venue, symbol, kind = spec
    assert kind == "quotes"
    if file is None:
        return spec, None, meta
    start = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()) * 1_000_000
    end = start + DAY_US
    venues = venue.encode(), symbol.encode()
    times, q, records, prior = start, None, [], 0
    counters = Counter()
    with gzip.open(file, "rb") as input_:
        assert input_.readline().strip().split(b",") == [
            b"exchange", b"symbol", b"timestamp", b"local_timestamp",
            b"ask_amount", b"ask_price", b"bid_price", b"bid_amount",
        ]
        for line in input_:
            line = line.strip()
            if not line:
                counters["blank"] += 1
                continue
            x, sym, exch, local, aq, ap, bp, bq = line.split(b",")
            assert (x, sym) == venues
            recv = int(local)
            assert prior <= recv
            while times < min(recv, end):
                records.append(q)
                times += STEP
            counters["rows"] += 1
            counters["remote_clock_ahead"] += int(int(exch) > recv)
            prior = recv
            if ap and bp:
                bid, ask = price(bp), price(ap)
                if 0 < bid <= ask:
                    q = recv, bid, ask, bq.decode("ascii"), aq.decode("ascii")
                    continue
            counters["missing_or_crossed"] += 1
            q = None
        while times < end:
            records.append(q)
            times += STEP
    assert len(records) == (DAY_US + STEP - 1) // STEP
    return spec, records if counters["rows"] else None, {**meta, **counters}


def compare(day, coin, series):
    left, right = MARKETS[coin]
    a, b = [series[(day, *m, "quotes")] for m in (left, right)]
    if a is None or b is None:
        return {"status": "missing data"}
    start = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()) * 1_000_000
    answer = {"status": "scanned", "counts": Counter(), "witnesses": {}}
    for i, (okx, bn) in enumerate(zip(a, b, strict=True)):
        if not (okx and bn):
            continue
        cut = start + i*STEP
        age = [cut - q[0] for q in (okx,bn)]
        assert min(age) >= 0
        answer["counts"]["common_poll"] += 1
        opening = (okx[1] - bn[2]) > 1000
        apparent_close = (okx[2] - bn[1]) < 200
        mode = "author_open" if opening else ("author_else" if apparent_close else "no_intent")
        answer["counts"][mode] += 1
        if max(age) <= 500_000:
            answer["counts"][mode + "_both_fresh_500ms"] += 1
        if mode != "no_intent" and mode not in answer["witnesses"] and max(age) <= 500_000:
            answer["witnesses"][mode] = {"tick": i, "time_us": cut, "quote_age_us": age,
                                          "okx": okx, "binance": bn}
    return answer


def main():
    _, checked = source()
    snapshots, probes = {}, {}
    with ThreadPoolExecutor(max_workers=4) as workers:
        for day in DATES:
            requests = [(day, *market, "quotes") for spot in MARKETS.values() for market in spot]
            downloads = list(workers.map(fetch, requests))
            tape = {}
            for spec, rows, meta in workers.map(stage, downloads):
                tape[spec] = rows
                snapshots["/".join(spec)] = meta
            for coin in MARKETS:
                probes[day + "/" + coin] = compare(day, coin, tape)
            artifact = {"source": checked, "markets": MARKETS, "captured_quotes": snapshots, "scenarios": probes}
            (ROOT / "screen4406.json").write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf8", newline="\n")
            print(day, *(probes[day + "/" + c]["counts"] for c in MARKETS), flush=True)

if __name__ == "__main__":
    main()
