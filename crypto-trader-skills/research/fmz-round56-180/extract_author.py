"""Bind public FMZ numeric input metadata to the pinned strategy source."""

import hashlib
import json
import sys
from pathlib import Path


def main():
    directory, mirror = map(Path, sys.argv[1:])
    author_html = directory / "author.html"
    author = author_html.read_text(encoding="utf-8")
    needle = "window.__reactRouterContext.streamController.enqueue("
    location = author.rfind(needle, 0, author.rfind("long_qty"))
    assert location >= 0
    payload = json.JSONDecoder().raw_decode(author[location + len(needle) :])[0]
    bundle = json.loads(payload)
    params = json.loads(bundle[bundle.index("args") + 1])
    source = bundle[bundle.index("source") + 1].replace("\r\n", "\n").rstrip() + "\n"
    pinned = (
        mirror.read_text(encoding="utf-8")
        .split("``` javascript\n", 1)[1]
        .split("\n```", 1)[0]
        .rstrip()
        + "\n"
    )
    assert source == pinned
    numeric = {row[0]: row[3] for row in params}
    assert len(numeric) == 11 and all(type(v) in (int, float) for v in numeric.values())
    (directory / "authored.js").write_bytes(source.encode())
    envelope = {
        "author_url": "https://www.fmz.com/strategy/182656",
        "page_sha256": hashlib.sha256(author_html.read_bytes()).hexdigest(),
        "pinned_document_sha256": hashlib.sha256(mirror.read_bytes()).hexdigest(),
        "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
        "defaults": numeric,
    }
    (directory / "author-parameters.json").write_text(
        json.dumps(envelope, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(envelope), flush=True)


if __name__ == "__main__":
    main()
