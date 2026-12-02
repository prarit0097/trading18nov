from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json

from probe_archive import END, HOUR, ROLES, ROOT, START, fmz, get


def main():
    tasks = []
    for asset in ("BTC", "ETH"):
        for role in ROLES:
            symbol = f"{asset}_USD.{role}"
            for suffix, start, end in (("warmup", START, END), ("overlap", END, END + 24 * HOUR)):
                url = fmz(symbol, start, end)
                tasks.append((f"fmz-raw-{suffix}", symbol, url.replace("round=true&", "")))
                tasks.append((f"fmz-false-{suffix}", symbol, url.replace("round=true", "round=false")))
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(get, tasks))
    path = ROOT / "archive-precision-probe.json"
    path.write_bytes((json.dumps({"requests": receipts}, indent=2) + "\n").encode())
    print(path.name, sha256(path.read_bytes()).hexdigest())
    for receipt in receipts:
        print(receipt["label"], receipt["symbol"], receipt.get("status"), receipt.get("bytes"))


if __name__ == "__main__":
    main()

