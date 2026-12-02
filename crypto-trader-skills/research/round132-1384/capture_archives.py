from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.request import Request,urlopen
import json

p=Path(__file__).resolve().parent
receipts=json.loads(p.joinpath("1384-capture-receipts.json").read_bytes())
def capture(key):
    probe=receipts["probe:"+key]["discovery"]["archived_snapshots"]["closest"]
    stamp=probe["timestamp"]
    initial=probe["url"].split("/"+stamp+"/",1)[1]
    url=f"https://web.archive.org/web/{stamp}id_/{initial}"
    with urlopen(Request(url,headers={"User-Agent":"Public historical listing research"}),timeout=18) as r:
        body=r.read(4_000_001)
        status=r.status
        final=r.url
    assert status==200 and len(body)<4_000_001
    name=key.rsplit("/",1)[-1].replace("?","")
    p.joinpath(name+"-"+stamp+".body").write_bytes(body)
    return key,dict(url=url,final_url=final,file=name+"-"+stamp+".body",bytes=len(body),sha256=sha256(body).hexdigest())
keys=[name.removeprefix("probe:") for name,response in receipts.items()
      if name.startswith("probe:") and response.get("discovery",{}).get("archived_snapshots",{}).get("closest")]
with ThreadPoolExecutor(max_workers=8) as pool:
    result=dict(pool.map(capture,keys))
p.joinpath("1384-archive-bodies.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
for name,item in result.items():print(name,item)

