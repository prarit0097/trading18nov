from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode, quote
from bs4 import BeautifulSoup
import json,re,requests,sys

p=Path(__file__).resolve().parent
study=Path(sys.argv[1])
repo=Path(sys.argv[2])
pins=(study/"round109/coinex831/source831.md").read_bytes()
def sha(raw):
    return sha256(raw).hexdigest()
assert sha(pins)=="6e961cda6ce0aff8ebce453c43fb5be201d0602ad68b5265c22be06fa242e27f"
receipts=json.loads((p/"publisher-receipts.json").read_bytes())
def staged(name):
    record=receipts[name]
    raw=(p/record["file"]).read_bytes()
    assert sha(raw)==record["sha256"]
    return raw
profile=BeautifulSoup(staged("profile"),"html.parser").get_text(" ",strip=True)
profile_counts={k:int(re.search(r"\b"+k+r"\s+(\d+)\b",profile)[1]) for k in ("Digest","Topics","Strategies","Lives")}
assert profile_counts=={"Digest":0,"Topics":0,"Strategies":1,"Lives":0}
def article(name):
    doc=BeautifulSoup(staged(name),"html.parser")
    links=[x.get("href") for x in doc.find_all("a")]
    assert "https://www.fmz.com/strategy/157366" in links
    matches=[t.get("src") for t in doc.find_all("img") if "6e5b63a718dca9260352.png" in str(t.get("src"))]
    assert len(matches)==1
    return matches[0]
ref1,ref2=article("commentary-2019"),article("mirror-2019")
image=staged("publisher-screenshot")
assert image.startswith(b"\x89PNG\r\n\x1a\n")
assert len(image)==62702

def source(raw):
    s=raw.decode("utf8").replace("\r\n","\n")
    match=re.search(r"(?ms)^\x60{3}[ \t]*(?:javascript|js)?[ \t]*\n(.*?)^\x60{3}[ \t]*$",s)
    assert match
    return match[1].strip()
code=source(pins)
assert re.search(r"\b_C\(exc_obj\.GetRecords\)",code)
assert not re.search(r"/\*backtest|GetPeriod\(|SetPeriod\(|(?:^|[^A-Za-z0-9_])\$\.",code,re.M)
assert "records.length<=50" in code
maps={k:re.search(r"\bvar "+k+r"\s*=\s*\{([^}]+)\}",code)[1] for k in ("price_n","num_n","minest_buy","minest_sell")}
keys={k:set(re.findall(r"(\w+)\s*:",v)) for k,v in maps.items()}
assert all(x==keys["price_n"] for x in keys.values())
assert not {"BTC_USD","ETH_BTC","BSV_BTC"} & keys["price_n"]
commits=json.loads(staged("mirror-history"))
assert len(commits)==2
base="https://raw.githubusercontent.com/fmzquant/strategies/"
queries={
    "author-short-https-www": "https://archive.org/wayback/available?"+urlencode({"url":"https://www.pcclean.io/8cut","timestamp":"20190716"}),
    "southxchange-partner-notice": "https://putincoin.org/southxchange-closing-putincoin-drops-new-exchange-coming/",
    **{f"revision-{c['sha'][:8]}":base+c["sha"]+"/"+quote("RSI统计套利策略.md") for c in commits},
}
def fetch(pair):
    name,url=pair
    try:
        with requests.get(url,timeout=(6,9),stream=True) as r:
            raw=r.raw.read(900001,decode_content=True)
            assert len(raw)<=900000
            x={"url":r.url,"status":r.status_code,"sha256":sha(raw),"bytes":len(raw)}
        (p/(name+".body")).write_bytes(raw)
        if name.startswith("revision-") and x["status"]==200:
            c=source(raw)
            x.update(code_sha256=sha(c.encode("utf8")),matches_pin=c==code,
                     backtest_header="/*backtest" in c,has_getrecords_default="var records = _C(exc_obj.GetRecords);" in c)
        if name.startswith("author-short") and x["status"]==200:
            x["archive_response"]=json.loads(raw)
        if name=="southxchange-partner-notice" and x["status"]==200:
            t=BeautifulSoup(raw,"html.parser").get_text(" ",strip=True)
            x["states_trading_end_jan15"]=bool(re.search(r"15th of January.*quit business",t))
        return name,x
    except requests.RequestException as e:
        return name,{"url":url,"error":type(e).__name__}

with ThreadPoolExecutor(2) as pool:
    additions=dict(pool.map(fetch,queries.items()))
for c in commits:
    a=additions[f"revision-{c['sha'][:8]}"]
    a["commit_date"]=c["commit"]["author"]["date"]
    a["commit_sha"]=c["sha"]
    assert a["matches_pin"] and not a["backtest_header"] and a["has_getrecords_default"]
catalogue=(study/"round115/fmex/kaiko-venue-reference.body").read_bytes()
data=json.loads(catalogue)
data=data.get("data") if isinstance(data,dict) else data
sx=next(r for r in data if r["code"]=="sxha")
assert sx["name"]=="SouthXchange"
prior=json.loads((repo/"fmz-round70-831-bch-archive-report.json").read_bytes())
walk=[prior]
while walk:
    x=walk.pop()
    if isinstance(x,dict) and "other_ethbch_venues" in x:
        m=next(m for m in x["other_ethbch_venues"] if m["exchange_code"]=="sxha")
        break
    if isinstance(x,dict): walk.extend(x.values())
    if isinstance(x,list): walk.extend(x)
else: raise AssertionError("prior exchange instrument receipt not found")
assert m["base_asset"]=="eth" and m["quote_asset"]=="bch"
report={"round":140,"id":831,"strategy_pinned_sha256":sha(pins),"normalized_js_sha256":sha(code.encode("utf8")),
        "source_defaults":{"eligible_symbols":sorted(keys["price_n"]),"warmup_minimum":51,"order_wait_ms":120000,
                           "price_and_amount_precision":8,"quote_treasury_bch":1,"max_positions":4,"RSI_entry_period":6,"ATR_period":20,
                           "timeframe_bound_in_code":False,"exchange_bound_in_code":False,"companion_template_reference":False},
        "author_public_profile_counts":profile_counts,
        "example_figure":{"fmz_article_creation_display":"2019-07-18 16:21:42","mirror_publication_display":"2019-10-26",
                           "fmz_asset":ref1,"mirror_asset":ref2,"image_sha256":sha(image),
                           "visually_verified_title":"BITFINEX:BTCUSD, 60","purpose":"The article labels this preceding screenshot as a generic BTC RSI example. The article's 4-hour and daily RSI advice precedes its separate link to quant777; the BTC_USD symbol is absent from the pinned sizing dictionaries."},
        "other_market":{"catalogue_url":"https://reference-data-api.kaiko.io/v1/exchanges","catalogue_sha256":sha(catalogue),
                        "exchange":sx,"instrument":m,"official_current_fmz_exchange_index":"https://www.fmz.com/syntax-guide/exchanges",
                        "scope":"The source dictionary can select ETH_BCH. No author-linked SouthXchange preset or native FMZ adapter was identified. This venue's trading ended in January 2024."},
        "receipts":receipts|additions,"results":[]}
(p/"round140-831-source-settings.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
print(json.dumps({k:v for k,v in additions.items()},ensure_ascii=False))
