"""Stage complete historical ETH/USD depth for both exchanges named by FMZ #5479."""

import csv
import io
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from gzip import GzipFile
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote
from urllib.request import Request, urlopen
from zipfile import ZipFile

DATA = "https://datasets.tardis.dev/v1"
CASES = {"bitfinex": "ETHUSD", "okcoin": "ETH-USD"}
DATE = "2019/12/01"
MIDNIGHT = int(datetime(2019, 12, 1, tzinfo=UTC).timestamp()) * 1_000_000
START, END = MIDNIGHT + 300_000_000, MIDNIGHT + 86_400_000_000


def fetch(root, venue, symbol):
    url = f"{DATA}/{venue}/book_snapshot_5/{DATE}/{symbol}.csv.gz"
    with urlopen(
        Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60
    ) as response:
        assert response.status == 200
        raw = response.read(60_000_000)
        assert len(raw) == int(response.headers["Content-Length"])
    rows, previous, equal_rows = [], 0, 0
    with GzipFile(fileobj=io.BytesIO(raw)) as unzipped:
        csv_reader = csv.reader(io.TextIOWrapper(unzipped, encoding="utf-8"))
        columns = next(csv_reader)
        assert (
            columns[:4] == ["exchange", "symbol", "timestamp", "local_timestamp"]
            and len(columns) == 24
        )
        for exchange, instrument, venue_time, local_time, *levels in csv_reader:
            assert (exchange, instrument) == (venue, symbol)
            venue_time, local_time = map(int, (venue_time, local_time))
            received = max(venue_time, local_time)
            assert received >= previous, (venue, received, previous)
            previous = received
            if not MIDNIGHT <= received < END:
                continue
            converted = [float(x) if x else 0 for x in levels]
            assert len(converted) == 20 and min(converted[:8]) > 0
            assert converted[0] > converted[2], (venue, received, converted[:4])
            if rows and received == rows[-1][0]:
                rows[-1] = [received, venue_time, local_time, converted]
                equal_rows += 1
            else:
                rows.append([received, venue_time, local_time, converted])
    (root / f"{venue}-2019-12-01-eth-depth-raw.csv.gz").write_bytes(raw)
    meta = json.loads((root / f"tardis-{venue}-metadata.json").read_bytes())
    (match,) = [x for x in meta["datasets"]["symbols"] if x["id"] == symbol]
    assert match["type"] == "spot" and "book_snapshot_5" in match["dataTypes"]
    summary = {
        "url": url,
        "sha256": sha256(raw).hexdigest(),
        "bytes": len(raw),
        "rows": len(rows),
        "same_timestamp_rows": equal_rows,
        "first_us": rows[0][0],
        "last_us": rows[-1][0],
        "instrument_metadata": match,
    }
    print(venue, summary, flush=True)
    assert rows[0][0] < START and rows[-1][0] > END - 180_000_000
    return venue, rows, summary


def main(root, manifest, archive, out):
    (row,) = (
        r for r in json.loads(manifest.read_bytes())["disposition"] if r["id"] == 5479
    )
    with ZipFile(archive) as z:
        raw = z.read("strategies-" + unquote(row["source"].split("/blob/", 1)[1]))
    assert sha256(raw).hexdigest() == row["pinned_document_sha256"]
    (source,) = re.findall(
        r"(?ms)^> Source \(javascript\)\s*^\x60{3} javascript[^\n]*\n(.*?)^\x60{3}",
        raw.decode(),
    )
    option = re.search(r"(?m)^exchanges: (.+)$", source)[1]
    assert json.loads(option) == [
        {"eid": "Bitfinex", "currency": "ETH", "balance": 5000, "stocks": 10},
        {"eid": "OKCoin_EN", "currency": "ETH", "balance": 5000, "stocks": 10},
    ]
    html = (root / "publisher-5479.html").read_bytes()
    escaped = re.search(rb'\[\[([\\]+")minRate', html)
    fields = json.loads(
        html[escaped.start() : html.index(b"]]", escaped.start()) + 2].replace(
            escaped[1], b'"'
        )
    )
    assert fields[0][0] == "minRate" and fields[0][3] == 1.02
    with ThreadPoolExecutor(max_workers=2) as pool:
        books = {
            name: {"book": book, "summary": summary}
            for name, book, summary in pool.map(
                lambda p: fetch(root, *p), CASES.items()
            )
        }
    report = {
        "id": 5479,
        "source": source,
        "source_sha256": sha256(source.encode()).hexdigest(),
        "pinned_url": row["source"],
        "pinned_document_sha256": row["pinned_document_sha256"],
        "publisher_url": "https://www.fmz.com/strategy/115574",
        "publisher_sha256": sha256(html).hexdigest(),
        "saved_settings": json.loads(option),
        "params": {"minRate": fields[0][3]},
        "start": START,
        "end": END,
        "markets": [{"id": name, **book} for name, book in books.items()],
    }
    with GzipFile(filename="", mode="wb", fileobj=out.open("wb"), mtime=0) as zipped:
        zipped.write(
            json.dumps(report, ensure_ascii=False, separators=(",", ":")).encode()
        )
    print("staged hash", sha256(out.read_bytes()).hexdigest(), flush=True)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
