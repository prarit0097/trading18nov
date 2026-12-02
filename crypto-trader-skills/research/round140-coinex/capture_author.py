from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import requests,json

p=Path(__file__).resolve().parent
urls={
    "profile":"https://www.fmz.com/user/d3ab2e79bedfc750ac2cc4394e71732f",
    "commentary-2019":"https://www.fmz.com/digest-topic/4050",
    "mirror-2019":"https://www.quantinfo.com/Article/View/2264.html",
    "publisher-screenshot":"https://www.fmz.com/upload/asset/6e5b63a718dca9260352.png?width=1300",
    "mirror-history":"https://api.github.com/repos/fmzquant/strategies/commits",
}
def get(item):
    name,url=item
    params={"path":"RSI统计套利策略.md","per_page":100} if name=="mirror-history" else None
    with requests.get(url,params=params,timeout=(6,12),stream=True) as r:
        raw=r.raw.read(2*1024*1024+1,decode_content=True)
        assert len(raw)<=2*1024*1024
        item={"url":r.url,"http":r.status_code,"content_type":r.headers.get("content-type"),
              "sha256":sha256(raw).hexdigest(),"bytes":len(raw)}
    fname=name+(".png" if name=="publisher-screenshot" else ".body")
    (p/fname).write_bytes(raw)
    item["file"]=fname
    return name,item
with ThreadPoolExecutor(2) as pool:
    raw=dict(pool.map(get,urls.items()))
(p/"publisher-receipts.json").write_text(json.dumps(raw,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
print({k:(v["http"],v["bytes"]) for k,v in raw.items()})
