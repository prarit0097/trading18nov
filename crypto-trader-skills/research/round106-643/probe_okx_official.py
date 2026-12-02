from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
from urllib.parse import urlencode

from probe_archive import END, ROOT, START, get

OKX = "https://openapi.okx.com/api/v5/market/history-candles"


def main():
    tasks = []
    high = int(datetime(2026, 11, 30, tzinfo=timezone.utc).timestamp()) * 1000
    for dated in ("BTC-USD-200612", "ETH-USD-200605", "BTC-USDT"):
        control = dated == "BTC-USDT"
        args = {"instId": dated, "bar": "1H", "after": high if control else END * 1000,
                "before": high - 3_600_000 if control else START * 1000 - 1, "limit": 52}
        tasks.append(("okx-official-control" if control else "okx-official-dated",
                      dated, f"{OKX}?{urlencode(args)}"))
    with ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(get, tasks))
    path = ROOT / "okx-official-probe.json"
    path.write_bytes((json.dumps({"requests": receipts}, indent=2) + "\n").encode())
    print(path.name, sha256(path.read_bytes()).hexdigest())
    for receipt in receipts:
        print(receipt["label"], receipt["symbol"], receipt.get("status"), receipt.get("bytes"),
              receipt.get("error_body", "")[:250], receipt.get("error", ""))
        if receipt.get("file"):
            print((ROOT / receipt["file"]).read_bytes()[:300])


if __name__ == "__main__":
    main()

