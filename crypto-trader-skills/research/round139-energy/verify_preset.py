from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote
import json, re, requests, sys

p=Path(__file__).resolve().parent
local=Path(sys.argv[1])
witnesses=json.loads((p/"public-source-receipts.json").read_bytes())
report_path=p/"energy-source-preset-r139.json"
cached=json.loads(report_path.read_bytes())["source_observations"] if report_path.exists() else {}

cfg_re=r"/\*backtest\s*\n(.*?)\*/"
code_re=r"(?ms)^\x60{3}[^\n]*\n[ \t]*(/\*backtest.*?)^\x60{3}[ \t]*\r?$"
security_re=r"(?m)^\w+\s*=\s*(?:request\.)?security\(\s*['\"]([^'\"]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]"
pin_refs={"1013":"368304b010df2a54a5dc8af6a7c238af568fd3221d459cd78cb143cffaf42219",
"2248":"214b356a2221021f5c4f85087c5c75c81384a8f7313a7d5fc49004d9426e1d0c",
"3845":"d2cb6ab96f7af90578cb38787eba29d3410872d191963e7bc992ca4136efb090",
"4021":"6a2514b6109866ad2b5bd44438222741c88f7e7e25355a0acdb9152001e46834"}
digest=lambda b:sha256(b).hexdigest()
def capture(url):
    with requests.get(url,timeout=(7,12),stream=True) as r:
        raw=r.raw.read(500001,decode_content=True)
        assert len(raw)<=500000
        return raw,{"url":r.url,"sha256":digest(raw),"bytes":len(raw),"status":r.status_code}
def summarize(code):
    code=code.replace("\r\n","\n")
    cfg=re.search(cfg_re,code,re.S)[1]
    rows={k:v.strip() for k,v in re.findall(r"(?m)^(\w+):\s*(.*)$",cfg)}
    rows["exchanges"]=json.loads(rows["exchanges"])
    assert rows["exchanges"]==[{"eid":"Futures_Binance","currency":"BTC_USDT"}]
    assert set(rows)=={"start","end","period","basePeriod","exchanges"}
    ref=re.findall(security_re,code)
    assert len(ref)==2 and ref[0][0]==ref[1][0] and ref[0][0] in ("USOIL","NGAS")
    assert [x[1] for x in ref]==["D","240"]
    assert "input.symbol" not in code and "request.data" not in code and "barmerge." not in code
    entries=re.findall(r"(?m)^strategy\.entry\(.*when=(\w+)\)",code)
    assert len(entries)==2
    assert all(re.search(r"(?m)^"+entry+r"\s*=.*daily_trigger.*h4_trigger",code) for entry in entries)
    return {"code_sha256":digest(code.encode("utf8")),"version":int(re.search(r"//@version=(\d+)",code)[1]),
            "chart":rows,"dependency":ref,"literal_reference_calls_unconditional":True,
            "input_count":len(re.findall(r"=\s*input\(",code)),"reference_provider_override":False}
def check(pair):
    ident,current=pair
    raw=(local/(ident+".md")).read_bytes()
    assert digest(raw)==pin_refs[ident]
    md=re.search(code_re,raw.decode("utf8").replace("\r\n","\n"))[1].strip()
    pin=summarize(md)
    old=[]
    for c in current["revisions"]:
        base="https://raw.githubusercontent.com/fmzquant/strategies/"
        url=base+c["sha"]+"/"+quote(current["github_file"],safe="/")
        cached_path=p/f"revision-{ident}-{c['sha'][:8]}.md"
        known=next((x for x in cached.get(ident,{}).get("all_public_github_file_revisions",[]) if x["sha"]==c["sha"]),None)
        if cached_path.exists() and known:
            data=cached_path.read_bytes()
            r={k:known[k] for k in ("url","sha256","bytes","status")}
            assert digest(data)==r["sha256"]
        else:
            data,r=capture(url)
        if r["status"]==200:
            cached_path.write_bytes(data)
            match=re.search(code_re,data.decode("utf8").replace("\r\n","\n"))
            if not match:
                old.append({**c,**r,"source_extracted":False})
            else:
                source=match[1].strip()
                old.append({**c,**r,**summarize(source),"source_extracted":True,"code_matches_pinned":source==md})
    html=(p/f"publisher-{ident}.html").read_bytes()
    assert digest(html)==current["public_fmz_page"]["sha256"]
    bs=BeautifulSoup(html,"html.parser")
    original=[tag.get_text().strip() for tag in bs.find_all("pre") if "/*backtest" in tag.get_text()]
    if not original:
        original=[tag.get_text().strip() for tag in bs.find_all("code") if "/*backtest" in tag.get_text()]
    creation=re.search(r"Created\s*:\s*([0-9-]+\s+[0-9:]+)",bs.get_text(" ",strip=True))
    return ident,{"pinned_document_sha256":digest(raw),"pinned_contract":pin,
                  "fmz_public_page":current["public_fmz_page"],"published_creation_as_displayed":creation[1] if creation else None,
                  "public_page_distinct_recovered_sources":len(set(original)),
                  "public_page_visible_excerpt_matches_pinned_prefix":bool(original) and all(md.startswith(x) for x in original),
                  "public_page_visible_excerpt_lines":[len(x.splitlines()) for x in original],
                  "all_public_github_file_revisions":old,"github_history_complete":current["github_history_complete"]}
with ThreadPoolExecutor(2) as pool:
    observations=dict(pool.map(check,witnesses.items()))
assert all(v["github_history_complete"] and len(v["all_public_github_file_revisions"])==2 and
           all(r.get("code_matches_pinned") for r in v["all_public_github_file_revisions"]) and
           v["public_page_visible_excerpt_matches_pinned_prefix"] and v["published_creation_as_displayed"]
           for v in observations.values())
report={"round":139,"strategy_ids":[1013,2248,3845,4021],"source_observations":observations,
 "fmz_request_docs":"https://www.fmz.com/doc/9293#requestsecurity",
 "fmz_explorer_later_documentation":"https://www.fmz.com/digest-topic/10373",
 "interpretation":"All four public presets execute Futures_Binance BTC_USDT. The energy symbol is a hard-coded signal context with no override, not the chart or an optional input. FMZ's 2024-02-26 Data Explorer integration article postdates all four authored windows, and none uses the documented explicit request.data integration. No original provider claim is inferred from current documentation, the mirror, or an FXCM/TradingView listing.",
 "scope":"Public current FMZ publication payload and dated public GitHub source revisions. No live accounts, current-feed equivalence, chart proxies or replay results.",
 "results":[]}
report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
for k,v in observations.items():
    print(k,v["published_creation_as_displayed"],v["public_page_distinct_recovered_sources"],v["public_page_visible_excerpt_matches_pinned_prefix"],[(r["date"],r.get("code_matches_pinned")) for r in v["all_public_github_file_revisions"]])
