from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import json

p=Path(__file__).resolve().parent
paths=(
 "www.fmz.com/dist/robot_linux_amd64.tar.gz",
 "q.fmz.com/dist/robot_linux_amd64.tar.gz",
 "q.fmz.net/dist/robot_linux_amd64.tar.gz",
 "www.fmz.cn/dist/robot_linux_amd64.tar.gz",
 "www.fmz.com/dist/robot_windows_amd64.zip",
 "www.fmz.com/robot/367613",
 "www.fmz.com/strategy/322094",
)
def probe(issuer):
    query="https://archive.org/wayback/available?"+urlencode({"url":issuer,"timestamp":"20211101"})
    try:
        with urlopen(Request(query),timeout=12) as resp: raw=resp.read(100_000)
        return {"target":issuer,"query":query,"response_sha256":sha256(raw).hexdigest(),"body":json.loads(raw)}
    except OSError as e:
        return {"target":issuer,"query":query,"error":str(e)}
with ThreadPoolExecutor(max_workers=7) as pool:
    result=list(pool.map(probe,paths))
p.joinpath("4629-host-archive-probes.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
for r in result:
    print(r["target"],r.get("body",{}).get("archived_snapshots"),r.get("error"))

