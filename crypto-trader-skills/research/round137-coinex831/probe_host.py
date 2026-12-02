from datetime import datetime
from hashlib import sha256
from pathlib import Path
import json
import sys
import requests

root = Path(__file__).resolve().parent
url = "https://q.fmz.com/data/history"
cap = 512*1024
docs = "https://www.fmz.com/user-guide/backtesting-system/supported-languages-and-exchanges"
common = dict(detail="true",round="true",feeder="local",event="feed",depth=3,custom=0)
def sec(iso):
    return int(datetime.fromisoformat(iso).timestamp())

st = sec("2021-04-15T03:59:56+00:00")
end = sec("2021-04-15T04:04:00+00:00")
warmup = sec("2021-04-15T03:08:00+00:00")
recent = sec("2026-12-01T00:00:00+00:00")
checks = [
    ("coinex-ethbch-ticks", "CoinEx", "ETH_BCH", 1000, st, end),
    ("coinex-ethbch-bars", "CoinEx", "ETH_BCH", 60000, warmup, end),
    ("coinex-btcusdt-recent-diagnostic", "CoinEx", "BTC_USDT", 60000, recent, recent+60),
    ("binance-btcusdt-historical-bar-control", "Binance", "BTC_USDT", 60000, warmup, end),
]
output_name = "coinex831-fmz-host-receipts.json"
if sys.argv[1:] == ["--additional"]:
    output_name = "coinex831-fmz-host-controls.json"
    older_recent = sec("2026-09-28T00:00:00+00:00")
    hitbtc = sec("2019-09-01T00:00:00+00:00")
    checks = [
        ("coinex-btcusdt-recent-ticks", "CoinEx", "BTC_USDT", 1000, recent, recent+60),
        ("coinex-btcusdt-september-bars", "CoinEx", "BTC_USDT", 60000, older_recent, older_recent+120),
        ("hitbtc-ethbch-variant-bars", "HitBTC", "ETH_BCH", 60000, hitbtc, hitbtc+120),
    ]
report = {"strategy_id":831,"source":"https://q.fmz.com/data/history",
          "fmz_exchange_ids_doc":docs,
          "scope":"April 15 CoinEx ETH/BCH quote-and-trade window plus completed-minute warmup and route controls",
          "receipts":{}, "results":[]}
for key,eid,symbol,period,start,to in checks:
    params = common | dict(eid=eid,symbol=symbol,period=period,trades=int(period==1000), **{"from":start,"to":to})
    try:
        with requests.get(url,params=params,timeout=(7,12),stream=True) as r:
            raw=r.raw.read(cap+1,decode_content=True)
            assert len(raw)<=cap
            entry=dict(url=r.url,http=r.status_code,bytes=len(raw),sha256=sha256(raw).hexdigest(),
                       retry_after=r.headers.get("Retry-After"))
        (root/(key+".body")).write_bytes(raw)
        try:
            result=json.loads(raw)
        except ValueError:
            entry["response"]=raw[:500].decode("utf8",errors="replace").strip()
        else:
            rows=result.get("data", [])
            entry.update(schema=result.get("schema"), detail=result.get("detail"), rows=len(rows),
                         first_row=rows[0] if rows else None,last_row=rows[-1] if rows else None)
            if entry["schema"]==["time","asks","bids","close","vol","position","trades"]:
                entry.update(books=sum(bool(x[1] and x[2]) for x in rows),trades=sum(len(x[6]) for x in rows))
    except requests.RequestException as error:
        entry=dict(error_type=type(error).__name__, error=str(error))
    report["receipts"][key]=entry
    print(key,entry.get("http"),entry.get("response"),entry.get("schema"),entry.get("rows"),flush=True)
    if entry.get("http")==429:
        break
(root/output_name).write_text(json.dumps(report,indent=2)+"\n",encoding="utf8",newline="\n")
