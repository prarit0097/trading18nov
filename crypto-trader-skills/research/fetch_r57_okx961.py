"""Get and hash public, date-specific OKEX archived market data."""

import gzip
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent
DATES = ("2020-01-01", "2020-02-01", "2020-03-01")
KINDS = ("trades", "quotes", "incremental_book_L2", "derivative_ticker")
SYMBOL = "BTC-USD-200327"


def endpoint(date, kind, contract):
    return f"https://datasets.tardis.dev/v1/okex-futures/{kind}/{date.replace('-', '/')}/{contract}.csv.gz"


def fetch(job):
    date, kind = job
    url = endpoint(date, kind, SYMBOL)
    final = ROOT / f"{date}-{kind}.csv.gz"
    part = final.with_suffix(".part")
    for attempt in range(3):
        try:
            if final.exists():
                size = final.stat().st_size
                candidate = final
            else:
                req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urlopen(req, timeout=65) as remote, part.open("wb") as out:
                    assert remote.status == 200
                    size = int(remote.headers["Content-Length"])
                    assert 20 <= size < 400_000_000
                    total = 0
                    while data := remote.read(256 * 1024):
                        total += out.write(data)
                    if total != size:
                        raise OSError(f"{kind} truncated at {total} of {size}")
                candidate = part
            with gzip.open(candidate, "rb") as archive:
                header = archive.readline().decode().strip()
                first = archive.readline().decode().strip()
            assert header.startswith("exchange,symbol,timestamp,local_timestamp")
            assert first.startswith(f"okex-futures,{SYMBOL},")
            if candidate == part:
                part.replace(final)
            with final.open("rb") as raw:
                digest = hashlib.file_digest(raw, "sha256").hexdigest()
            result = {
                "date": date,
                "kind": kind,
                "name": final.name,
                "url": url,
                "bytes": size,
                "sha256": digest,
                "header": header,
                "status": 200,
            }
            print(result, flush=True)
            return result
        except (OSError, URLError) as error:
            if attempt == 2 or getattr(error, "code", None) in (401, 403, 404):
                return {
                    "date": date,
                    "kind": kind,
                    "url": url,
                    "error_type": type(error).__name__,
                    "status": getattr(error, "code", None),
                }
            time.sleep(0.5 * (attempt + 1))


def sample_access(job):
    date, contract = job
    url = endpoint(date, "trades", contract)
    req = Request(url, headers={"Range": "bytes=0-127", "User-Agent": "Mozilla/5.0"})
    result = {"date": date, "contract": contract, "url": url}
    try:
        with urlopen(req, timeout=25) as remote:
            result.update(
                status=remote.status,
                content_range=remote.headers.get("Content-Range"),
                prefix=remote.read(8).hex(),
            )
    except HTTPError as exc:
        result.update(status=exc.code)
    except URLError as exc:
        result.update(status=None, error_type=type(exc.reason).__name__)
    print(result, flush=True)
    return result


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = [(date, kind) for date in DATES for kind in KINDS]
        market = pool.map(fetch, jobs)
        lifecycle = pool.map(
            sample_access,
            [
                ("2020-03-27", SYMBOL),
                ("2020-04-01", SYMBOL),
                ("2020-04-01", "BTC-USD-200626"),
            ],
        )
        result = {"market": list(market), "lifecycle_archive_access": list(lifecycle)}
    (ROOT / "okx961-archive-provenance.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
