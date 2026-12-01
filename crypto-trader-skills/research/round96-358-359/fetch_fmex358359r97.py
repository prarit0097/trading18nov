from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from urllib.parse import quote
from urllib.request import Request,urlopen
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parent
COMMITS={"recent":"7853bb2bf262c4567ac238d3552d97f0e50cb801",
         "initial":"276639d2f093ece1c8d933c9368b87985cbf2fdb",
         "reintroduced":"e66fc89c051f5f26aa04a0b563f11a0d06552566"}
def call(url,limit=20_000_000):
 req=Request(url,headers={"User-Agent":"fmex-source-review"})
 with urlopen(req,timeout=25) as response:
  data=response.read(limit+1)
 assert 0<len(data)<=limit
 return data
def tree(inp):
 name,rev=inp
 u=f"https://api.github.com/repos/fmzquant/strategies/git/trees/{rev}?recursive=1"
 data=call(u)
 records=json.loads(data)
 assert not records["truncated"]
 paths=[r for r in records["tree"] if r["type"]=="blob" and any(n in r["path"].lower() for n in ("fmex","fcoin","挖矿","解锁"))]
 return name,{"commit":rev,"tree_url":u,"tree_sha256":sha256(data).hexdigest(),
              "total_blob_count":sum(r["type"]=="blob" for r in records["tree"]),"candidate_markdown":[r for r in paths if r["path"].endswith(".md")]}
def body(inp):
 rev,row=inp
 url=f"https://raw.githubusercontent.com/fmzquant/strategies/{rev}/"+quote(row["path"])
 data=call(url,400_000)
 check=sha256(data).hexdigest()
 filename="scan-"+row["sha"]+".md"
 (ROOT/filename).write_bytes(data)
 return row|{"url":url,"sha256":check,"file":filename}
if __name__=="__main__":
 with ThreadPoolExecutor(5) as pool:
  trees=dict(pool.map(tree,COMMITS.items()))
 rows={}
 for k,t in trees.items():
  for r in t["candidate_markdown"]:
   rows[r["sha"]]=(t["commit"],r)
 with ThreadPoolExecutor(8) as pool:
  candidates=list(pool.map(body,rows.values()))
 pages={}
 for id in (5834,5843,5857,171560,171042):
  url=f"https://www.fmz.com/"+("digest-topic/" if id<10_000 else "strategy/")+str(id)
  data=call(url,3_000_000)
  file=f"pub-{id}.html"
  (ROOT/file).write_bytes(data)
  pages[id]={"url":url,"sha256":sha256(data).hexdigest(),"file":file}
 result={"trees":trees,"deduplicated_candidate_sources":candidates,"public_articles":pages}
 (ROOT/"fmex-source-scan-r97.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
 print([(k,t["total_blob_count"],len(t["candidate_markdown"])) for k,t in trees.items()],len(candidates))

