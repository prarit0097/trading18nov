from pathlib import Path
from zipfile import ZipFile
from hashlib import sha256
import json,re,sys
from html import unescape

root=Path(__file__).resolve().parent
zip_path=Path(sys.argv[1])
helper_symbols=("set_params","retry_get_account","get_exchange_id","perform_limited_order")
pattern=re.compile(r"(?m)^\s*(?:function\s+({s})\s*\(|(?:\$|[a-zA-Z_]\w*)\.({s})\s*=\s*function|({s})\s*:\s*function)".format(s="|".join(helper_symbols)))
hits=[]
checked=0
with ZipFile(zip_path) as archive:
    for name in archive.namelist():
        if not name.endswith(".md"):
            continue
        raw=archive.read(name)
        checked+=1
        if not any(symbol.encode() in raw for symbol in helper_symbols):
            continue
        body=raw.decode("utf8")
        export_defs=[m[0].strip() for m in pattern.finditer(body)]
        if export_defs:
            author=re.search(r"(?m)^> Author\s+([^\r\n]+)",body)
            link=re.search(r"(?m)^> Detail\s+([^\r\n]+)",body)
            hits.append({"name":name,"author":author[1] if author else None,"link":link[1] if link else None,
                         "definitions":export_defs,"pinned_sha256":sha256(raw).hexdigest()})
report={"pinned_archive":str(zip_path.name),"files_examined":checked,"defining_candidates":hits,
        "matching_template":any(all(any(key in symbol for symbol in h["definitions"]) for key in helper_symbols) for h in hits)}
(root/"template-symbol-scan.json").write_text(json.dumps(report,ensure_ascii=True,indent=2)+"\n",encoding="utf8")
print(checked,len(hits),report["matching_template"])
