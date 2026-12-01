"""Stage the pinned public source and market files for the Stat Arb HEDGE witness."""

import argparse
import gzip
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REPORT = "nonpine-round71-hummingbot-stat-arb-5985-hedge.json"


def download(task):
    path, url, sha = task
    if sha and path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
        return
    with urlopen(
        Request(url, headers={"User-Agent": "Stat Arb HEDGE market evidence verifier"}),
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
    path = ROOT / REPORT
    if not path.exists():
        path = ROOT.parent / REPORT
    report = json.loads(path.read_bytes())
    tasks = [
        (
            scratch / name,
            item["url"]
            .replace("github.com/", "raw.githubusercontent.com/")
            .replace("/blob/", "/"),
            item["sha256"],
        )
        for name, item in report["source_files"].items()
    ]
    for name, info in report["public_market_files"].items():
        tasks.append((scratch / name, info["url"], info["sha256"]))
        if name.endswith(".zip"):
            tasks.append(
                (scratch / (name + ".CHECKSUM"), info["url"] + ".CHECKSUM", None)
            )
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(download, tasks))
    print(f"Staged {len(tasks)} verified public inputs at {scratch}")


if __name__ == "__main__":
    main()
