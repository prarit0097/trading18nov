from datetime import datetime
from hashlib import sha256
import json
import re
from bs4 import BeautifulSoup
from stage_5462_r93 import ROOT, PUBLIC, DATES, LINKED

FEB="5eb778721a8c2864d233baebba74c981a4d936288aef576601f3046f8c860b12"
JUL="763036d5e4dd0fdf02604c95a37c358b0f8c893b7aa3ae5312345576243d8e60"
PINNED="39c29783036482360dccb096040c988c976e4c92ee83bc63d0a0bd413256fdda"
WRAPPERS={"Buy","BuyClose","Sell","SellClose"}
AUTHOR_URL="https://www.fmz.com/strategy/345080"
UUID_URL="https://www.fmz.com/syntax-guide/fun/global/uuid"
DECLARATION=re.compile(r"\b(?:function|let|const|var)\s+uuid\b")


def load(path):
    return json.loads(path.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def strip_attribution_header(source):
    return "\n".join(line.rstrip() for line in source.splitlines()
                     if not line.lstrip().startswith("* @Last Modified by:")).strip()


def snapshot(t):
    src=PUBLIC / (t+".js")
    html=PUBLIC / (t+".html")
    data=src.read_text(encoding="utf-8")
    lower_uses=len(re.findall(r"\buuid\s*\(\s*16\s*\)",data))
    has_binding=bool(DECLARATION.search(data))
    assert not has_binding
    return {
        "capture_utc": datetime.strptime(t,"%Y%m%d%H%M%S").isoformat()+"Z",
        "source_bytes":src.stat().st_size,
        "html_sha256":digest(html),
        "extracted_source_sha256":digest(src),
        "source_except_attribution_executable_sha256":sha256(strip_attribution_header(data).encode()).hexdigest(),
        "lowercase_uuid_16_calls":lower_uses,
        "lowercase_binding_definition_observed":has_binding,
        "native_market_trade_wrapper": bool(re.search(r"\bexchange\.Buy\(",data)),
    }


def publication_lineage(receipts):
    archive_index=load(PUBLIC/"native-capture-index.json")
    archive_times={r[1] for r in archive_index[1:] if r[4]=="200"}
    assert set(DATES)<=archive_times
    doc=PUBLIC/"pinned-catalog.md"
    assert digest(doc)==PINNED
    original=doc.read_text(encoding="utf-8")
    fence=chr(96)*3
    engine=original.split(fence+" javascript\n",1)[1].split("\n"+fence,1)[0].rstrip()
    assert sha256((engine+"\n").encode()).hexdigest()==JUL
    archived={t:dict(snapshot(t),url=receipts[t+".html"]["url"]) for t in DATES}
    assert archived[DATES[0]]["extracted_source_sha256"]==FEB
    assert archived[DATES[0]]["lowercase_uuid_16_calls"]==0
    assert all(archived[t]["extracted_source_sha256"]==JUL for t in DATES[1:7])
    normalized=archived[DATES[1]]["source_except_attribution_executable_sha256"]
    assert all(archived[t]["source_except_attribution_executable_sha256"]==normalized for t in DATES[1:])
    assert all(archived[t]["lowercase_uuid_16_calls"]==4 for t in DATES[1:])
    return archived


def companions(receipts):
    found=[]
    for ID,t in LINKED:
        n=f"companion-{ID}-{t}.html"
        page=BeautifulSoup((PUBLIC/n).read_bytes(),"html.parser")
        code=page.select_one("pre")
        assert code
        raw=code.get_text()
        has_helper=bool(DECLARATION.search(raw))
        assert not has_helper
        common="top.brids" in raw
        found.append({
            "strategy_id":int(ID),"url":receipts[n]["url"],"has_shared_author_header":common,
            "source_sha256":sha256(raw.encode()).hexdigest(),"lowercase_uuid_declared":has_helper,
            "client_order_id_parameter_count":raw.count("newClientOrderId"),
            "raw_html_sha256":receipts[n]["sha256"],
        })
    assert sum(r["has_shared_author_header"] for r in found)==3
    return found


def original_reader_report(receipts):
    n="20250426074842.html"
    soup=BeautifulSoup((PUBLIC/n).read_bytes(),"html.parser")
    js=soup.find("script",type="application/ld+json")
    assert js
    record=json.loads(js.get_text())
    comment=next(v for v in record["comment"] if v["datePublished"]=="2022-02-25T20:47:35Z")
    assert "main:961:28" in comment["text"] and "GET" in comment["text"] and "to int" in comment["text"]
    feb=(PUBLIC/"20220520201058.js").read_text(encoding="utf-8").splitlines()
    jul=(PUBLIC/"20220925110612.js").read_text(encoding="utf-8").splitlines()
    assert '"GET", "/fapi/v1/positionSide/dual"' in feb[961]
    assert '"GET", "/fapi/v1/positionSide/dual"' in jul[1074]
    return {
        "earlier_reader_comment_timestamp":comment["datePublished"],
        "visible_error_summary":"The comment reports a TypeError converting the method GET to an integer and identifies main:961:28.",
        "preserved_in_native_snapshot":receipts[n]["url"],
        "matching_candidate_in_earlier_source_1_based":962,
        "same_hedge_mode_query_in_pinned_july_source_1_based":1075,
        "boundary":"One reader report. It gives neither exchange state nor host version, and may have used different source formatting or execution mode. The adjacent source call is a likely line-offset match, not an independently reproduced native failure. It is separate from the July no-helper failure.",
    }


def wrapper_audit():
    p=ROOT/"r93-wrapper-binding.json"
    info=load(p)
    assert info["source_sha256"]==JUL
    assert info["case_count"]==len(info["cases"])==16
    keys={(r["wrapper"],r["symbol"],r["uppercase_binding_present"]) for r in info["cases"]}
    assert keys=={(w,s,b) for w in WRAPPERS for s in ("BTCUSDT","ETHUSDT") for b in (False,True)}
    assert all(r["error"]=={"name":"ReferenceError","message":"uuid is not defined"}
               and r["transport_calls"]==r["uppercase_calls"]==0 for r in info["cases"])
    return {**info,"sidecar_sha256":digest(p),
            "boundary":"Only the four exact archived order wrappers and their original broker-variable declaration enter an isolated JavaScript realm. The exchange is a transport that fails if called. The uppercase binding is an inert control. No platform account, venue, credential or actual order is involved."}


def main():
    receipt=load(ROOT/"native-archive-receipts.json")
    for n,r in receipt.items():
        assert digest(PUBLIC/n)==r["sha256"]
    docname="native-current-uppercase-reference.html"
    manual=" ".join(BeautifulSoup((PUBLIC/docname).read_bytes(),"html.parser").stripped_strings)
    assert "UUID()" in manual and "only supported in live trading" in manual
    result={
        "id":5462,
        "title":"FMZ 345080 exact July trend Martingale grid",
        "coverage":[[5462,"Pending · native snapshots bind July source and four undefined helper calls",
          "The May 2022 native FMZ archive matches the February body exactly. Six later native snapshots match the July catalogue byte-for-byte and two match executable text after attribution formatting. The exact July wrappers fail 16 isolated BTC/ETH controls before transport. No recovered same-author companion or documented uppercase API provides the required explicit lowercase helper." ]],
        "results":[],
        "metrics":[],
        "publisher":AUTHOR_URL,
        "git_pinned_markdown_sha256":PINNED,
        "source_lineage":publication_lineage(receipt),
        "companion_probe_sources":companions(receipt),
        "official_api_boundary":{
            "current_uppercase_documentation":UUID_URL,
            "purpose":"FMZ documents its case-sensitive, no-argument uppercase UUID API as live-only and returning a 32-character uppercase hexadecimal string. The July program uses lowercase uuid called with 16 in all four order wrappers.",
            "historical_manual_archive":receipt["native-2022-api-manual.html"]["url"],
            "historical_manual_status":"The archived response was captured with an internal template error. No historical UUID contract is inferred from it.",
        },
        "prior_february_scope":{
            "existing_compatibility_package":"fmz-native-round86-5462-revision-attribution.json",
            "new_first_party_binding":"The May 2022 native publisher page exactly matches the older February executable used by R86.",
            "boundary":"Earlier modeled BTC/ETH cycles remain attributable only to this older body. Publish no July win rate, fees, or P&L from the earlier revision.",
        },
        "native_early_reader_report":original_reader_report(receipt),
        "isolated_july_order_wrapper_controls":wrapper_audit(),
        "remaining_verification":"An authenticated vendor definition, author-linked template dependency or exact deployed July source with its original lowercase helper and parameter settings is still needed. Existing market archives and February scores cannot supply the missing dependency.",
    }
    p=ROOT/"fmz-native-round93-5462-native-lineage-helper.json"
    p.write_bytes((json.dumps(result,indent=2,ensure_ascii=False)+"\n").encode("utf-8"))
    print(p.name,digest(p))


if __name__=="__main__":
    main()
