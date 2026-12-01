from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from urllib.parse import quote
from bs4 import BeautifulSoup
import json
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT=Path(__file__).resolve().parent
PUBLIC=ROOT/"public"
SOURCE_ID="345080"
FMZ="https://www.fmz.com"
DATES=("20220520201058","20220925110612","20230207144717","20230726054625",
       "20231128130647","20240805122719","20250124083747","20250210224139","20250426074842")
LINKED=(
    ("348791","20220520193248"),("344894","20220520204255"),("340988","20220520200749"),
    ("347942","20220521192434"),("345171","20220521175021"),("345172","20220520201722"),
    ("345171","20220925101718"),
)


def arch(ts,id):
    return f"https://web.archive.org/web/{ts}id_/{FMZ}/strategy/{id}"


SOURCES={f"{t}.html":arch(t,SOURCE_ID) for t in DATES}
SOURCES.update({f"companion-{i}-{t}.html":arch(t,i) for i,t in LINKED})
SOURCES.update({
    "native-2022-api-manual.html":"https://web.archive.org/web/20220516215757id_/https://www.fmz.com/bbs-topic/5447",
    "native-current-uppercase-reference.html":"https://www.fmz.com/syntax-guide/fun/global/uuid",
    "pinned-catalog.md":"https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/" +
                         quote("趋势马丁网格ver100策略仅供学习参考.md"),
    "native-capture-index.json":"https://web.archive.org/cdx/search/cdx?url=www.fmz.com/strategy/345080&output=json",
})


def fetch(item):
    n,u=item
    target=PUBLIC/n
    if target.exists():
        body=target.read_bytes()
    else:
        with requests.Session() as session:
            session.mount("https://",HTTPAdapter(max_retries=Retry(total=2,connect=2,read=2,
                backoff_factor=.4,status_forcelist=[429,500,502,503,504],allowed_methods=["GET"])))
            r=session.get(u,timeout=(8,15))
            r.raise_for_status()
            body=r.content
        target.write_bytes(body)
    return n,{"url":u,"size":len(body),"sha256":sha256(body).hexdigest()}


def main():
    PUBLIC.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        manifest=dict(pool.map(fetch,SOURCES.items()))
    for t in DATES:
        page=BeautifulSoup((PUBLIC/f"{t}.html").read_bytes(),"html.parser")
        data=page.select_one("pre")
        assert data and "top.brids" in data.get_text()
        (PUBLIC/f"{t}.js").write_bytes(data.get_text().encode("utf-8"))
    (ROOT/"native-archive-receipts.json").write_bytes((json.dumps(manifest,indent=2,sort_keys=True)+"\n").encode())
    print("Checked",len(manifest),"native, linked, API and catalogue public artifacts")


if __name__=="__main__":
    main()
