"""Stage immutable public inputs for the Hummingbot V1 perpetual PMM witness."""

import argparse
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REPORT = "nonpine-round66-hummingbot-perpetual-pmm-5996.json"


def download(task):
    path, url, sha = task
    if sha and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
        return
    with urlopen(
        Request(url, headers={"User-Agent": "Perpetual PMM evidence verifier"}),
        timeout=60,
    ) as stream:
        payload = stream.read()
        if (
            sha
            and hashlib.sha256(payload).hexdigest() != sha
            and stream.headers.get("Content-Encoding") == "gzip"
        ):
            payload = gzip.decompress(payload)
    if sha:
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
    for name, item in report["public_tape_files"].items():
        staging.append((scratch / name, item["url"], item["sha256"]))
        if name.endswith(".zip"):
            staging.append(
                (scratch / (name + ".CHECKSUM"), item["url"] + ".CHECKSUM", None)
            )
    rule = report["venue_precision_metadata"]
    staging.append((scratch / rule["filename"], rule["url"], rule["sha256"]))
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download, staging))
    print(f"Staged {len(staging)} public inputs at {scratch}")


if __name__ == "__main__":
    main()
