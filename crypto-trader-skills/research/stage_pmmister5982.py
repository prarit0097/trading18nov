"""Stage the immutable public data for the PMMister verifier."""

import argparse
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REPORT = "nonpine-round65-hummingbot-pmmister-5982.json"


def download(task):
    path, url, sha = task
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
        return
    with urlopen(
        Request(url, headers={"User-Agent": "PMMister source-evidence verifier"}),
        timeout=60,
    ) as file:
        payload = file.read()
        if (
            hashlib.sha256(payload).hexdigest() != sha
            and file.headers.get("Content-Encoding") == "gzip"
        ):
            payload = gzip.decompress(payload)
    assert hashlib.sha256(payload).hexdigest() == sha, (path.name, url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    evidence = json.loads((ROOT / REPORT).read_bytes())
    staging = [
        (
            scratch / name,
            item["url"]
            .replace("github.com/", "raw.githubusercontent.com/")
            .replace("/blob/", "/"),
            item["sha256"],
        )
        for name, item in evidence["pinned_source"].items()
    ]
    staging.extend(
        (scratch / name, item["url"], item["sha256"])
        for name, item in evidence["archive_filters"].items()
    )
    staging.extend(
        (scratch / "quotes" / (asset + "USDT.csv.gz"), item["url"], item["sha256"])
        for asset, item in evidence["historical_quotes"].items()
    )
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download, staging))
    print(f"Staged {len(staging)} hash-checked inputs.")
    print(
        f'python "{ROOT / "verify_pmmister5982.py"}" --inputs "{scratch}" --shared "{scratch}"'
    )


if __name__ == "__main__":
    main()
