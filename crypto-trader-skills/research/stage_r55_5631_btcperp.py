"""Stage pinned FMZ perpetual source with causal two-hour Binance book and trades."""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal as D
from gzip import GzipFile
from gzip import open as gzip_open
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote
from urllib.request import Request, urlopen
from zipfile import ZipFile

DAY = "2022/01/01"
ZERO = int(datetime(2022, 1, 1, tzinfo=UTC).timestamp())
BEGIN = ZERO + 3600
END = ZERO + 3 * 3600
WARM = BEGIN - 120
MS = 1_000_000
DATA = "https://datasets.tardis.dev/v1/binance-futures"
PUBLIC = "https://data.binance.vision/data/futures/um"
PUBLISHER = "https://www.fmz.com/strategy/394112"


def sha(data):
    return sha256(data).hexdigest()


def download(root, url, name, limit):
    path = root / name
    if path.exists():
        return path.read_bytes()
    with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=90) as r:
        raw = r.read(limit + 1)
        assert (
            r.status == 200
            and 0 < len(raw) <= limit
            and (
                not r.headers.get("Content-Length")
                or len(raw) == int(r.headers["Content-Length"])
            )
        )
    path.write_bytes(raw)
    return raw


def units(raw, power):
    number = D(raw.decode("ascii")) * power
    if power == 100:
        assert number == int(number)
    return int(number)


def market(root, channel):
    url = f"{DATA}/{channel}/{DAY}/BTCUSDT.csv.gz"
    name = f"r55-5631-{channel}.csv.gz"
    raw = download(root, url, name, 180_000_000)
    is_book = channel == "book_snapshot_5"
    observations = []
    sampled = {}
    invalid = 0
    with gzip_open(root / name, "rb") as f:
        head = f.readline().rstrip().split(b",")
        assert head[:4] == [b"exchange", b"symbol", b"timestamp", b"local_timestamp"]
        assert len(head) == (24 if is_book else 8)
        local_prev = 0
        for row in f:
            ex, symbol, venue, local, *body = row.rstrip().split(b",")
            assert (ex, symbol) == (b"binance-futures", b"BTCUSDT")
            venue, local = int(venue), int(local)
            assert local >= local_prev
            local_prev = local
            at = max(venue, local)
            if local >= END * MS:
                break
            if not WARM * MS <= at < END * MS:
                continue
            if is_book:
                bucket = (at + 99999) // 100000
                if bucket not in sampled or sampled[bucket][0] <= at:
                    sampled[bucket] = (at, venue, local, body)
            else:
                trade_id, side, price, qty = body
                assert side in (b"buy", b"sell")
                observations.append(
                    [
                        at,
                        venue,
                        local,
                        trade_id.decode(),
                        int(side == b"buy"),
                        units(price, 100),
                        units(qty, 1000),
                    ]
                )
    if is_book:
        for _, (at, venue, local, levels) in sorted(sampled.items()):
            depth = [
                units(p, 100 if j % 2 == 0 else 1000) if p else 0
                for j, p in enumerate(levels)
            ]
            if min(depth[:12]) <= 0 or depth[0] <= depth[2]:
                invalid += 1
                continue
            observations.append([at, venue, local, depth])
    else:
        assert len({r[3] for r in observations}) == len(observations)
        observations.sort(key=lambda x: (x[0], int(x[3])))
    assert observations[0][0] < BEGIN * MS and observations[-1][0] > END * MS - 15 * MS
    assert len(observations) > 1000
    meta = {
        "url": url,
        "sha256": sha(raw),
        "compressed_bytes": len(raw),
        "scoped_rows": len(observations),
        "invalid_samples_removed": invalid,
    }
    print(channel, meta, flush=True)
    return observations, meta


def funding(root):
    label = "BTCUSDT-fundingRate-2022-01.zip"
    url = PUBLIC + "/monthly/fundingRate/BTCUSDT/" + label
    digest = (
        download(root, url + ".CHECKSUM", label + ".CHECKSUM", 256).decode().split()[0]
    )
    payload = download(root, url, label, 1_000_000)
    assert sha(payload) == digest
    with ZipFile(root / label) as z:
        (member,) = z.namelist()
        rows = z.read(member).decode().splitlines()
    points = [
        int(row.split(",", 1)[0]) for row in rows if row.split(",", 1)[0].isdigit()
    ]
    assert len(points) >= 90
    assert not any(BEGIN * 1000 <= x < END * 1000 for x in points)
    before = max(x for x in points if x < BEGIN * 1000)
    after = min(x for x in points if x >= END * 1000)
    return {
        "url": url,
        "sha256": digest,
        "funding_records_in_scope": 0,
        "prior_funding_ms": before,
        "next_funding_ms": after,
    }


def source(root, catalogue, archive):
    (row,) = (
        r for r in json.loads(catalogue.read_bytes())["disposition"] if r["id"] == 5631
    )
    with ZipFile(archive) as z:
        raw = z.read("strategies-" + unquote(row["source"].split("/blob/", 1)[1]))
    assert sha(raw) == row["pinned_document_sha256"]
    (js,) = re.findall(
        r"(?ms)^> Source \(javascript\)\s*^\x60{3} javascript[^\n]*\n(.*?)^\x60{3}",
        raw.decode(),
    )
    assert "start: 2021-12-09 00:00:00" in js and "end: 2022-12-15 00:00:00" in js
    page = download(root, PUBLISHER, "publisher-5631.html", 2_000_000)
    finder = re.search(r'\[\[([\\]+")stopProfit', page.decode())
    serialized = page.decode()[finder.start() : finder.start() + 12000].replace(
        finder[1], '"'
    )
    fields = json.JSONDecoder().raw_decode(serialized)[0]
    args = {q[0]: q[3] for q in fields}
    assert args == {
        "stopProfit": 15,
        "stopLoss": 30,
        "slidePrice": 2,
        "amount": 0.01,
        "pricePrecision": 1,
        "amountPrecision": 2,
        "isReset": False,
        "ct": "swap",
    }, args
    return {
        "source": js,
        "source_sha256": sha(js.encode()),
        "archive_sha256": sha(raw),
        "publisher_sha256": sha(page),
        "publisher_url": PUBLISHER,
        "archive_url": row["source"],
        "arguments": args,
    }


def main(root, catalogue, archive, target):
    doc = source(root, catalogue, archive)
    with ThreadPoolExecutor(max_workers=3) as p:
        tasks = [p.submit(market, root, c) for c in ("book_snapshot_5", "trades")]
        future = p.submit(funding, root)
        (book, book_info), (tape, tape_info) = [f.result() for f in tasks]
        payments = future.result()
    payload = {
        **doc,
        "book": book,
        "tape": tape,
        "begin": BEGIN * MS,
        "end": END * MS,
        "market_archives": {
            "book": book_info,
            "trades": tape_info,
            "funding": payments,
        },
    }
    with (
        target.open("wb") as out,
        GzipFile(filename="", fileobj=out, mode="wb", mtime=0) as zipped,
    ):
        zipped.write(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()
        )
    print("archive input SHA", sha(target.read_bytes()), flush=True)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
