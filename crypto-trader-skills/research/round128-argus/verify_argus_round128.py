"""Verify the April 2020 AKShare Argus display sample and public PR timestamp."""

import argparse
import ast
from datetime import datetime, timezone
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

REVISION = "604845030a71dc1b0692b746cca0a5cdefd7a991"
PULL = "https://api.github.com/repos/akfamily/akshare/pulls/158"
ORIGINAL = f"https://raw.githubusercontent.com/handgod/akshare/{REVISION}/"
URLS = {
    "argus-sample.md": ORIGINAL + "docs/data/ws/ws.md",
    "argus-adapter.txt": ORIGINAL + "akshare/ws/argus.py",
    "argus-pull.json": PULL,
    "argus-pull-files.json": PULL + "/files",
    "argus-provider.html": "https://www.quantinfo.com/Argus/",
    "argus-tencent.html": "https://cloud.tencent.cn/developer/article/1613531",
}

ROW = re.compile(
    r"^\s*(\d+)\s+(\d\.\d+)\s+(\d+\.\d+)\s+(\d+|all)\s+"
    r"(\S+)\s+(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\+08:00)\s*$",
    re.MULTILINE,
)
PREDICT_URL = "https://www.quantinfo.com/API/Argus/predict"


def read_inputs(folder):
    folder.mkdir(parents=True, exist_ok=True)
    captures, receipts = {}, {}
    for name, url in URLS.items():
        path = folder / name
        if not path.exists():
            request = Request(url, headers={"User-Agent": "Public source evidence verifier"})
            with urlopen(request, timeout=20) as response:
                payload = response.read(500_001)
            if len(payload) > 500_000:
                raise ValueError(f"Response exceeds 500,000 bytes for {url}")
            path.write_bytes(payload)
        payload = path.read_bytes()
        captures[name] = payload
        receipts[name] = {
            "url": url,
            "bytes": len(payload),
            "sha256": sha256(payload).hexdigest(),
        }
    return captures, receipts


def git_blob_sha(payload):
    return sha1(f"blob {len(payload)}\0".encode() + payload).hexdigest()


def verify(folder):
    inputs, receipts = read_inputs(folder)
    doc = inputs["argus-sample.md"]
    adapter = inputs["argus-adapter.txt"]
    pull = json.loads(inputs["argus-pull.json"])
    files = {item["filename"]: item for item in json.loads(inputs["argus-pull-files.json"])}
    provider = inputs["argus-provider.html"].decode("utf-8")
    tencent = inputs["argus-tencent.html"].decode("utf-8")

    doc_diff = files["docs/data/ws/ws.md"]
    adapter_diff = files["akshare/ws/argus.py"]
    assert pull["head"]["sha"] == REVISION
    assert pull["head"]["repo"]["full_name"] == "akfamily/akshare"
    assert pull["base"]["repo"]["full_name"] == "akfamily/akshare"
    assert pull["number"] == 158 and pull["merged"]
    assert pull["head"]["repo"]["private"] is False
    assert git_blob_sha(doc) == doc_diff["sha"] == "ea6724d3033d092ff13d0e887653d57169bf5abe"
    assert git_blob_sha(adapter) == adapter_diff["sha"] == "da7d1d7a8e2839c011c04b5c9aa0d4a5b02b06b5"

    document = doc.decode("utf-8")
    rows = list(ROW.findall(document))
    assert [int(row[0]) for row in rows] == list(range(36))
    btc, = (row for row in rows if row[3] == "1001")
    assert btc == ("31", "0.2961", "12.0", "1001", "比特币", "2020-04-08 15:03:44+08:00")
    assert btc in ROW.findall(doc_diff["patch"].replace("\n+", "\n"))
    assert btc in ROW.findall(tencent)
    assert "最后一条新闻时间" in provider
    assert "最后一条新闻时间" in document
    assert PREDICT_URL in provider
    assert '"publishTime":1586834409' in tencent

    adapter_source = adapter.decode("utf-8")
    function = next(
        node for node in ast.parse(adapter_source).body if isinstance(node, ast.FunctionDef)
    )
    assert function.name == "watch_argus" and not function.args.args
    assert PREDICT_URL in adapter_source and "/history" not in adapter_source
    calls = [ast.unparse(node.func) for node in ast.walk(function) if isinstance(node, ast.Call)]
    assert calls.count("requests.get") == 1 and "r.json" in calls
    assert 'unit="s", utc=True' in adapter_source and "'Asia/Shanghai'" in adapter_source

    news = datetime.fromisoformat(btc[5]).astimezone(timezone.utc)
    pr_open = datetime.fromisoformat(pull["created_at"])
    pr_merge = datetime.fromisoformat(pull["merged_at"])
    assert pr_open < pr_merge
    assert (pr_open - news).total_seconds() == 573
    assert (pr_merge - news).total_seconds() == 582
    article_time = datetime.fromtimestamp(1586834409, timezone.utc)

    report = {
        "strategy_id": 1201,
        "results": [],
        "coverage": [
            [
                1201,
                "Pending · contemporary Argus BTC snapshot and disclosure time verified",
                "AKShare PR 158 preserved one displayed BTC /predict score of 0.2961 "
                "and publicly disclosed it by 07:13:17 UTC on April 8, 2020. The "
                "provider's timestamp identifies last news at 07:03:44 UTC. Raw "
                "hourly /history values and their point-in-time availability remain missing.",
            ]
        ],
        "sources": {
            "akshare_original_pull": pull["html_url"],
            "akshare_original_pull_diff": pull["html_url"] + "/files",
            "akshare_fork_dated_record": (
                f"https://github.com/handgod/akshare/blob/{REVISION}/docs/data/ws/ws.md#L118"
            ),
            "provider_documentation": URLS["argus-provider.html"],
            "tencent_republication": URLS["argus-tencent.html"],
        },
        "receipts": receipts,
        "source_revision": REVISION,
        "observed": {
            "endpoint": PREDICT_URL,
            "label": int(btc[3]),
            "name": btc[4],
            "display_probability": btc[1],
            "display_news_count": int(float(btc[2])),
            "provider_last_news_time": btc[5],
            "provider_last_news_utc": news.isoformat(),
            "public_pull_open_utc": pr_open.isoformat(),
            "public_pull_merge_utc": pr_merge.isoformat(),
            "pull_open_minus_last_news_seconds": 573,
            "pull_merge_minus_last_news_seconds": 582,
            "tencent_republication_utc": article_time.isoformat(),
            "total_display_rows": len(rows),
            "rows_matching_btc_probability_count_and_news_time": sum(
                (row[1], row[2], row[5]) == (btc[1], btc[2], btc[5]) for row in rows
            ),
        },
        "evidence_boundary": {
            "availability": (
                "GitHub PR creation bounds public disclosure of the display sample. "
                "The provider's first release clock and the client's exact receipt time were not recorded."
            ),
            "endpoint_equivalence": (
                "The adapter GETs /predict and transforms only the news timestamp. "
                "FMZ #1201 consumes /history with symbol=比特币. No mapping from the "
                "sample to an authored /history bucket is established."
            ),
            "numeric_precision": (
                "0.2961 is preserved at the documentation's display precision. "
                "The underlying response bytes and extra precision were not recovered."
            ),
            "replay": (
                "A single contemporary display sample cannot supply the strategy's "
                "rolling prior-five/prior-ten comparisons or its complete replay."
            ),
        },
    }
    output = folder / "round128-1201-argus-dated-snapshot.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(output)
    print(json.dumps(report["observed"], ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    verify(parser.parse_args().folder)

