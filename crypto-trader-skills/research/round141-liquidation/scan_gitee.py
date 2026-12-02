import base64, concurrent.futures, hashlib, json, re, requests
from pathlib import Path

p = Path(__file__).resolve().parent
tree = json.loads((p / "zhx0817-FMZ-strategies.body").read_bytes())
selected = json.loads((p / "gitee-unique-candidates.json").read_bytes())["selected"]
names = {"GetPrecision", "GetAmountPrecision", "GetPricePrecision", "GetPosByDirection", "CloseAmount", "CancelAllOrder"}
suffixes = ("有人爆仓时开反向单.md", "三均线系统【Exodus】.md")
candidates = {x["sha"]:x for x in selected if x["size"] < 20000}
candidates.update({x["sha"]:x for x in tree["tree"] if x["path"].endswith(suffixes)})

def scan(obj):
    result = {k:obj[k] for k in ("path","sha","url","size")}
    try:
        with requests.get(obj["url"], timeout=(4,5), stream=True) as resp:
            raw = resp.raw.read(60001, decode_content=True)
            result.update(status=resp.status_code, response_sha256=hashlib.sha256(raw).hexdigest())
        if result["status"] != 200 or len(raw) > 60000:
            return result
        body = base64.b64decode(json.loads(raw)["content"])
        blob = b"blob " + str(len(body)).encode() + b"\0" + body
        assert len(body) == obj["size"] and hashlib.sha1(blob).hexdigest() == obj["sha"]
        text = body.decode("utf-8-sig", errors="replace")
        result.update(verified_git_blob=True, body_sha256=hashlib.sha256(body).hexdigest(),
                      identifiers=sorted(n for n in names if re.search(r"\b" + n + r"\b", text)),
                      dollar_exports=sorted(n for n in names if re.search(r"\$\s*\.\s*" + n + r"\s*=(?!=)", text)),
                      publisher_links=sorted(set(re.findall(r"https://www\.fmz\.com/strategy/\d+",text))))
        return result
    except (requests.RequestException, ValueError, KeyError, AssertionError) as e:
        result.update(error=type(e).__name__)
        return result

with concurrent.futures.ThreadPoolExecutor(4) as pool:
    report = list(pool.map(scan, candidates.values()))
output = {"tree_sha":tree["sha"],"candidate_count":len(report),"verified_count":sum(x.get("verified_git_blob",False) for x in report),"files":report}
(p / "gitee-candidate-blobs.json").write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps({"summary":{k:v for k,v in output.items() if k!="files"},"interesting":[x for x in report if x.get("identifiers") or "Exodus" in x["path"] or x["path"].endswith(suffixes)]},ensure_ascii=True))

