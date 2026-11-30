"""Bind public FMZ Penny Jump defaults to the pinned JavaScript and recorded-day evidence."""

import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile


def sha(data):
    return hashlib.sha256(data).hexdigest()


root, manifest, archive = map(Path, sys.argv[1:])
(row,) = (
    r for r in json.loads(manifest.read_bytes())["disposition"] if r["id"] == 5758
)
path = "strategies-" + unquote(row["source"].split("/blob/", 1)[1])
with ZipFile(archive) as file:
    source = file.read(path)
assert row["pinned_document_sha256"] == sha(source)
source_text = source.decode()
(js,) = re.findall(
    r"(?ms)^> Source \(javascript\)\s*^\x60{3} javascript[^\n]*\n(.*?)^\x60{3}",
    source_text,
)
assert not re.search(
    r"(?i)/\*\s*backtest|exchange\.GetName\(|exchange\.SetCurrency\(", js
)
assert (
    re.findall(r"(?m)^https://www\.fmz\.com/strategy/\d+\s*$", source_text)[-1].strip()
    == "https://www.fmz.com/strategy/358"
)
publisher = (root / "publisher-5758.html").read_bytes()
html = publisher.decode()
match = re.search(r'\[\[([\\]+")Interval', html)
fields = json.loads(
    html[match.start() : html.index("]]", match.start()) + 2].replace(match[1], '"')
)
args = {r[0]: r[3] for r in fields}
assert args == {
    "Interval": 2000,
    "Lot": 0.01,
    "DisableLog": False,
    "ElephantAmount": 10,
    "ElephantSpace": 0.2,
    "LockCount": 1,
    "PennyTick": 0.1,
    "WaitInterval": 5000,
    "CheckInterval": 300,
    "ProfitTick": 5,
    "STTick": 1,
}
tape_sha = sha((root / "round45-5094-input.json.gz").read_bytes())
assert tape_sha == "a27dd0dbaeea95cf7919bb96b26376db16c165d408316e78d0da57e3311cd845"
out = {
    "5758": {
        "source": js,
        "pinned_source_url": row["source"],
        "publisher_url": "https://www.fmz.com/strategy/358",
        "publisher_sha256": sha(publisher),
        "document_sha256": row["pinned_document_sha256"],
        "source_sha256": sha(js.encode()),
        "parameters": args,
    },
    "tape_sha256": tape_sha,
}
(root / "r53-penny-input.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
)
