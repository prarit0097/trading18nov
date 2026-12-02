from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json, requests

root = Path(__file__).resolve().parent
url = "https://q.fmz.com/data/history"
start = 1796083200
stop = start + 960
cap = 4 * 1024 * 1024
schema = ["time","asks","bids","close","vol","position","trades"]

def capture(venue):
    params = dict(detail="true", round="true", feeder="local", event="feed", eid=venue,
                  depth=3, trades=1, custom=0, period=1000, symbol="BTC_USDT", from_=start, to=stop)
    params["from"] = params.pop("from_")
    result = {}
    with requests.get(url,params=params,timeout=(8,24),stream=True) as response:
        raw = response.raw.read(cap+1,decode_content=True)
        assert len(raw) <= cap
        result.update(url=response.url,status=response.status_code,bytes=len(raw),sha256=sha256(raw).hexdigest(),
                      content_type=response.headers.get("Content-Type"), retry_after=response.headers.get("Retry-After"))
    (root/f"{venue.lower()}.body").write_bytes(raw)
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = raw[:500].decode("utf8",errors="replace")
    if not isinstance(payload,dict) or payload.get("schema") != schema:
        result["response_preview"] = str(payload)[:600]
        return venue,result
    detail=payload["detail"]
    rows=payload["data"]
    assert detail["eid"] == venue and detail["symbol"] == params["symbol"]
    if not rows:
        result.update(detail=detail, rows=0)
        return venue,result
    assert all(len(row)==len(schema) and start*1000<=row[0]<stop*1000 for row in rows)
    assert all(b[0]>=a[0] for a,b in zip(rows,rows[1:]))
    books=[row for row in rows if row[1] and row[2]]
    trades=[trade for row in rows for trade in row[6]]
    assert all(trade[0] <= row[0] for row in rows for trade in row[6])
    assert books and all(0 < row[2][0][0] <= row[1][0][0] and
                         all(p>0 and a>0 for p,a in row[1]+row[2]) and
                         all(a[0]<b[0] for a,b in zip(row[1],row[1][1:])) and
                         all(a[0]>b[0] for a,b in zip(row[2],row[2][1:])) for row in books)
    assert all((len(row[1]) and len(row[2])) or row[6] for row in rows)
    tick=Decimal(str(detail["priceTick"]))
    vol_tick=Decimal(str(detail["volumeTick"]))
    def quote(row):
        return {"ms":row[0],"bid":str(tick*row[2][0][0]),"ask":str(tick*row[1][0][0]),
                "bid_amount":str(vol_tick*row[2][0][1]),"ask_amount":str(vol_tick*row[1][0][1]),"levels":[len(row[2]),len(row[1])]}
    result.update(detail=detail, rows=len(rows), books=len(books), trades=len(trades),
                  books_with_trades=sum(bool(row[6]) for row in books), first_depth=quote(books[0]),
                  last_depth=quote(books[-1]), max_book_gap_ms=max(b[0]-a[0] for a,b in zip(books,books[1:])),
                  last_update_ms=rows[-1][0], first_update_ms=rows[0][0],
                  count_distinct_minutes=len({row[0]//60000 for row in books}))
    return venue,result

with ThreadPoolExecutor(2) as pool:
    receipts=dict(pool.map(capture,["HTX","OKX"]))
report={"id":4807,"start_utc_seconds":start,"end_exclusive_utc_seconds":stop,
        "venue_ids_doc":"https://www.fmz.com/user-guide/backtesting-system/supported-languages-and-exchanges",
        "source":"https://q.fmz.com/data/history","receipts":receipts,"results":[]}
(root/"host-paired-receipts.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8",newline="\n")
print(json.dumps(report,indent=2))
