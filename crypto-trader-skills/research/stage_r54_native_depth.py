"""Stage FMZ BTC depth defaults from original archived sources and public publisher metadata."""

import json
import re
import sys
from hashlib import sha256
from pathlib import Path
from urllib.parse import unquote
from urllib.request import Request, urlopen
from zipfile import ZipFile

TARGETS = {
    15: (
        1088,
        "sleeptime",
        {
            "sleeptime": 3500,
            "floatamountbuy": 8,
            "floatamountsell": 8,
            "diffprice": 1.5,
        },
    ),
    5763: (
        6237,
        "DicAmount",
        {
            "DicAmount": "0.6,1.5,1.8,1.9",
            "DicBuyOffset": "1.5,2.5,4.5,8",
            "DicSellOffset": "1,1.8,2.5,4",
            "DicResetDiff": "0.1,0.3,0.3,0.4",
            "DicStep": "9,12,17,25",
            "DicSleep": "1,2,3,5",
            "SleepPeriod": 3000,
            "ChartPeriod": 600,
            "IsEnableLog": True,
        },
    ),
}


def sha(blob):
    return sha256(blob).hexdigest()


def stage(root, catalogue, archive, out):
    index = {r["id"]: r for r in json.loads(catalogue.read_bytes())["disposition"]}
    options = {}
    with ZipFile(archive) as zip_file:
        for id_, (page, param, known) in TARGETS.items():
            row = index[id_]
            url = f"https://www.fmz.com/strategy/{page}"
            original = zip_file.read(
                "strategies-" + unquote(row["source"].split("/blob/", 1)[1])
            )
            assert sha(original) == row["pinned_document_sha256"]
            txt = original.decode()
            (source,) = re.findall(
                r"(?ms)^> Source \(javascript\)\s*^\x60{3} javascript[^\n]*\n(.*?)^\x60{3}",
                txt,
            )
            assert not re.search(
                r"(?i)/\*\s*backtest|exchange\.GetName\(|exchange\.SetCurrency\(",
                source,
            )
            assert url in txt
            capture = root / f"publisher-{id_}.html"
            if capture.exists():
                html = capture.read_bytes()
            else:
                with urlopen(
                    Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=15
                ) as r:
                    html = r.read(2_000_001)
                    assert r.status == 200 and 0 < len(html) < 2_000_000
                capture.write_bytes(html)
            h = html.decode()
            start = re.search(r'\[\[([\\]+")' + param, h)
            fields = json.loads(
                h[start.start() : h.index("]]", start.start()) + 2].replace(
                    start[1], '"'
                )
            )
            args = {f[0]: f[3] for f in fields if not f[0].startswith("$$$__cmd__$$$")}
            commands = {f[0]: f[3] for f in fields if f[0].startswith("$$$__cmd__$$$")}
            assert list(commands.values()) == (
                ["__button__", 3600] if id_ == 5763 else []
            )
            assert args == known, (id_, args)
            options[id_] = {
                "source": source,
                "source_sha256": sha(source.encode()),
                "pinned_source_url": row["source"],
                "pinned_document_sha256": sha(original),
                "publisher_url": url,
                "publisher_sha256": sha(html),
                "args": args,
                "commands": commands,
            }
    digest = sha((root / "round45-5094-input.json.gz").read_bytes())
    assert digest == "a27dd0dbaeea95cf7919bb96b26376db16c165d408316e78d0da57e3311cd845"
    out.write_text(
        json.dumps(
            {"strategies": options, "tape_sha256": digest}, indent=2, ensure_ascii=False
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print("staged source and market inputs", sha(out.read_bytes()))


if __name__ == "__main__":
    stage(*map(Path, sys.argv[1:]))
