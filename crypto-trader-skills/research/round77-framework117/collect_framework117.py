"""Stage the original 2021 BTCUSDT executor and its public publication archives."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen


FMZ_PIN = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
FMZ_FILE = quote("BTCUSDT\u91cf\u5316\u4ea4\u6613\u6267\u884c\u4f53.md")
FMZ_RAW = f"https://raw.githubusercontent.com/fmzquant/strategies/{FMZ_PIN}/{FMZ_FILE}"
FMZ = "https://www.fmz.com/strategy/321120"
FORUM = "https://www.fmz.com/bbs-topic/8089"
ORIGIN = "https://github.com/Find-Dream/BTCUSDT"
REVISION = "6e73537192489c3820e12e6e22332a1c7edc9f06"
SNAPSHOT = "62cb155fbb535206c403d8845e9ff4c7a58305c4"
GITHUB = "https://api.github.com/repos/"
SWH = "https://archive.softwareheritage.org/api/1/"
RAW = f"https://raw.githubusercontent.com/latltt/BTCUSDT/{REVISION}/"
API_BLOB = "f2a4128a0fb4e2b2a7266eae5cf9485b83772f48"
SITE = "https://web.archive.org/web/20211127073840id_/https://www.btcusdt.org/"
GUIDE = "https://web.archive.org/web/20211128023821id_/https://www.btcusdt.org/d/522"
PUBLIC_MARKET = "https://datasets.tardis.dev/v1/okex-swap/trades/2021/11/01/BTC-USDT-SWAP.csv.gz"
FILES = (
    "README.md", "mark.py", "start.py", "btcusdt.py", "okex/api.py", "okex/trade.py", "okex/Trade_api.py",
    "okex/Market_api.py", "okex/Account_api.py", "okex/client.py", "okex/consts.py", "okex/exceptions.py",
    "okex/log.py", "okex/utils.py",
)
THREADS = (775, 776, 777, 778, 779, 780, 782, 783, 784, 785, 786, 787, 788, 789, 790, 791)


def fetch(url):
    return urlopen(Request(url, headers={"User-Agent": "public-history-check/1.0"}), timeout=22)


def download(url):
    with fetch(url) as response:
        return response.read()


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def git_blob(blob):
    return hashlib.sha1(f"blob {len(blob)}\x00".encode() + blob).hexdigest()


def availability_url(origin, date):
    return f"https://archive.org/wayback/available?url={quote(origin)}&timestamp={date}"


def stage(folder):
    folder.mkdir(parents=True, exist_ok=True)
    urls = {
        "117.md": FMZ_RAW, "fmz-321120.html": FMZ, "fmz-8089.html": FORUM,
        "origin.json": GITHUB + "Find-Dream/BTCUSDT", "latltt-repo.json": GITHUB + "latltt/BTCUSDT",
        "latltt-tree.json": GITHUB + f"latltt/BTCUSDT/git/trees/{REVISION}?recursive=1",
        "latltt-commit.json": GITHUB + f"latltt/BTCUSDT/commits/{REVISION}",
        "juvu-commit.json": GITHUB + f"juvu/BTCUSDT/commits/{REVISION}",
        "swh-visits.json": SWH + f"origin/{ORIGIN}/visits/", "swh-snapshot.json": SWH + f"snapshot/{SNAPSHOT}/",
        "swh-legacy-api.bin": SWH + f"content/sha1_git:{API_BLOB}/raw/",
        "wayback-20211127-site.html": SITE, "wayback-20211128-guide.html": GUIDE,
        "archive-api-20211003.json": availability_url("http://api.btcusdt.org/", "20211003"),
        "archive-http-api-20211128.json": availability_url("https://api.btcusdt.org/", "20211128"),
    }
    urls.update({f"legacy/{name}": RAW + name for name in FILES})

    def document(pair):
        path, url = pair
        target = folder / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(download(url))

    def thread(number):
        origin = f"https://www.btcusdt.org/d/{number}"
        result = json.loads(download(availability_url(origin, "20211127")))
        snapshot = result["archived_snapshots"].get("closest")
        if not snapshot:
            return str(number), None
        clock = snapshot["timestamp"]
        url = f"https://web.archive.org/web/{clock}id_/{origin}"
        raw = download(url)
        (folder / f"wayback-thread-{number}.html").write_bytes(raw)
        return str(number), {"timestamp": clock, "url": url, "sha256": sha(raw)}

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(document, urls.items()))
        captured = dict(pool.map(thread, THREADS))
    (folder / "thread-availability.json").write_bytes((json.dumps(captured, sort_keys=True, indent=2) + "\n").encode())
    with fetch(PUBLIC_MARKET) as raw, gzip.GzipFile(fileobj=raw) as gz:
        row = next(csv.DictReader(io.TextIOWrapper(gz, encoding="utf-8", newline="")))
    assert (row["exchange"], row["symbol"]) == ("okex-swap", "BTC-USDT-SWAP")
    (folder / "market-first-trade.json").write_bytes((json.dumps({"url": PUBLIC_MARKET, "row": row}, sort_keys=True) + "\n").encode())
    print(len(urls), "public source files staged,", sum(x is not None for x in captured.values()), "independent direct topic snapshots")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder", type=Path, required=True)
    stage(p.parse_args().folder)
