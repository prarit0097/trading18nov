from hashlib import sha256
from pathlib import Path
import json
import re
import sys
import zlib

root = Path(sys.argv[1])
report_path = root / "fxcm-usoil-round117-evidence.json"
report = json.loads(report_path.read_text(encoding="utf-8"))
calendar = report["fxcm_markets_calendar"]
sample = report["retail_order_sample"]
checked = [calendar, sample, *report["fxcm_price_chart_artifacts"]]
for receipt in checked:
    path = root / receipt["file"]
    assert sha256(path.read_bytes()).hexdigest() == receipt["sha256"], path

raw = (root / calendar["file"]).read_text(encoding="utf-8")
assert "2023-09-26 11:09:38" in raw
block = re.search(r"<h2[^>]*>USOil</h2>(.*?)</table>", raw, re.DOTALL).group(1)
values = [v.strip() for v in re.findall(r"<td[^>]*>([^<>]+)</td>", block)]
for cell in ("Nov-23", "19-Oct-23", "Dec-23", "17-Nov-23", "Oct-23", "19-Sep-23"):
    assert cell in values, (cell, values)

head = (root / sample["file"]).read_bytes()
assert len(head) == 65536
lines = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(head).splitlines()
assert lines[0] == b"DATETIME,SYMBOL,QUANTITY,RATE"
assert lines[1].startswith(b"01/02/2018 ")
for chart in report["fxcm_price_chart_artifacts"]:
    body = (root / chart["file"]).read_bytes()
    assert body.startswith(bytes.fromhex("ffd8ff")) and body.endswith(bytes.fromhex("ffd9"))
assert not report["results"]
print(report_path.name, sha256(report_path.read_bytes()).hexdigest())
