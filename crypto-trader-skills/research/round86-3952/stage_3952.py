from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import json
import requests

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
PINE_RUNTIME = ROOT / "runtime"
FMZ = "https://www.fmz.com"
API = "https://api.stackexchange.com/2.3"
BINANCE = "https://data.binance.vision/data/futures/um/monthly"
WHEEL = "pine_compat_runtime-0.3.3-cp310-abi3-win_amd64.whl"
WHEEL_SHA = "d465365c6ea6e2cd7a25e61ef68d5abcf26440f01881435a214f440e83b7903d"
SOURCE_NAME = "%E5%A4%9A%E6%8C%87%E6%A0%87%E7%BB%84%E5%90%88%E7%9A%84%E7%9F%AD%E7%BA%BF%E9%87%8F%E5%8C%96%E4%BA%A4%E6%98%93%E7%AD%96%E7%95%A5Multi-Indicator-Short-Term-Algorithmic-Trading-Strategy.md"
SOURCE_URL = "https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/" + SOURCE_NAME
SOURCES = {
    "source3952.md": SOURCE_URL,
    "publisher426842.html": FMZ + "/lang/en/strategy/426842",
    "question3952.json": API + "/questions/68884014?site=stackoverflow&filter=withbody",
    "answers3952.json": API + "/questions/68884014/answers?site=stackoverflow&filter=withbody",
    "question-revisions3952.json": API + "/posts/68884014/revisions?site=stackoverflow",
    "answer-revisions3952.json": API + "/posts/68884338/revisions?site=stackoverflow",
    WHEEL: "https://github.com/helenananaa/pine-compat-runtime/releases/download/v0.3.3/" + WHEEL,
}
for market in ("BTCUSDT", "ETHUSDT"):
    for month in ("2023-08", "2023-09"):
        for item in ("15m", "1h", "1d"):
            name = f"{market}-{item}-{month}.zip"
            url = f"{BINANCE}/klines/{market}/{item}/{name}"
            SOURCES[name], SOURCES[name + ".CHECKSUM"] = url, url + ".CHECKSUM"
        name = f"{market}-fundingRate-{month}.zip"
        url = f"{BINANCE}/fundingRate/{market}/{name}"
        SOURCES[name], SOURCES[name + ".CHECKSUM"] = url, url + ".CHECKSUM"
        name = f"{market}-1h-{month}.zip"
        url = f"{BINANCE}/markPriceKlines/{market}/1h/{name}"
        SOURCES["mark-" + name], SOURCES["mark-" + name + ".CHECKSUM"] = url, url + ".CHECKSUM"


def retrieve(item):
    name, url = item
    with requests.get(url, timeout=(10, 30)) as response:
        response.raise_for_status()
        data = response.content
    assert 0 < len(data) < 20_000_000
    (PUBLIC / name).write_bytes(data)
    return name, {"url": url, "sha256": sha256(data).hexdigest()}


def main():
    PUBLIC.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as workers:
        receipts = dict(workers.map(retrieve, SOURCES.items()))
    for name, item in receipts.items():
        if name.endswith(".zip"):
            assert item["sha256"] == (PUBLIC / (name + ".CHECKSUM")).read_text().split()[0]
    assert receipts[WHEEL]["sha256"] == WHEEL_SHA
    PINE_RUNTIME.mkdir(exist_ok=True)
    with ZipFile(PUBLIC / WHEEL) as archive:
        for name in archive.namelist():
            if name.startswith("pine_compat/") and not name.endswith("/"):
                assert all(part not in ("", ".", "..") for part in name.split("/"))
                archive.extract(name, PINE_RUNTIME)
    (ROOT / "download3952.json").write_bytes((json.dumps(receipts, indent=2) + "\n").encode("utf-8"))
    print(f"Staged {len(receipts)} public artifacts and verified the release wheel.")


if __name__ == "__main__":
    main()
