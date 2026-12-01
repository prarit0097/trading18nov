"""Fetch the public pinned controller, books, and exchange prints for PMM V1."""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REPORT = "nonpine-round64-hummingbot-pmm-v1-5983.json"


def fetch(task):
    path, url, expected = task
    if (
        expected
        and path.exists()
        and hashlib.sha256(path.read_bytes()).hexdigest() == expected
    ):
        return
    with urlopen(
        Request(url, headers={"User-Agent": "PMM historical evidence verifier"}),
        timeout=60,
    ) as response:
        payload = response.read()
    if expected:
        assert hashlib.sha256(payload).hexdigest() == expected, (path.name, url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    there = args.scratch.resolve()
    report = json.loads((ROOT / REPORT).read_bytes())
    uploads = [
        (
            there / name,
            item["url"]
            .replace("github.com/", "raw.githubusercontent.com/")
            .replace("/blob/", "/"),
            item["sha256"],
        )
        for name, item in report["source_files"].items()
    ]
    for asset, urls in report["market_inputs_urls"].items():
        for kind, url in urls.items():
            name = url.rsplit("/", 1)[-1]
            uploads.append(
                (there / kind / name, url, report["market_inputs_sha256"][asset][kind])
            )
            if kind == "official":
                uploads.append(
                    (there / kind / (name + ".CHECKSUM"), url + ".CHECKSUM", None)
                )
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, uploads))
    print(f"Staged {len(uploads)} public files under {there}")


if __name__ == "__main__":
    main()
