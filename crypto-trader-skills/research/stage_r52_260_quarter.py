"""Bind the archived Dual Thrust and publisher form to an audited market tape."""

import gzip
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main(catalogue, archive, publication, market, output):
    [row] = [
        item
        for item in json.loads(catalogue.read_bytes())["disposition"]
        if item["id"] == 260
    ]
    with ZipFile(archive) as initial:
        raw = initial.read("strategies-" + unquote(row["source"].split("/blob/", 1)[1]))
    assert sha(raw) == row["pinned_document_sha256"]
    script = raw.decode().split("``` javascript\n", 1)[1].split("```", 1)[0]
    assert script.count("$.") == 5 and 'exchange.SetContractType("quarter")' in script
    pub = publication.read_bytes()
    html = pub.decode()
    match = re.search(r'\[\[([\\]+")NPeriod', html)
    encoded = html[match.start() : html.index("]]", match.start()) + 2]
    params = {r[0]: r[3] for r in json.loads(encoded.replace(match[1], '"'))}
    assert params == {"NPeriod": 4, "Ks": 0.5, "Kx": 0.5, "AmountOP": 1}
    zipped = market.read_bytes()
    assert (
        sha(zipped)
        == "1acad0cd3837541c2cd45ff24353816e42f09daf6727b00544a787316e7b52e7"
    )
    tape = json.loads(gzip.decompress(zipped))
    assert tape["detail"]["alias"] == "BTC-USD-260925"
    outcome = {
        "params": params,
        "script": script,
        "source_url": row["source"],
        "source_sha256": sha(script.encode()),
        "archive_sha256": sha(raw),
        "publisher": "https://www.fmz.com/strategy/112425",
        "public_html_sha256": sha(pub),
        "market_input_sha256": sha(zipped),
        "market": {k: tape[k] for k in ("schema", "detail", "data")},
    }
    staged = json.dumps(outcome, ensure_ascii=False, separators=(",", ":")).encode()
    output.write_bytes(gzip.compress(staged, mtime=0))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
