from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json
import requests
import pyarrow.parquet as pq

root = Path(__file__).resolve().parent
archive = "https://api.cryptohftdata.com/download?file="
dataset = "https://www.cryptohftdata.com/datasets/bybit-trades-data"
symbol_ids = {"BTCUSDT": 6162, "ETHUSDT": 6163}
windows = {
    "nominal": ("2026-12-02T07:30:00+00:00", "2026-12-02T08:00:00+00:00"),
    "catalogue": ("2026-12-02T07:29:59+00:00", "2026-12-02T07:59:59+00:00")
}

def read(item):
    symbol, hour = item
    path = f"bybit_spot/2026-12-02/{hour:02d}/{symbol}_trades.parquet"
    url = archive + path
    try:
        with requests.get(url, timeout=(4,8), stream=True) as response:
            if response.status_code != 200:
                return {"url":url,"status":response.status_code, "instrument":symbol, "hour":hour}, []
            content = response.raw.read(2_000_001,decode_content=True)
            if len(content) > 2_000_000 or content[:4] != b"PAR1" or content[-4:] != b"PAR1":
                raise ValueError("Invalid or oversized parquet")
            filename = root / f"{symbol}-{hour:02d}.parquet"
            filename.write_bytes(content)
            table = pq.read_table(filename, columns=["symbol","trade_time","trade_id","price","quantity"])
            rows = table.to_pylist()
            return {"url":url,"status":response.status_code,"instrument":symbol,"hour":hour,
                    "row_count":len(rows),"content_bytes":len(content),"sha256":sha256(content).hexdigest(),
                    "file":filename.name,"content_date":response.headers.get("Date")}, rows
    except (requests.RequestException, ValueError, OSError) as exc:
        return {"url":url,"instrument":symbol,"hour":hour,"error":type(exc).__name__}, []

def epoch_ms(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)

def iso_ms(ts):
    return datetime.fromtimestamp(ts/1000, timezone.utc).isoformat(timespec="milliseconds")

def decimal(v):
    return Decimal(str(v))

def summarize(rows, start, end):
    a,b = epoch_ms(start),epoch_ms(end)
    selected = sorted(((r["trade_time"],str(r["trade_id"]),decimal(r["price"]),decimal(r["quantity"]))
                       for r in rows if a <= r["trade_time"] < b), key=lambda r:(r[0],r[1]))
    if not selected:
        return {"count":0}
    min_price=min(x[2] for x in selected)
    max_price=max(x[2] for x in selected)
    total_qty=sum(x[3] for x in selected)
    return {"first_included_utc":iso_ms(selected[0][0]),"last_included_utc":iso_ms(selected[-1][0]),
            "count":len(selected),"unique_trade_ids":len({x[1] for x in selected}),
            "price_min":str(min_price),"price_max":str(max_price),
            "equal_trade_average":str(sum(x[2] for x in selected)/len(selected)),
            "quantity_weighted_average":str(sum(x[2]*x[3] for x in selected)/total_qty)}

def main():
    with ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(read,((s,h) for s in symbol_ids for h in (7,8))))
    proofs={}
    for s in symbol_ids:
        rows=[r for receipt,rr in records if receipt["instrument"]==s for r in rr]
        assert all(r["symbol"]==s for r in rows)
        proofs[s] = {label: {"start_utc":bounds[0],"end_utc":bounds[1],"inclusion":"start inclusive, end exclusive",**summarize(rows,*bounds)} for label,bounds in windows.items()}
    payload={"round":145,"ids":[6162,6163],"coverage":[
        [6162,"Pending · alternate public BTC fixing-window trade tape available","Anonymous CryptoHFTData Bybit spot trade tape for Dec 2, 07:00 UTC recovered. Trade extrema and mean diagnostics are public market evidence. The issuer sampling, product fixing and account credit remain unavailable."],
        [6163,"Pending · alternate public ETH fixing-window trade tape available","Anonymous CryptoHFTData Bybit spot trade tape for Dec 2, 07:00 UTC recovered. Trade extrema and mean diagnostics are public market evidence. The issuer sampling, product fixing and account credit remain unavailable."]],
        "results":[],"trade_archive_documentation":dataset,"source_scope":"Provider documents live venue spot executions in an hourly normalized archive. Uses millisecond trade_time, not connector receive time, and both adjacent files to include delayed prints when available. The published sample path uses derivative bybit; these captures explicitly use bybit_spot.",
        "method_limits":"These are unweighted and size-weighted public print averages, not the issuer's fixing. They carry no verified acceptance, order-specific charge, final credit, or funding account evidence.",
        "archives":[r for r,_ in records],"event_windows":proofs}
    (root / "bybit-alternate-fixing-tape-reproduced.json").write_text(json.dumps(payload,indent=2,ensure_ascii=True)+"\n",encoding="utf-8")
    print(json.dumps(payload,ensure_ascii=True,separators=(",",":")))
if __name__=="__main__":
    main()
