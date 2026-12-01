"""Fetch the publication-day recorded book/ticker units and first half-hour OKX price bands."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import gzip
import json
from stage4406 import MARKETS, digest, fetch

ROOT = Path(__file__).parent
DAY = "2024-01-01"
CHANNEL = "price-limit"
SESSIONS = (0,10,20)
OPTIONS={"Accept-Encoding":"gzip","User-Agent":"historical-replay/1.0"}


def band(offset):
    markets = [m[0][1] for m in MARKETS.values()]
    filters = json.dumps([{"channel":CHANNEL,"symbols":markets}],separators=(",",":"))
    params = {"from":DAY,"offset":offset,"sliceSize":10,"filters":filters}
    url = "https://api.tardis.dev/v1/data-feeds/okex-swap?"+urlencode(params)
    out = ROOT / f"okx-native-price-limit-{DAY}-{offset:04d}.ndjson.gz"
    if not out.exists():
        with urlopen(Request(url,headers=OPTIONS),timeout=40) as response:
            assert response.headers["x-slice-size"] == "10"
            assert response.headers["content-encoding"] == "gzip"
            archive = response.read()
        out.write_bytes(archive)
    records = []
    start = datetime.fromisoformat(DAY).replace(tzinfo=UTC)
    for raw in gzip.decompress(out.read_bytes()).splitlines():
        if not raw:
            continue
        when, body = raw.split(b" ",1)
        at = datetime.fromisoformat(when.decode("ascii"))
        event = json.loads(body)
        assert offset*60 <= (at-start).total_seconds() < (offset+10)*60
        assert event["arg"]["channel"] == CHANNEL
        for row in event["data"]:
            assert row["instId"] in markets and row["instType"] == "SWAP"
            assert row["enabled"] is True and 0<float(row["sellLmt"])<float(row["buyLmt"])
            records.append([when.decode("ascii"), row["instId"], row["sellLmt"], row["buyLmt"], int(row["ts"])])
    assert {r[1] for r in records} == set(markets)
    return {"file":out.name,"offset_minutes":offset,"sha256":digest(out),"url":url,
            "symbols":markets,"count":len(records),"first":records[0],"last":records[-1]}


def main():
    with ThreadPoolExecutor(4) as pool:
        books = [(DAY, *venue, kind) for venue in MARKETS["ETH"] for kind in ("book_snapshot_5","derivative_ticker")]
        archive = list(pool.map(fetch, books))
        bands = list(pool.map(band, SESSIONS))
    encoded = {"day":DAY,"files":{"/".join(k):v for k,_,v in archive},"native_price_limits":bands}
    assert all(v[2]["status"]==200 for v in archive)
    (ROOT / "depth4406.json").write_text(json.dumps(encoded,indent=2)+"\n",encoding="utf8",newline="\n")
    print(encoded, flush=True)

if __name__ == "__main__":
    main()
