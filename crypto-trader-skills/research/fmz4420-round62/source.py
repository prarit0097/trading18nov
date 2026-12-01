from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile
import json
p = Path("E:/coding/code/Trade/crypto-trader-skills/research/remaining-backtest-round58-coverage.json")
d = next(r for r in json.loads(p.read_text(encoding="utf8"))["disposition"] if r["id"] == 4420)
with ZipFile("E:/coding/code/.pine-research/fmz.zip") as z:
    data = z.read("strategies-" + unquote(d["source"].split("/blob/",1)[1]))
assert sha256(data).hexdigest() == d["pinned_document_sha256"]
Path("4420.md").write_bytes(data)
Path("pinned-catalog.json").write_text(json.dumps(d, ensure_ascii=True, indent=2)+"\n", encoding="utf8")
print(d["source"],d["reason"],f"size {len(data)}")
