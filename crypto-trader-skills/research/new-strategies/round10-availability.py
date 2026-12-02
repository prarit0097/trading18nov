"""Test historical four-coin forced-order coverage on official public hosts."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
import gzip
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zipfile import ZipFile

COINS=("BTC","ETH","SOL","XRP")
S3="https://s3-ap-northeast-1.amazonaws.com/data.binance.vision/"
DATA="https://data.binance.vision/"
DELTA="https://cdn-ind.testnet.deltaex.org/v2/history/candles"
BYBIT="https://public.bybit.com/"


def get(url,count=None):
    req=Request(url,headers={"Range":f"bytes=0-{count-1}"} if count else {})
    with urlopen(req,timeout=20) as response:
        return response.read(count),response.status


def catalog(prefix,folders=False):
    params={"list-type":2,"prefix":prefix,"max-keys":1000}
    if folders:params["delimiter"]="/"
    seen=set();keys=[]
    while True:
        body,_=get(S3+"?"+urlencode(params))
        doc=ElementTree.fromstring(body)
        selector=".//{*}CommonPrefixes/{*}Prefix" if folders else ".//{*}Contents/{*}Key"
        keys.extend(e.text for e in doc.findall(selector))
        if doc.findtext("{*}IsTruncated")=="false":return keys
        nxt=doc.findtext("{*}NextContinuationToken")
        if not nxt or nxt in seen:raise ValueError("Incomplete bucket listing")
        seen.add(nxt);params["continuation-token"]=nxt


def files(coin):
    root=f"data/futures/cm/daily/liquidationSnapshot/{coin}USD_PERP/"
    keys=[k for k in catalog(root) if k.endswith(".zip")]
    dates=sorted(date.fromisoformat(k[-14:-4]) for k in keys)
    last=keys[-1];content,_=get(DATA+last);expected,_=get(DATA+last+".CHECKSUM")
    if sha256(content).hexdigest()!=expected.decode().split()[0]:raise ValueError("Publisher checksum mismatch")
    with ZipFile(BytesIO(content)) as archive:
        member,=archive.namelist()
        lines=archive.read(member).decode().splitlines()
    fields=lines[0].split(",")
    events=[dict(zip(fields,l.split(","))) for l in lines[1:]]
    if not events or any(e["side"] not in ("BUY","SELL") or int(e["time"])//86400000!=
                         (dates[-1]-date(1970,1,1)).days for e in events):raise ValueError("Unexpected dated event")
    return coin,dates,dict(files=len(dates),first=dates[0].isoformat(),last=dates[-1].isoformat(),
        last_url=DATA+last,checksum=sha256(content).hexdigest(),sample_headers=fields,
        last_file_rows=len(events),last_file_min_time_ms=min(int(e["time"]) for e in events))


def delta(q):
    symbol,start,end,res=q
    epoch=lambda d:int(datetime.combine(d,time(),tzinfo=timezone.utc).timestamp())
    url=DELTA+"?"+urlencode(dict(symbol=symbol,resolution=res,start=epoch(start),end=epoch(end)-1))
    raw,_=get(url);body=json.loads(raw);rows=body["result"]
    if body["success"] is not True or not isinstance(rows,list) or any(not epoch(start)<=r["time"]<epoch(end) for r in rows):
        raise ValueError("Unverified Delta window")
    return dict(symbol=symbol,start=start.isoformat(),end_exclusive=end.isoformat(),resolution=res,count=len(rows),
                positive_volume=sum(float(r["volume"])>0 for r in rows),response_sha256=sha256(raw).hexdigest())


def sample_bybit(item):
    coin,day=item;s=coin+"USDT";url=f"{BYBIT}trading/{s}/{s}{day}.csv.gz"
    b,status=get(url,65_536)
    with gzip.GzipFile(fileobj=BytesIO(b)) as zipped:
        header=zipped.readline().decode().strip().split(",")
        sample=dict(zip(header,zipped.readline().decode().strip().split(",")))
    if sample["symbol"]!=s or sample["side"] not in ("Buy","Sell"):raise ValueError("Bybit trade schema mismatch")
    return dict(file=url,status=status,header=header,range_sha256=sha256(b).hexdigest(),sample_timestamp=sample["timestamp"])


def audit():
    prefixes=[f"data/futures/{prod}/{span}/" for prod in ("um","cm") for span in ("daily","monthly")]
    with ThreadPoolExecutor(max_workers=4) as pool:
        families=dict(zip(prefixes,pool.map(lambda v:catalog(v,True),prefixes)))
        records=list(pool.map(files,COINS));all_days=set.intersection(*(set(d) for _,d,_ in records))
        first=min(min(d) for _,d,_ in records);last=max(max(d) for _,d,_ in records)+timedelta(days=1)
        daily=list(pool.map(delta,[(s+"USD",first,last,"1d") for s in COINS]))
        # One necessary basket leg suffices to disprove four-symbol overlap.
        # Cover the whole archive span using at most 1,440 five-minute slots per query.
        windows=[]
        while first<last:
            stop=min(last,first+timedelta(days=5));windows.append(("BTCUSD",first,stop,"5m"));first=stop
        exact=list(pool.map(delta,windows))
        control=date(2026,8,16)
        positive=list(pool.map(delta,[(s+"USD",control,control+timedelta(days=1),"5m") for s in COINS]))
        samples=list(pool.map(sample_bybit,[(s,f"2026-{m:02}-16") for s in COINS for m in (7,8,9)]))
    if not all(d["count"]>0 for d in positive):raise ValueError("Delta positive controls unavailable")
    links=re.findall(r'href=["\x27]([^"\x27]+)',get(BYBIT)[0].decode())
    return dict(binance_archive_families=families,binance_coinm={s:v for s,_,v in records},
        coinm_four_contract_common_zip_dates=len(all_days),coinm_first_common=min(all_days).isoformat(),
        coinm_last_common=max(all_days).isoformat(),delta_old_daily=daily,delta_old_btc_five_minute=exact,
        delta_old_btc_rows=sum(x["count"] for x in exact),delta_positive_controls=positive,
        bybit_public_root=links,bybit_trade_schema_checks=samples,
        limitations="Archive existence proves included snapshots only. Original local publication receipts are absent. Bybit ordinary trade records do not identify forced trades.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args();value=audit();args.out.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n",encoding="utf8")
