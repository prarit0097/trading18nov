from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import gzip
import json

root=Path(__file__).resolve().parent
date="2021-11-01"
jobs=[("depth-and-trades",0,4,("bookTicker","depth","depthSnapshot","trade")),
      ("depth-continuity",4,10,("depth","depthSnapshot")),
      ("depth-continuity",14,10,("depth","depthSnapshot")),
      ("depth-continuity",24,6,("depth","depthSnapshot")),
      ("depth-and-trades",30,5,("bookTicker","depth","depthSnapshot","trade"))]
def pull(job):
    name,offset,minutes,channels=job
    filters=[{"channel":channel,"symbols":["ethusdt"]} for channel in channels]
    url="https://api.tardis.dev/v1/data-feeds/binance-futures?"+urlencode(
        {"from":date,"offset":offset,"sliceSize":minutes,"filters":json.dumps(filters,separators=(",",":"))})
    with urlopen(Request(url,headers={"Accept-Encoding":"gzip"}),timeout=18) as res:
        limit=5_000_000
        wire=res.read(limit+1)
        assert res.status==200 and len(wire)<=limit
        raw=gzip.decompress(wire)
        transitions={}
        for line in raw.splitlines():
            if not line:continue
            stamp,value=line.split(b" ",1)
            channel=json.loads(value)["stream"]
            if channel not in transitions: transitions[channel]=[0,stamp.decode(),stamp.decode()]
            transitions[channel][0]+=1
            transitions[channel][-1]=stamp.decode()
        target=root/f"4629-{offset:02d}-{name}.gz"
        target.write_bytes(wire)
        return {"url":url,"name":target.name,"wire_bytes":len(wire),"raw_bytes":len(raw),
                "raw_sha256":sha256(raw).hexdigest(),"wire_sha256":sha256(wire).hexdigest(),
                "channels":transitions}
with ThreadPoolExecutor(max_workers=5) as pool:
    rec=list(pool.map(pull,jobs))
print(json.dumps(rec,indent=2))
root.joinpath("4629-native-receipts.json").write_text(json.dumps(rec,indent=2)+"\n",encoding="utf-8")

