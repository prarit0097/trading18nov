"""Stage exact FMZ source and the full published Binance USD-M basket."""

import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import quote
from urllib.error import HTTPError
from urllib.request import Request, urlopen


REV = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
RAW = f"https://raw.githubusercontent.com/fmzquant/strategies/{REV}/"
NAME = "\u5e7d\u7075\u8d8b\u52bf\u8ddf\u8e2a\u7b56\u7565"
POST = "https://www.fmz.com/bbs-topic/9431"
DELIST = "https://www.binance.com/en/support/announcement/detail/6ce355dedc5d438abde7b5dc99b3a56d"
DELIST_PUBLIC_CMS = "https://www.binance.com/bapi/composite/v1/public/cms/article/detail/query?articleCode=6ce355dedc5d438abde7b5dc99b3a56d"
PINNED = {
    4547: ("", 363409, "5d17868faa7861c5ec2a0fc42d008b909b468d71b4ea0196a8d7267c969f49e7"),
    4548: ("\u4e1a\u52a1\u5e93", 363410, "248c97ccb86be9441c36fdd2f4e34ebba41dbc83087bbc981d25173c13ade854"),
    4549: ("\u6570\u636e\u5e93", 363411, "f1c7a7d16b487765b2a737091b26a4ef02875a6cd3e391936d86447b161cca6e"),
}
MARKET_ROOT = "https://data.binance.vision/data/futures/um/monthly/klines/"
INTERVALS = ("15m", "1h")
MONTHS = ("2022-05", "2022-06", "2022-09", "2022-10")
TRADE_DAY = "2022-06-14"


def download(url):
    request = Request(url, headers={"User-Agent": "historical-research/1.0"})
    with urlopen(request, timeout=35) as response:
        return response.read()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def code_text(blob):
    return re.search(r"``` python\s+([\s\S]+?)\n```", blob.decode()).group(1).strip()


def universe(parent):
    nodes = ast.parse(parent).body
    target = next(s for s in nodes if isinstance(s, ast.Assign) and s.targets[0].id == "SYMBOLS")
    return tuple(ast.literal_eval(target.value))


def stage_sources(out):
    for i, (name, page, digest) in PINNED.items():
        path = RAW + quote(NAME + name + ".md")
        source = download(path)
        assert sha(source) == digest
        (out / f"{i}.md").write_bytes(source)
        (out / f"fmz-{page}.html").write_bytes(download(f"https://www.fmz.com/strategy/{page}"))
    (out / "fmz-9431.html").write_bytes(download(POST))
    raw = json.loads(download(DELIST_PUBLIC_CMS))
    assert raw["success"] and "2022-06-17 09:00 (UTC)" in raw["data"]["body"]
    details = {k: raw["data"][k] for k in ("code", "title", "body", "publishDate")}
    (out / "binance-sc-delist.json").write_bytes((json.dumps(details, sort_keys=True, indent=2) + "\n").encode())


def verified_zip(out, url):
    filename = url.rsplit("/", 1)[-1]
    checksum = download(url + ".CHECKSUM")
    digest, external_name = checksum.decode().split()
    assert external_name.lstrip("*") == filename
    target = out / filename
    blob = target.read_bytes() if target.is_file() else download(url)
    assert sha(blob) == digest, filename
    if not target.is_file():
        target.write_bytes(blob)
    return {"sha256": digest, "bytes": len(blob), "url": url, "official_checksum_url": url + ".CHECKSUM"}


def stage_archive(out, period, month, instrument):
    symbol = instrument.replace("_", "")
    filename = f"{symbol}-{period}-{month}.zip"
    url = f"{MARKET_ROOT}{symbol}/{period}/{filename}"
    return filename, {**verified_zip(out, url), "symbol": symbol, "interval": period, "month": month}


def stage_prints(out):
    receipts = {}
    for market in ("BTCUSDT", "ETHUSDT"):
        filename = f"{market}-aggTrades-{TRADE_DAY}.zip"
        url = f"https://data.binance.vision/data/futures/um/daily/aggTrades/{market}/{filename}"
        receipts[filename] = verified_zip(out, url)
    (out / "binance-trade-manifest.json").write_bytes((json.dumps(receipts, sort_keys=True, indent=2) + "\n").encode())


def stage_book_availability(out):
    receipt = {}
    for market in ("BTCUSDT", "ETHUSDT"):
        for kind in ("bookTicker", "bookDepth"):
            url = f"https://data.binance.vision/data/futures/um/daily/{kind}/{market}/{market}-{kind}-{TRADE_DAY}.zip.CHECKSUM"
            try:
                download(url)
            except HTTPError as error:
                receipt[url] = error.code
            else:
                receipt[url] = 200
    file = out / "binance-quote-availability.json"
    file.write_bytes((json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode())


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    stage_sources(out)
    symbols = universe(code_text((out / "4547.md").read_bytes()))
    jobs = [(out, p, m, s) for p in INTERVALS for m in MONTHS for s in symbols]
    with ThreadPoolExecutor(max_workers=9) as pool:
        proofs = dict(pool.map(lambda job: stage_archive(*job), jobs))
    raw = (json.dumps(proofs, indent=2, sort_keys=True) + "\n").encode()
    (out / "binance-archive-manifest.json").write_bytes(raw)
    print(len(proofs), "Binance venue checksums checked", sha(raw))
    stage_prints(out)
    stage_book_availability(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    main(parser.parse_args().folder)
