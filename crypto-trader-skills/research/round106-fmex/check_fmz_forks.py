"""Check two pinned public mirrors for an original #358 source body."""
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen
import json

NAME = "FMEX简单交易挖矿机器人.md"
PINS = {
    "hyxxsfwy/FMZ-Strategies": "05ebc4f0458d061de047782e37c8504c366b702a",
    "WoolenWang/fmz_strategies": "286d50b04c5b4ea7750270c2d5318a0201b304d0",
}
SAME_SOURCE = "55a898d77daaf0ea41f7cc80643dce24fbcd37ec798a064dcc2c5ec6df3494c3"

results = {}
for repository, pin in PINS.items():
    url = f"https://raw.githubusercontent.com/{repository}/{pin}/" + quote(NAME)
    with urlopen(url, timeout=15) as response:
        raw = response.read()
    text = raw.decode("utf-8")
    script = text.split(chr(96) * 3 + " javascript", 1)[1].split(chr(96) * 3, 1)[0].lstrip("\r\n")
    body_hash = sha256(script.encode()).hexdigest()
    assert body_hash == SAME_SOURCE, repository
    results[repository] = {
        "url": url, "commit": pin,
        "document_sha256": sha256(raw).hexdigest(), "source_sha256": body_hash,
    }
output = Path(__file__).resolve().with_name("checked_fmz_forks.json")
output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8", newline="\n")
print("Both pinned fork bodies hash to the existing #358 source.")
