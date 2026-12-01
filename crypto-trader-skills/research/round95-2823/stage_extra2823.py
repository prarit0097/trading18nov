import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ORIGIN = "https://data.binance.vision/data/futures/um/daily/markPriceKlines/"


def stage(market):
    name = f"{market}-1m-2023-02-24.zip"
    local = Path("public") / ("markPriceKlines-" + name)
    url = f"{ORIGIN}{market}/1m/{name}"
    with urlopen(url + ".CHECKSUM", timeout=30) as response:
        digest = response.read().decode("ascii").split()[0]
    if not local.exists():
        with urlopen(url, timeout=40) as response:
            data = response.read()
        assert sha256(data).hexdigest() == digest
        local.write_bytes(data)
    assert sha256(local.read_bytes()).hexdigest() == digest
    return local.name, {"url": url, "sha256": digest}


if __name__ == "__main__":
    Path("public").mkdir(exist_ok=True)
    with ThreadPoolExecutor(2) as pool:
        report = dict(pool.map(stage, ("BTCUSDT", "ETHUSDT")))
    Path("extra2823.json").write_text(
        json.dumps(report, sort_keys=True) + "\n", encoding="utf8", newline="\n"
    )
