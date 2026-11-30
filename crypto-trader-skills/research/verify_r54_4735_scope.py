"""Check the original FMZ commercial wrapper and the missing trading body."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

IDENT = 4735
DOCUMENT = "094a78524036b216156f2bca9055c4ce55c415961335d2dab4d0c8fd08a4691d"
PAGE = "e4f0386072f2798234748f8c9fe886bd20d801f2955baf989b3f47d0c13cca45"
PUBLISHER = "https://www.fmz.com/strategy/417138"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def verify(baseline, archive, publisher_html):
    row = next(
        x for x in json.loads(baseline.read_bytes())["disposition"] if x["id"] == IDENT
    )
    commit, filename = row["source"].split("/blob/", 1)[1].split("/", 1)
    member = f"strategies-{commit}/{unquote(filename)}"
    with ZipFile(archive) as zipped:
        doc = zipped.read(member)
        ref_re = re.compile(rb"(?m)(?:\b411371\b|\$\.main1\b|function\s+main1\s*\()")
        references = [
            name
            for name in zipped.namelist()
            if name.endswith(".md") and ref_re.search(zipped.read(name))
        ]
        assert references == [member]
    assert sha(doc) == row["pinned_document_sha256"] == DOCUMENT

    (script,) = re.findall(rb"\x60{3} javascript\n(.*?)\n\x60{3}", doc, re.DOTALL)
    assert b'args: [["TransactionVal",300,411371]]' in script
    active = re.sub(rb"/\*.*?\*/|(?m://[^\n]*)", b"", script, flags=re.DOTALL).strip()
    confidential = "策略保密".encode()
    assert active.count(confidential) == 2
    shape = rb'function\s+main\(\)\s*\{\s*Log\("[^"]+"\);\s*Log\("[^"]+"\);\s*\$\.main1\(\)\s*\}\s*'
    assert re.fullmatch(shape, active)

    html = publisher_html.read_bytes()
    assert sha(html) == PAGE
    assert html.count(b"$.main1") == 1 and len(re.findall(rb"\b411371\b", html)) == 2
    assert b"function main1" not in html and confidential in html
    return row, script


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("publisher_html", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    row, script = verify(args.baseline, args.archive, args.publisher_html)
    result = {
        "coverage": [
            [
                IDENT,
                "Excluded · publisher wrapper lacks trading implementation",
                "The exact downloadable strategy logs that its implementation is confidential and delegates all execution to an undefined $.main1(). The pinned archive and publisher HTML contain the wrapper, not a reproducible public trading body.",
            ]
        ],
        "results": [],
        "source": {
            "pinned_url": row["source"],
            "publisher": PUBLISHER,
            "document_sha256": DOCUMENT,
            "javascript_sha256": sha(script),
            "publisher_html_sha256": PAGE,
            "saved_instrument": "BTC_USDT",
            "saved_venue": "Futures_Binance",
            "saved_parameter_binding_id": 411371,
            "active_statements": ["Log", "Log", "$.main1()"],
            "archive_references_other_than_wrapper": 0,
        },
        "public_lookup": [
            {"url": "https://www.fmz.com/strategy/411371", "observed_http_status": 404},
            {
                "url": "https://www.fmz.cn/strategy/411371",
                "observed_http_status": 404,
                "resolved_url": "https://www.youquant.com/strategy/411371",
            },
        ],
        "reopen_condition": "Obtain the exact author-authorized trading dependency and its host configuration. The numeric parameter binding alone does not identify an executable template.",
        "proof": {
            "baseline_sha256": sha(args.baseline.read_bytes()),
            "verifier_sha256": sha(Path(__file__).read_bytes()),
        },
    }
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"Verified #4735 exclusion. Report SHA-256 {sha(args.output.read_bytes())}")


if __name__ == "__main__":
    main()
