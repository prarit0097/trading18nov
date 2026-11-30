import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote
from urllib.request import Request, urlopen
from zipfile import ZipFile

project, archive, data, root = map(Path, sys.argv[1:])
coverage = json.loads((project / "research/remaining-backtest-round52-coverage.json").read_bytes())
index = {r["id"]: r for r in coverage["disposition"]}
spec = {}
for strategy in (5618, 4697):
    url = index[strategy]["source"]
    path = "strategies-" + unquote(url.split("/blob/")[1])
    with ZipFile(archive) as zipped:
        doc = zipped.read(path)
    text = doc.decode()
    publisher = re.search(r"https://www\.fmz\.com/strategy/\d+", text).group(0)
    with urlopen(Request(publisher, headers={"User-Agent": "Mozilla/5.0"}), timeout=18) as response:
        page = response.read()
    (root / f"publisher-{strategy}.html").write_bytes(page)
    value = text.split(chr(96) * 3 + " javascript\n",1)[1]
    source = value.split("\n" + chr(96) * 3,1)[0]
    args = {}
    for name, raw in re.findall(r"^\|([A-Za-z_]+)\|([^|]+)\|", text, re.MULTILINE):
        try:
            args[name] = json.loads(raw)
        except ValueError:
            continue
    spec[strategy] = {
        "id": strategy,
        "archive_url": url,
        "document_sha256": hashlib.sha256(doc).hexdigest(),
        "publisher_url": publisher,
        "publisher_capture_sha256": hashlib.sha256(page).hexdigest(),
        "parameters": args,
        "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "source": source,
    }
    print(strategy, args, spec[strategy]["source_sha256"])
    page_text = page.decode()
    for name in args:
        m = re.search(rf'for="scriptArgList_{name}"(.{{0,1550}})', page_text)
        if m:
            important = re.findall(r'(?:aria-valuenow|aria-checked|value)="([^"]*)"', m.group(1))
            print(name, important)
spec["tape_sha256"] = hashlib.sha256(data.read_bytes()).hexdigest()
(root / "r53-5618-input.json").write_bytes(json.dumps(spec, ensure_ascii=False, separators=(",",":")).encode()+b"\n")
