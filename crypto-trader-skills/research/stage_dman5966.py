"""Fetch the public pinned D-Man controller and official Binance witness bars."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
REPORT = "nonpine-round63-hummingbot-dman-v3-5966.json"


def fetch(url):
    with urlopen(
        Request(url, headers={"User-Agent": "D-Man evidence verifier"}), timeout=16
    ) as response:
        return response.read()


def fetch_verified(task):
    name, url, expected = task
    assert url.startswith(
        (
            "https://raw.githubusercontent.com/hummingbot/hummingbot/",
            "https://data.binance.vision/",
        )
    )
    path = ROOT / name
    assert path.parent == ROOT
    if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
        payload = path.read_bytes()
    else:
        payload = fetch(url)
    assert hashlib.sha256(payload).hexdigest() == expected, (name, url)
    if name.endswith(".zip"):
        checksum = fetch(url + ".CHECKSUM")
        assert checksum.split()[0].decode() == expected
        (ROOT / (name + ".CHECKSUM")).write_bytes(checksum)
    path.write_bytes(payload)


def main():
    report = json.loads((ROOT / REPORT).read_bytes())
    commit = report["pinned_commit"]
    assert commit == "3351adad0a09f6a57a202219d3e52fe794672421"
    source_root = f"https://raw.githubusercontent.com/hummingbot/hummingbot/{commit}/"
    work = [
        (name, source_root + values["url"].split(f"/{commit}/", 1)[1], values["sha256"])
        for name, values in report["hummingbot_primary_sources"].items()
    ]
    work += [
        (name, values["source"], values["sha256"])
        for name, values in report["input_archives"].items()
    ]
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(fetch_verified, work))
    tree = fetch(
        f"https://api.github.com/repos/hummingbot/hummingbot/git/trees/{commit}?recursive=1"
    )
    tree_json = json.loads(tree)
    assert tree_json["sha"] == commit and tree_json["truncated"] is False
    (ROOT / "source-tree.json").write_bytes(tree)
    print(f"Checked {len(work)} pinned files and Binance inputs.")


if __name__ == "__main__":
    main()
