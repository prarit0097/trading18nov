"""Stage Huobi BTC/USDT books, signed trades and exact pinned legacy grid source."""

import io
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from gzip import GzipFile
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote
from urllib.request import Request, urlopen
from zipfile import ZipFile

DAY = "2021/09/01"
ZERO = int(datetime(2021, 9, 1, tzinfo=UTC).timestamp())
STOP = ZERO + 86400
WARMUP = ZERO + 300


def sha(data):
    return sha256(data).hexdigest()


def fixed(raw, digits):
    if b"e" in raw.lower():
        value = Decimal(raw.decode()) * 10**digits
        assert digits == 8 or value == int(value)
        return int(value)
    before, _, after = raw.partition(b".")
    assert digits == 8 or not after[digits:].strip(b"0"), (raw, digits)
    return int(before) * 10**digits + int(after[:digits].ljust(digits, b"0"))


def download(task):
    root, channel = task
    url = f"https://datasets.tardis.dev/v1/huobi/{channel}/{DAY}/BTCUSDT.csv.gz"
    cache = root / f"r54-5195-huobi-{channel}.csv.gz"
    if cache.exists():
        content = cache.read_bytes()
    else:
        with urlopen(
            Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=100
        ) as stream:
            assert stream.status == 200
            content = stream.read(190_000_001)
            assert 0 < len(content) <= 190_000_000 and int(
                stream.headers["Content-Length"]
            ) == len(content)
        cache.write_bytes(content)
    level2 = channel == "book_snapshot_25"
    quotes = {}
    tape = []
    n = 0
    counter = 0
    previous = 0
    with GzipFile(fileobj=io.BytesIO(content)) as unzip:
        header = unzip.readline().strip().split(b",")
        assert header[:4] == [b"exchange", b"symbol", b"timestamp", b"local_timestamp"]
        assert len(header) == (104 if level2 else 8)
        for row in unzip:
            cols = row.rstrip().split(b",")
            assert cols[:2] == [b"huobi", b"BTCUSDT"]
            venue, local = map(int, cols[2:4])
            assert local >= previous
            previous = local
            observed = max(venue, local)
            n += 1
            if not ZERO * 1_000_000 <= observed < STOP * 1_000_000:
                continue
            if level2:
                eligible = (observed + 999999) // 1000000
                if eligible >= STOP:
                    continue
                if eligible not in quotes or quotes[eligible][0] <= observed:
                    quotes[eligible] = (observed, venue, local, cols[4:])
            else:
                trade_id, side, price, amount = cols[4:]
                assert side in (b"buy", b"sell")
                counter += 1
                tape.append(
                    [
                        observed,
                        venue,
                        local,
                        trade_id.decode(),
                        int(side == b"buy"),
                        fixed(price, 2),
                        fixed(amount, 8),
                    ]
                )
    dropped = 0
    if level2:
        items = []
        for second, (receive, venue, local, values) in sorted(quotes.items()):
            depth = [
                fixed(v, 2 if j % 2 == 0 else 8) if v else 0
                for j, v in enumerate(values)
            ]
            if min(depth[:4]) <= 0 or depth[0] <= depth[2]:
                dropped += 1
                continue
            items.append([second, receive, venue, local, depth])
        assert items[0][0] < WARMUP and items[-1][0] >= STOP - 10
    else:
        assert len({r[3] for r in tape}) == len(tape)
        items = sorted(tape, key=lambda r: (r[0], int(r[3])))
    summary = {
        "url": url,
        "sha256": sha(content),
        "bytes": len(content),
        "raw_rows": n,
        "rows": len(items),
        "invalid_sampled_rows": dropped,
    }
    print(channel, summary, flush=True)
    return items, summary


def stage(root, manifest, archive, out):
    (row,) = (
        entry
        for entry in json.loads(manifest.read_bytes())["disposition"]
        if entry["id"] == 5195
    )
    with ZipFile(archive) as zipped:
        raw = zipped.read("strategies-" + unquote(row["source"].split("/blob/", 1)[1]))
    assert sha(raw) == row["pinned_document_sha256"]
    (source,) = re.findall(
        r"(?ms)^> Source \(javascript\)\s*^\x60{3} javascript[^\n]*\n(.*?)^\x60{3}",
        raw.decode(),
    )
    mirror = root / "annotated-5195.capture"
    html = mirror.read_text(encoding="utf-8")
    args = {}
    for m in re.finditer(
        r"window\.__reactRouterContext\.streamController\.enqueue\((.*?)\);</script>",
        html,
    ):
        values = json.loads(json.loads(m[1]))
        for field in values:
            if isinstance(field, str) and field.startswith('[["OpType"'):
                for k, _, _, value, *_ in json.loads(field):
                    if k.startswith("$$$__cmd__$$$"):
                        continue
                    args[k.split("@")[0]] = (
                        0
                        if isinstance(value, str) and value.startswith("$$$__list__$$$")
                        else value
                    )
    assert len(args) == 36 and args["PriceGrid"] == 1 and args["LastProfit"] == 0
    markdown = {
        f[1]: f[2]
        for r in raw.decode().splitlines()
        if r.startswith("|") and len(f := r.split("|")) >= 4
    }
    for k, value in args.items():
        old = markdown[k]
        if k in ("PriceGrid", "LastProfit"):
            assert old in ("true", "false") and value == int(old == "true")
        else:
            assert (
                old == str(value).lower()
                if isinstance(value, bool)
                else old == str(value)
            )
    assert '"BTC_USDT"' in html or "BTC_USDT" in html
    assert "2021-08-27" in html
    with ThreadPoolExecutor(max_workers=2) as workers:
        (books, book_detail), (trades, trade_detail) = list(
            workers.map(download, [(root, x) for x in ("book_snapshot_25", "trades")])
        )
    staged = {
        "id": 5195,
        "source": source,
        "args": args,
        "source_sha256": sha(source.encode()),
        "document_sha256": sha(raw),
        "original_url": row["source"],
        "annotated_publisher": "https://www.fmz.com/strategy/311968",
        "annotated_publisher_sha256": sha(mirror.read_bytes()),
        "begin": WARMUP,
        "end": STOP,
        "book": books,
        "tape": trades,
        "data": {"depth": book_detail, "trades": trade_detail},
    }
    with (
        out.open("wb") as target,
        GzipFile(filename="", fileobj=target, mode="wb", mtime=0) as compressed,
    ):
        compressed.write(
            json.dumps(staged, ensure_ascii=False, separators=(",", ":")).encode()
        )
    print("staged", sha(out.read_bytes()), flush=True)


if __name__ == "__main__":
    stage(*map(Path, sys.argv[1:]))
