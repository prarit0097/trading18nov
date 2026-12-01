from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import requests

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "archive"
DATA.mkdir(exist_ok=True)
PLAN = {}
for date, start, close in (
    ("20191101", 1572566400, 1572652799),
    ("20191001", 1569888000, 1569974399),
):
    for interval in ("1m", "3m", "5m", "10m", "15m", "1h"):
        if date == "20191001" and interval != "15m":
            continue
        PLAN[f"cmc-{date}-{interval}"] = (
            "https://api.coinmarketcap.com/data-api/v3.1/cryptocurrency/historical",
            {"id": 825, "convertId": 2781, "timeStart": start, "timeEnd": close, "interval": interval},
        )
PLAN["cmc-daily-20191101"] = (
    "https://api.coinmarketcap.com/data-api/v3/cryptocurrency/historical",
    {"id": 825, "convertId": 2781, "timeStart": 1572566400, "timeEnd": 1572652800},
)
for family in ("BTC", "ETH"):
    for label, after in (("recent", None), ("2019", 1572595260000)):
        params = {"instType": "FUTURES", "instFamily": family + "-USD", "limit": 3}
        if after is not None:
            params["after"] = after
        PLAN[f"my-okx-{family}-{label}"] = (
            "https://my.okx.com/api/v5/public/delivery-exercise-history", params
        )

def fetch(task):
    name, (url, params) = task
    response = requests.get(url, params=params, timeout=(12, 30))
    response.raise_for_status()
    data = response.content
    path = DATA / (name + ".body")
    path.write_bytes(data)
    body = response.json()
    values = body.get("data")
    result = {"url": response.url, "sha256": sha256(data).hexdigest(), "bytes": len(data)}
    if isinstance(values, list):
        result["records"] = len(values)
        result["code"] = body["code"]
    else:
        quotes = (values or {}).get("quotes") or []
        result["records"] = len(quotes)
        result["status"] = body["status"]
        result["first"] = quotes[0]["timeOpen"] if quotes else None
        result["last"] = quotes[-1]["timeClose"] if quotes else None
    return name, result

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = dict(pool.map(fetch, PLAN.items()))
    (ROOT / "aux642.json").write_text(json.dumps(receipts, indent=2) + "\n", encoding="utf8")
    for name, row in receipts.items():
        print(name, row["records"], row.get("first"), row.get("last"), row.get("code"))
