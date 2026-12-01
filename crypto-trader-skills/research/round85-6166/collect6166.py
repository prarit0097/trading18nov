"""Download the confirmed public BTC-USDT index windows for an illustrative autocall study."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, UTC
from pathlib import Path
from threading import local
from time import sleep
import json
import requests

ROOT = Path(__file__).resolve().parent
DIR = ROOT/"okx-observation-inputs"
DIR.mkdir(exist_ok=True)
HOSTS = ("https://tr.okx.com","https://eea.okx.com")
ENDPOINT = "/api/v5/market/history-index-candles"
DAY0 = date(2026,9,2)
N_DAYS = 91
STATE = local()


def millis(d,h,m):
    return int(datetime(d.year,d.month,d.day,h,m,tzinfo=UTC).timestamp())*1000


def session():
    if not hasattr(STATE,"client"):
        STATE.client = requests.Session()
    return STATE.client


def get_raw(host,d):
    q = {"instId":"BTC-USDT","bar":"1m","before":millis(d,7,29),"after":millis(d,8,1),"limit":40}
    last = None
    for pause in (0,1,2):
        if pause:
            sleep(pause)
        try:
            r = session().get(host+ENDPOINT, params=q, timeout=10)
            r.raise_for_status()
            obj = r.json()
            assert obj["code"]=="0" and len(obj["data"])==31
            return {"request_url":r.url,"response":obj}
        except (requests.RequestException,ValueError,AssertionError) as error:
            last = error
    raise RuntimeError(f"Public window {d} from {host} failed: {last}")


def collect(d):
    path = DIR/f"{d.isoformat()}.json"
    if path.is_file():
        return
    first,second = (get_raw(host,d) for host in HOSTS)
    a,b = [sorted(z["response"]["data"],key=lambda r:int(r[0])) for z in (first,second)]
    assert a==b
    assert [int(r[0]) for r in a]==list(range(millis(d,7,30),millis(d,8,1),60_000))
    assert all(r[-1]=="1" for r in a)
    path.write_text(json.dumps([first,second],separators=(",",":"))+"\n",encoding="utf8")


def main():
    with ThreadPoolExecutor(max_workers=5) as pool:
        for i,_ in enumerate(pool.map(collect,[DAY0+timedelta(days=i) for i in range(N_DAYS)]),1):
            if i%15==0 or i==N_DAYS:
                print(f"{i} confirmed two-host daily trading windows",flush=True)


if __name__=="__main__":
    main()
