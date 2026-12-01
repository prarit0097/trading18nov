"""Stage pinned FMZ 4925 public inputs in a scratch directory."""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REPORT = "fmz-native-round63-4925-full-basket.json"
SIDECAR = "fmz-4925-archived-metadata-evidence.json"
SOURCE_TITLE = "现货指数平衡策略-v11曾实盘跑过一段时间现在疑似有bug因为不用了懒得改.md"


def fetch(task):
    path, url, expected = task
    if path.is_file():
        old_bytes = path.read_bytes()
        if expected is None or hashlib.sha256(old_bytes).hexdigest() == expected:
            return
    with urlopen(
        Request(url, headers={"User-Agent": "FMZ portfolio evidence verifier"}),
        timeout=45,
    ) as response:
        content = response.read()
    if expected is not None:
        assert hashlib.sha256(content).hexdigest() == expected, (path.name, url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    there = args.scratch.resolve()
    inputs, archives = there / "source", there / "archive"
    report = json.loads((ROOT / REPORT).read_bytes())
    data = (ROOT / SIDECAR).read_bytes()
    assert hashlib.sha256(data).hexdigest() == report["archive_evidence_sha256"]
    commit = report["catalogue_commit"]
    source_url = f"https://raw.githubusercontent.com/fmzquant/strategies/{commit}/{quote(SOURCE_TITLE)}"
    tasks = [
        (inputs / "4925.md", source_url, report["source_markdown_sha256"]),
        (inputs / "fmz-329093.html", report["strategy_publication"], None),
    ]
    tasks.extend(
        (
            inputs / "binance4925" / (coin + "USDT.csv.gz"),
            item["archive_url"],
            item["sha256"],
        )
        for coin, item in report["market"]["inputs"].items()
    )
    tasks.extend(
        (
            archives / (name + (".prefix" if item["tail_truncated"] else ".full.json")),
            item["url"],
            item["cached_body_sha256"],
        )
        for name, item in json.loads(data).items()
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, tasks))
    print(f"Prepared {len(tasks)} public inputs. Verify with:")
    print(
        f'python "{ROOT / "verify_fmz4925.py"}" --inputs "{inputs}" --archives "{archives}"'
    )


if __name__ == "__main__":
    main()
