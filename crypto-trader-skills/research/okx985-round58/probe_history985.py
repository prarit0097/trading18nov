"""Document public exact-history access before considering a replay."""

import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).parent


def fmz(symbol):
    query = {
        "detail": "true",
        "round": "true",
        "feeder": "local",
        "event": "feed",
        "eid": "Futures_OKX",
        "depth": 5,
        "trades": 0,
        "custom": 0,
        "period": 3600000,
        "symbol": symbol,
        "from": 1608998400,
        "to": 1609545600,
    }
    return "https://q.fmz.com/data/history?" + urlencode(query)


def run(job):
    label, url, sample = job
    headers = {"User-Agent": "Mozilla/5.0"}
    if sample:
        headers["Range"] = "bytes=0-127"
    result = {"label": label, "url": url}
    try:
        request = Request(url, headers=headers)
        with urlopen(request, timeout=25) as response:
            body = response.read(128 if sample else 2 * 1024 * 1024)
            result.update(
                status=response.status, sha256=hashlib.sha256(body).hexdigest()
            )
            if sample:
                result.update(
                    content_range=response.headers.get("Content-Range"),
                    prefix=body[:8].hex(),
                )
            else:
                if response.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                document = json.loads(body)
                data = document.get("data") or []
                result.update(
                    rows=len(data),
                    response_fields=list(document),
                    message=document.get("msg", ""),
                    sample=data[:1],
                    detail=document.get("detail"),
                )
                (ROOT / f"{label}.json").write_bytes(body)
    except HTTPError as error:
        result.update(status=error.code, error_type=type(error).__name__)
    except (URLError, TimeoutError, ValueError) as error:
        result.update(error_type=type(error).__name__)
    print(
        label,
        result.get("status"),
        result.get("rows"),
        result.get("error_type"),
        flush=True,
    )
    return result


def main():
    jobs = [
        (f"fmz-{label}", fmz(symbol), False)
        for label, symbol in [
            ("exact-hyphen", "BTC-USD-210326"),
            ("exact-dot", "BTC_USD.210326"),
            ("exact-underscore", "BTC_USD_210326"),
            ("quarter", "BTC_USD.quarter"),
            ("next-quarter", "BTC_USD.next_quarter"),
            ("week-control", "BTC_USD.this_week"),
        ]
    ]
    jobs += [
        (
            f"tardis-{date.replace('/', '-')}",
            f"https://datasets.tardis.dev/v1/okex-futures/trades/{date}/BTC-USD-210326.csv.gz",
            True,
        )
        for date in (
            "2020/12/28",
            "2020/12/29",
            "2020/12/30",
            "2020/12/31",
            "2021/01/01",
            "2021/01/02",
            "2021/02/01",
            "2021/03/01",
        )
    ]
    jobs += [
        (
            "okx-2020-12-26-through-2021-01-01",
            "https://www.okx.com/api/v5/market/history-candles?instId=BTC-USD-210326&bar=1H&before=1609027200000&after=1609470000000&limit=100",
            False,
        )
    ]
    with ThreadPoolExecutor(max_workers=8) as ex:
        result = list(ex.map(run, jobs))
    (ROOT / "exact-history-access985.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
