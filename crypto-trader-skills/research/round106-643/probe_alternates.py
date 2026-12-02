from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from urllib.parse import urlencode

from probe_archive import END, HOUR, ROLES, ROOT, START, fmz, get

OKX = "https://www.okx.com/api/v5/market/history-candles"


def main():
    tasks = []
    for asset in ("BTC", "ETH"):
        symbol = f"{asset}_USD.next_quarter"
        for kind, start, end in (("warmup", START, END), ("overlap", END, END + 24 * HOUR)):
            tasks.append((f"fmz-next-quarter-{kind}", symbol, fmz(symbol, start, end).replace("round=true&", "")))
        for expiry in ROLES.values():
            dated = f"{asset}-USD-{expiry}"
            query = urlencode(dict(instId=dated, bar="1H", after=END * 1000,
                                   before=START * 1000 - 1, limit=52))
            tasks.append(("okx-dated", dated, f"{OKX}?{query}"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(get, tasks))
    path = ROOT / "alternate-archive-probe.json"
    path.write_bytes((json.dumps({"requests": receipts}, indent=2) + "\n").encode())
    print(path.name, sha256(path.read_bytes()).hexdigest())
    for receipt in receipts:
        print(receipt["label"], receipt["symbol"], receipt.get("status"), receipt.get("bytes"),
              receipt.get("error_body", "")[:150])


if __name__ == "__main__":
    main()

