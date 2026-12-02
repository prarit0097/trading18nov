"""Observe publication relative to the exchange clock, independently of trading slots."""
import argparse
import json
from pathlib import Path
import time
from urllib.parse import urlencode
from urllib.request import urlopen
from concurrent.futures import ThreadPoolExecutor

from round6_live import BINANCE, PATHS, SYMBOLS, digest, save, utc


def fetch(path, params):
    url=BINANCE+path+("?" + urlencode(params) if params else "")
    started=time.time()
    with urlopen(url,timeout=8) as r:
        payload=json.load(r)
    return dict(url=url,started=started,received=time.time(),payload=payload,rows_sha256=digest(payload))


def latest(s,k):
    params={"symbol":s+"T","limit":1,"interval" if k=="kline" else "period":"5m"}
    return fetch(PATHS[k],params)


def observe():
    before=fetch("/fapi/v1/time",{})
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs={(s,k):pool.submit(latest,s,k) for s in SYMBOLS for k in PATHS}
        rows={s+"/"+k:j.result() for (s,k),j in jobs.items()}
    after=fetch("/fapi/v1/time",{})
    # Account for a cached time endpoint by anchoring each remote time to local receipt.
    for clock in (before,after):
        if abs(clock["payload"]["serverTime"]/1000-clock["received"])>3:
            raise ValueError("Binance clock bracket stale relative to UTC")
    end=max(after["payload"]["serverTime"]/1000,after["received"])
    for key,item in rows.items():
        row=item["payload"][0]
        stamp=(row[0] if key.endswith("/kline") else row["timestamp"])/1000
        item.update(label_utc=utc(stamp),label_age_at_local_receipt=item["received"]-stamp,
                    arrived_before_labeled_forward_5m_closed=end<stamp+300)
    return dict(before=before,after=after,latest=rows)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("output",type=Path)
    output=parser.parse_args().output
    if output.exists():
        raise ValueError("Choose a new evidence path")
    save(output,observe())
