from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen

p = Path(sys.argv[1])
days = [f"2024-{m:02d}-01" for m in range(2, 8)]

def fetch(day):
    first = int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()) * 1000
    url = (f"https://api-futures.kucoin.com/api/v1/kline/query?symbol=XBTUSDM"
           f"&granularity=5&from={first}&to={first+86_399_999}")
    with urlopen(url, timeout=14) as response:
        raw = response.read()
    data = json.loads(raw)
    path = p / f"{day}-kucoin-klines.json"
    path.write_bytes(raw)
    return {"day":day,"url":url,"code":data.get("code"),"rows":len(data.get("data") or []),
            "file":path.name,"sha256":sha256(raw).hexdigest()}

with ThreadPoolExecutor(6) as pool:
    result = list(pool.map(fetch, days))
(p / "kucoin-kline-receipts.json").write_text(json.dumps(result, indent=2)+"\n",encoding="utf-8")
print(json.dumps(result))

