from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
import requests

p=Path(__file__).resolve().parent
api="https://archive.softwareheritage.org/api/1"
origin="https://github.com/fmzquant/strategies"
items={
    "official-origin":f"{api}/origin/{origin}/get/",
    "official-visits":f"{api}/origin/{origin}/visits/?per_page=5",
    "nearby-2021-revision":f"{api}/revision/0266943430b105e721102c86baf5eaa86895e40d/",
    "nearby-2023-revision":f"{api}/revision/9e5ffa14ef85b9cfdd3c457b24fec42a81b692d2/",
    "dated-doc-control":f"{api}/revision/f1b94134a4b879bc55c3dacdb496690c8ebdc03f/",
}
def get(item):
    k,url=item
    try:
        with requests.get(url,timeout=(6,10),headers={"Accept":"application/json"},stream=True) as r:
            raw=r.raw.read(512*1024+1,decode_content=True)
            assert len(raw)<=512*1024
            x={"url":r.url,"status":r.status_code,"bytes":len(raw),"sha256":sha256(raw).hexdigest(),
               "content_type":r.headers.get("Content-Type"),"retry_after":r.headers.get("Retry-After")}
        (p/(k+".body")).write_bytes(raw)
        try:
            j=json.loads(raw)
        except ValueError:
            h=raw.lower()
            x["access_page_type"]="proof-of-work access check" if b"anubis" in h or b"making sure you" in h else "non-JSON"
        else:
            if k.endswith("revision") or k.endswith("control"):
                x["payload"]={k:j[k] for k in ("id","date","directory","directory_url","parents","exception","reason") if k in j}
            else:
                x["payload"]=j
        return k,x
    except requests.RequestException as e:
        return k,{"url":url,"error":type(e).__name__}
with ThreadPoolExecutor(2) as pool:
    found=dict(pool.map(get,items.items()))
(p/"software-heritage-receipts.json").write_text(json.dumps(found,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
for name,row in found.items():
    print(name,{k:row[k] for k in ("status","access_page_type","payload","error") if k in row})
