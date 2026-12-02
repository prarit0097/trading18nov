from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote, urlsplit
import json
import re
import requests
import sys

scratch=Path(__file__).resolve().parent
repo=Path(sys.argv[1])
cases=json.loads((repo/"round134-fxcm/round134-fxcm-chart-binding-evidence.json").read_bytes())["pinned_sources"]

def get(url,params=None):
    with requests.get(url,params=params,timeout=(8,15),stream=True) as response:
        raw=response.raw.read(2*1024*1024+1,decode_content=True)
        assert len(raw)<=2*1024*1024
        return raw,{"url":response.url,"status":response.status_code,"bytes":len(raw),"sha256":sha256(raw).hexdigest(),
                    "retry":response.headers.get("Retry-After")}

def task(item):
    ident,key=item
    p=unquote(urlsplit(key["pinned_source"]).path).split("/",4)[-1]
    api="https://api.github.com/repos/fmzquant/strategies/commits"
    raw,history=get(api,{"path":p,"per_page":100})
    found=[]
    if history["status"]==200:
        for c in json.loads(raw):
            found.append({"sha":c["sha"],"date":c["commit"]["author"]["date"],"message":c["commit"]["message"]})
    htm,seite=get(key["publication"])
    soup=htm.decode("utf8","replace")
    def counts(s):
        terms=("USOIL","NGAS","security(","request.security","FXCM:","TVC:","Futures_Binance","BTC_USDT",
               "backtest","sourceCode","strategyCode","__NUXT_DATA__","og:title","datePublished","dateModified")
        return {t:len(re.findall(re.escape(t),s,re.IGNORECASE)) for t in terms}
    seite["tokens"]=counts(soup)
    seite["created"]=(re.findall(r"Created:\s*([0-9:\- ]+)",soup) or [None])[0]
    (scratch/f"publisher-{ident}.html").write_bytes(htm)
    return ident,{"public_fmz_page":seite,"github_file":p,"github_history_receipt":history,
                  "revisions":found,"github_history_complete":history["status"]==200 and len(found)<100}
with ThreadPoolExecutor(2) as pool:
    observed=dict(pool.map(task,cases.items()))
(scratch/"public-source-receipts.json").write_text(json.dumps(observed,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
for ident,res in observed.items():
    print(ident,res["github_history_receipt"]["status"],res["revisions"],res["public_fmz_page"]["status"],res["public_fmz_page"]["tokens"])
