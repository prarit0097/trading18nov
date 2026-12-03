"""Independent named-column replay of official Binance BTCUSDT public aggregate trades."""
from collections import Counter
from datetime import datetime,timedelta,timezone
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys
from urllib.request import urlopen
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
SCRATCH=Path("F:/Trade-research-scratch/btc-prints")
CACHE=SCRATCH/"btc_print_check_cache"
FLOW=ROOT/"btc_print_flow.json.gz"
BASE="https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/"
PERIODS=(("nov11_20","2026-11-11"),("nov22_dec01","2026-11-22"))
NAMES=("agg_trade_id","price","quantity","first_trade_id","last_trade_id","transact_time","is_buyer_maker")


def digest(obj):
    return sha256(json.dumps(obj,separators=(",",":"),sort_keys=True).encode()).hexdigest()


def scaled(text,places):
    # Parse decimal text without floating point or truncation; trailing zero precision is benign.
    whole,_,frac=text.partition(b".")
    if len(frac)>places and frac[places:].strip(b"0"):raise ValueError("Unsupported nonzero precision")
    assert whole.isdigit() and (not frac or frac.isdigit())
    return int(whole)*10**places+int((frac+b"0"*places)[:places])


def reduce_day(date_,refresh=False):
    stamp=date_.strftime("%Y-%m-%d")
    name="BTCUSDT-aggTrades-"+stamp+".zip";zfile=SCRATCH/name
    public=CACHE/(name+".CHECKSUM")
    if not public.exists():
        with urlopen(BASE+name+".CHECKSUM",timeout=20) as response:raw=response.read()
        public.write_bytes(raw)
    expected,basename=public.read_text().split()
    assert basename.lstrip("*")==name and sha256(zfile.read_bytes()).hexdigest()==expected
    memo=CACHE/(name+".json.gz")
    implementation=sha256(Path(__file__).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    if memo.exists() and not refresh:
        item=json.loads(gzip.decompress(memo.read_bytes()))
        if item["sha256"]==expected and item["implementation"]==implementation:return item
    midnight=int(date_.timestamp());latest_agg=previous_time=None
    minutes={};count=0;id_gaps=0
    with ZipFile(zfile) as zip_:
        assert zip_.namelist()==[name[:-4]+".csv"]
        with zip_.open(zip_.namelist()[0]) as stream:
            header=next(stream).decode("utf-8-sig").strip().split(",")
            assert len(set(header))==len(header)
            ai,pi,qi,fi,li,ti,mi=(header.index(s) for s in NAMES)
            for line in stream:
                r=line.rstrip(b"\r\n").split(b",");a=int(r[ai]);f=int(r[fi]);l=int(r[li]);t=int(r[ti])
                assert f<=l and midnight*1000<=t<(midnight+86400)*1000
                if latest_agg is not None:
                    assert latest_agg<a and previous_time<=t
                    id_gaps+=a-latest_agg-1
                latest_agg,previous_time=a,t
                px=scaled(r[pi],1);qty=scaled(r[qi],3);buyer_maker=r[mi].lower()
                assert px>0 and qty>0 and buyer_maker in (b"true",b"false")
                clock=t//60000*60
                if clock not in minutes:minutes[clock]=[clock,px,px,0,0,0,0]
                bucket=minutes[clock];bucket[2]=px
                category=0 if qty>=1000 else 1
                bucket[3+category]+=px*qty*(1 if buyer_maker==b"false" else -1)
                bucket[5+category]+=1
                count+=1
    reduced=list(minutes.values())
    assert sum(r[5]+r[6] for r in reduced)==count
    item=dict(sha256=expected,implementation=implementation,minutes=reduced,raw_rows=count,id_gaps=id_gaps)
    memo.write_bytes(gzip.compress(json.dumps(item,separators=(",",":")).encode(),mtime=0))
    return item


def classify(t,tape):
    records=[tape.get(t-i*60) for i in (5,4,3,2)]
    if None in records:return "missing",None
    halves=(records[:2],records[2:])
    if any(sum(r[k] for r in half)<=0 for half in halves for k in (5,6)):return "missing_groups",None
    big=[sum(r[3] for r in h) for h in halves];small=[sum(r[4] for r in h) for h in halves]
    if big[0]*big[1]<=0:return "large",None
    if any(x*y>=0 for x,y in zip(big,small)):return "small",None
    if big[0]*(records[-1][2]-records[0][1])<=0:return "price",None
    return "signal",1 if big[0]>0 else -1


def raw_reduction(refresh=False,available=False):
    CACHE.mkdir(parents=True,exist_ok=True);days={};records={}
    for label,start in PERIODS:
        for n in range(10):
            date_=datetime.fromisoformat(start).replace(tzinfo=timezone.utc)+timedelta(days=n)
            if available and not (SCRATCH/("BTCUSDT-aggTrades-"+date_.date().isoformat()+".zip")).exists():continue
            item=reduce_day(date_,refresh)
            days[date_.date().isoformat()]={k:item[k] for k in ("sha256","raw_rows","id_gaps")}
            rows=item["minutes"]
            assert not records.keys()&{r[0] for r in rows};records.update((r[0],r) for r in rows)
    return records,days


if __name__=="__main__":
    data,days=raw_reduction("--refresh" in sys.argv,"--available" in sys.argv)
    print(len(days),"archives;",sum(d["raw_rows"] for d in days.values()),"source records;",
          len(data),"minutes;",sum(d["id_gaps"] for d in days.values()),"gap IDs")
    if len(days)==20:
        for label,start in PERIODS:
            left=int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp())
            checks=[classify(h+offset,data) for h in range(left,left+86400*10,3600) for offset in (300,1200,2100)]
            print(label,Counter(v for v,_ in checks))
