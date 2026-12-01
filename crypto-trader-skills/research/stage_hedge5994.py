"""Retrieve the pinned public Hedge source, order books, and venue rules."""

import argparse
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REPORT = "nonpine-round66-hummingbot-hedge-5994.json"


def download(task):
    path, url, sha = task
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
        return
    with urlopen(
        Request(url, headers={"User-Agent": "Hedge source-evidence verifier"}),
        timeout=60,
    ) as stream:
        payload = stream.read()
        if (
            hashlib.sha256(payload).hexdigest() != sha
            and stream.headers.get("Content-Encoding") == "gzip"
        ):
            payload = gzip.decompress(payload)
    assert hashlib.sha256(payload).hexdigest() == sha, (path.name, url)
    path.write_bytes(payload)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    report = json.loads((ROOT / REPORT).read_bytes())
    staging = [
        (
            scratch / name,
            item["url"]
            .replace("github.com/", "raw.githubusercontent.com/")
            .replace("/blob/", "/"),
            item["sha256"],
        )
        for name, item in report["source_files"].items()
    ]
    staging.extend(
        (scratch / name, item["url"], item["sha256"])
        for name, item in report["book_files"].items()
    )
    venue = report["venue_precision_witness"]
    staging.append((scratch / venue["filename"], venue["url"], venue["sha256"]))
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download, staging))
    print(f"Staged {len(staging)} hash-checked public inputs at {scratch}")


if __name__ == "__main__":
    main()
