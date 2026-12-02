from hashlib import sha256
from pathlib import Path
import json,re,sys

P=Path(__file__).resolve().parent
CATALOGUE,RESEARCH=map(Path,sys.argv[1:])
RAWS="https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/"
def digest(x):return sha256(x).hexdigest()
def load(path):return json.loads(path.read_bytes())
def topic(html):
    candidates=[]
    pattern=rb'<script[^>]+type="application/prs.init-data\+json"[^>]*>(.*?)</script>'
    for tag in re.finditer(pattern,html,re.S):
        data=json.loads(tag.group(1))
        candidates.extend(v["ssrIdeaData"] for v in data.values() if isinstance(v,dict) and "ssrIdeaData" in v)
    [candidate]=candidates
    return candidate
def gate(src):
    return re.findall(r"^\w+\s*=\s*security\([^\n\r]+$",src.replace(chr(13), ""), re.M)

probes=load(P/"published-pine-lineage-probes.json")
dwtis=[row for row in probes if "DWTI" in row["id"]]
assert len(dwtis)==4
for witness in dwtis:
    html=(P/(witness["id"]+".html")).read_bytes()
    idea=topic(html)
    assert idea["uuid"]=="lBUPkGLN" and idea["user"]["username"]=="RicardoSantos" and idea["interval"]=="240"
    assert rb'\"symbol\":\"AMEX:DWTI\"' in html
    assert witness["status"]==200 and digest(html)==witness["sha256"]
    assert idea["script"]["content"].encode()==(P/(witness["id"]+".pine")).read_bytes()
    assert digest(idea["script"]["content"].encode())=="e0ce3e88869b6fe9468b5c282ba42362767e0026abaf6d74c68adbe50dec04a9"
assert idea["created_at"]=="2015-12-12T11:14:22.320573+00:00"
original=idea["script"]["content"]
scope_report=load(RESEARCH/"round126-energy"/"round126-energy-authored-scope-and-provider.json")
fmx={}
for i in (1013,2248,3845,4021):
    fact=scope_report["source_facts"][str(i)]
    raw=(CATALOGUE/(str(i)+".md")).read_bytes()
    assert digest(raw)==fact["pinned_document_sha256"]
    text=raw.decode().replace("\r\n","\n")
    mark=chr(96)*3
    code=re.search(mark+r" pinescript\n(.*?)\n"+mark,text,re.S).group(1).strip()
    assert re.findall(r"security\('([^']+)', '([^']+)'",code)==[tuple(pair) for pair in fact["reference_security_calls_in_order"]]
    fmx[i]={"publisher":fact["publisher"],"pinned_source":fact["pinned_source"],"document_sha256":digest(raw),
            "reference_calls":fact["reference_security_calls_in_order"],"authored_traded_chart":fact["configured_chart_market"]}
    if i==1013:
        assert [s.strip() for s in gate(code)]==[s.strip() for s in gate(original)]
        assert "SRSI Smoothing:', type=integer, defval=3" in original
        assert "SRSI Signal Smoothing:', type=integer, defval=3" in original
        assert "SRSI Smoothing:',  defval=14" in code
        assert "SRSI Signal Smoothing:',  defval=14" in code
        assert len(re.findall(r"^strategy\.entry",code,re.M))==2 and not re.search(r"^strategy\.close",code,re.M)
        assert len(re.findall(r"^strategy\.close",original,re.M))==2 and original.count("qty=trade_size")==2
        assert code.count("trade_size")==1
assert original.startswith("//@version=2\r\n")
archives=load(P/"public-alternative-archives.json")
for response in archives:
    raw=(P/response["file"]).read_bytes()
    assert digest(raw)==response["sha256"] and response["status"]==200
    if response["name"].startswith("arquivo"):
        doc=json.loads(raw)
        expected=1026 if response["name"]=="arquivo-dated-control" else 0
        assert doc["estimated_nr_results"]==expected==response["estimated_results"]
        assert bool(doc["response_items"])==bool(expected)
tree_document=(P/"fxcm-exporter-tree.body").read_bytes()
tree=json.loads(tree_document)
assert not tree["truncated"] and len(tree["tree"])==135
assert not [item for item in tree["tree"] if re.search(r"\.(csv|zip|gz|parquet|json|xlsx|por|hst)$",item["path"],re.I)]
report={
 "round":132,
 "coverage":[[1013,"Pending · original 2015 DWTI publication and FMZ port differences verified",
             "The original Pine v2 strategy uses the same unqualified USOIL daily and 4-hour gate and a 240-minute AMEX:DWTI chart. The FMZ BTC port changes StochRSI smoothing from 3/3 to 14/14 and removes explicit order sizes and close calls. An FXCM exporter source tree contains no archived prices. Original USOIL binding and timed market input remain missing."],
             [1201,"Pending · separate Arquivo.pt history check found no Argus scores",
             "Arquivo.pt returned zero captures for the original and legacy hourly history URLs and the landing page from 2018 through 2021. Its same-period positive control returned archived records. The past score sequence and availability remain missing."]],
 "results":[],
 "reference_cases":fmx,
 "original_dwti":{"publisher":"RicardoSantos","publication_utc":idea["created_at"],"saved_chart":"AMEX:DWTI",
                  "interval_minutes":240,"pine_version":2,"unqualified_reference":"USOIL",
                  "public_script_url":dwtis[0]["final_url"],"author_source_sha256":dwtis[0]["script_sha256"],
                  "signal_settings_identical_to_fmz_1013":False,
                  "security_call_text_identical_to_fmz_1013":True,
                  "indicator_input_delta":{"publisher_stoch_rsi_smoothing":[3,3],"fmz_stoch_rsi_smoothing":[14,14]},
                  "source_semantic_delta":"TradingView uses explicit entry sizes and conditional close calls. FMZ comments out strategy() and leaves the trade_size value unused, preserving only opposite entries. Both use the unqualified USOIL symbol."},
 "published_script_receipts":dwtis,
 "alternate_archive_receipts":archives,
 "fxcm_exporter_tree":{"url":"https://api.github.com/repos/tariqhamid/FXCMHDD/git/trees/d741ae9ad59cf6dc0bef1d218022fe9e308dc43c?recursive=1",
                       "tree_entries":len(tree["tree"]),"sha256":digest(tree_document),
                       "limits":"Third-party exporter implementation. No native historical price files for the four targets. Prior broker access controls still apply."},
 "remaining_evidence":"1013/2248/3845/4021 need the original bare-symbol binding and dated D/H4 closes with causal time alignment. The prior published BTC open positions and proxy sensitivity do not identify either. #1201 needs exact original hourly probabilities and availability. This round tested provenance and archive coverage only."
}
out=P/"round132-energy-argus-alternative-boundary.json"
out.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
print(out,digest(out.read_bytes()))


