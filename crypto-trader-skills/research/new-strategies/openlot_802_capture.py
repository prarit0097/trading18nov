"""Public receipt capture for the registered 802 fixed-size transfer. No account client."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlencode
from urllib.request import urlopen,Request
import gzip,json,os,time

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/openlot-802")
NAMES=("BTCUSD","ETHUSD","SOLUSD","XRPUSD","DOGEUSD")
BASE={"demo":"https://cdn-ind.testnet.deltaex.org/v2/","production":"https://api.india.delta.exchange/v2/"}
PERIODS={"nov04_10":("2026-11-04","2026-11-11"),"nov21_27":("2026-11-21","2026-11-28")}
REG=ROOT/"openlot_802_protocol.md"
def utc(s):return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())
def publish_bytes_once(path, data):
    """Publish one complete receipt, or keep a concurrent writer's first receipt."""
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            temporary = Path(temp.name)
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        try:
            os.link(temporary, path)
        except FileExistsError:
            return False
        return True
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def recorded_result(raw):
    data = json.loads(raw)
    if not isinstance(data, dict) or not data.get("success") or "result" not in data:
        raise ValueError("public response failed")
    return data["result"], sha256(raw).hexdigest()


def get(url):
    cache=CACHE/(sha256(url.encode()).hexdigest()+".gz")
    for attempt in range(4):
        try:
            if cache.exists():raw=gzip.decompress(cache.read_bytes())
            else:
                with urlopen(Request(url,headers={"User-Agent":"market-history-research/1"}),timeout=12) as resp:raw=resp.read()
                result = recorded_result(raw)
                if publish_bytes_once(cache, gzip.compress(raw,mtime=0)):
                    return result
                raw = gzip.decompress(cache.read_bytes())
            return recorded_result(raw)
        except (OSError,EOFError,KeyError,ValueError) as err:
            if cache.exists() or attempt==3:return None,type(err).__name__
            time.sleep(.5*(attempt+1))
def jobs():
    for v,base in BASE.items():
        for s in NAMES:yield v,"meta",s,0,base+"products/"+s
        for a,b in PERIODS.values():
            for tf,names,start in (("5m",NAMES,utc(a)-172800),("1m",(*NAMES,*("MARK:"+s for s in NAMES)),utc(a)-3600)):
                if tf=="5m" and v!="production":continue
                for interval in range(start,utc(b),86400):
                    end=min(interval+86400,utc(b))
                    for s in names:
                        yield v,tf,s,interval,base+"history/candles?"+urlencode(dict(symbol=s,resolution=tf,start=interval,end=end-1))
def main():
    CACHE.mkdir(exist_ok=True,parents=True)
    items=list(jobs())
    def fetch(j):
        v,tf,s,a,url=j;data,digest=get(url)
        return dict(v=v,tf=tf,s=s,start=a,url=url,hash=digest,count=None if data is None else (1 if tf=="meta" else len(data)))
    with ThreadPoolExecutor(6) as pool:manifest=list(pool.map(fetch,items))
    p=ROOT/"openlot_802_receipts.json.gz";p.write_bytes(gzip.compress(json.dumps(manifest,sort_keys=True,separators=(",",":")).encode(),mtime=0))
    print(len(manifest),sum(v["count"] is None for v in manifest),p.stat().st_size)
if __name__=="__main__":main()
