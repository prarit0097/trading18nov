from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
ARCHIVE = "https://q.fmz.com/data/history"
TARDIS = "https://datasets.tardis.dev/v1/okex-futures"
UTC = timezone.utc
END = int(datetime(2020, 6, 1, tzinfo=UTC).timestamp())
HOUR = 3600
START = END - 51 * HOUR
ROLES = {"this_week": "200605", "next_week": "200612", "quarter": "200626"}
LIMIT = 1_000_000


def fmz(symbol, start=START, end=END):
    args = dict(detail="true", round="true", feeder="local", event="feed", eid="Futures_OKX",
                depth=5, trades=0, custom=0, period=HOUR * 1000, symbol=symbol)
    args.update({"from": start, "to": end})
    return ARCHIVE + "?" + urlencode(args)


def get(task):
    label, symbol, url = task
    result = {"label": label, "symbol": symbol, "url": url}
    try:
        try:
            response = urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=18)
        except HTTPError as error:
            response = error
        with response:
            status = response.code
            content = response.read(LIMIT + 1)
            result.update(status=status, content_type=response.headers.get("Content-Type"),
                          observed_utc=datetime.now(UTC).isoformat(), final_url=response.geturl())
    except (OSError, URLError) as error:
        result.update(error=str(error), observed_utc=datetime.now(UTC).isoformat())
        return result
    path = ROOT / f"{label}--{symbol}.body"
    path.write_bytes(content)
    result.update(file=path.name, sha256=sha256(content).hexdigest(), bytes=len(content),
                  capped=len(content) > LIMIT)
    if status != 200:
        result["error_body"] = content[:500].decode("utf-8", errors="replace")
    return result


def main():
    tasks = []
    for coin in ("BTC", "ETH"):
        for role, expiry in ROLES.items():
            exact = f"{coin}-USD-{expiry}"
            composite = f"{coin}_USD.{exact}"
            alias = f"{coin}_USD.{role}"
            tasks += [
                ("fmz-dated", exact, fmz(exact)),
                ("fmz-composite", composite, fmz(composite)),
                ("fmz-alias", alias, fmz(alias)),
                ("fmz-alias-overlap", alias, fmz(alias, END, END + 24 * HOUR)),
            ]
    tasks += [
        ("fmz-control", "BTC_USD.swap", fmz("BTC_USD.swap")),
        ("tardis-warmup-boundary", "BTC-USD-200612", f"{TARDIS}/trades/2020/05/29/BTC-USD-200612.csv.gz"),
    ]
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(get, tasks))
    result = {"window_utc": [datetime.fromtimestamp(t, UTC).isoformat() for t in (START, END)],
              "hour_open_count": len(range(START, END, HOUR)), "requests": receipts}
    path = ROOT / "archive-probe.json"
    path.write_bytes((json.dumps(result, indent=2) + "\n").encode())
    print(f"{path.name} {sha256(path.read_bytes()).hexdigest()}")
    for receipt in receipts:
        print(receipt["label"], receipt["symbol"], receipt.get("status"),
              receipt.get("bytes"), receipt.get("error_body", "").strip() or receipt.get("error", ""))


if __name__ == "__main__":
    main()

