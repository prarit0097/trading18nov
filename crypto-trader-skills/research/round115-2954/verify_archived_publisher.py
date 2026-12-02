"""Check dated publisher strategy and worker references against immutable capture hashes."""

import json
import re
import sys
from hashlib import sha256
from pathlib import Path

from bs4 import BeautifulSoup


PUBLISHER_CODE = "20f9597743dd5e2601663fbb3ee9597d4acb17ec0978576b9a398a37f7c2e826"
OLDER_WORKER = b"/scripts/worker_detours.393054f7.js"


def check(root, target):
    index = json.loads((root / "cdx-receipts.json").read_bytes())
    assert index["historical-worker"]["status"] == 200 and not index["historical-worker"]["captures"]
    received = json.loads((root / "publisher-archive-receipts.json").read_bytes())
    evidence = {"thread": [], "strategy": [], "other_capture": []}
    for name, row in sorted(received.items()):
        raw = (root / (name+".body")).read_bytes()
        assert len(raw) == row["bytes"] and sha256(raw).hexdigest() == row["sha256"]
        receipt = {k:row[k] for k in ("url","capture","bytes","sha256","status")}
        if name.startswith("historical-thread"):
            assert OLDER_WORKER in raw
            evidence["thread"].append(receipt)
            continue
        page = BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
        blocks = [pre.get_text().strip() for pre in page.find_all("pre")
                  if "strategy(title" in pre.get_text() and "zigzag" in pre.get_text().lower()]
        if not blocks:
            evidence["other_capture"].append(dict(receipt,source_code_verified=False))
            continue
        assert len(blocks)==1
        code = blocks[0]
        digest = sha256(code.encode()).hexdigest()
        assert digest==PUBLISHER_CODE
        assert "//@version=2" in code and "request.security(syminfo.tickerid" in code
        assert re.search(r'strategy\.entry\("Short",\s*strategy\.short,\s*needshort == false \? 0 : lot',code)
        assert all(x in code for x in ("start: 2022-10-23 00:00:00","end: 2023-04-14 00:00:00",
                                      "period: 1d","basePeriod: 1h","BTC_USDT"))
        evidence["strategy"].append(dict(receipt,executable_sha256=digest,zero_short_when_disabled=True))
    assert len(evidence["thread"])==3 and len(evidence["strategy"])==4
    report = {
        "strategy_id":2954,
        "coverage":[[2954,"Pending · four publisher captures and Pine browser worker verified",
            "Four 2023–2025 snapshots preserve the same version-2 BTC strategy, later security namespace and zero-size short input. Three archived threads reference the old worker, which has no matching public archive record. Current editor assets lack a standalone Pine runtime, so planner behavior and original fills remain unresolved."]],
        "results":[],
        "captures":evidence,
        "historical_worker_archive_index_url":index["historical-worker"]["url"],
        "historical_worker_archive_matching_rows":0,
        "browser_dependency_report":"fmz-round114-2954-browser-worker-boundary.json",
        "scope":"Public publisher captures and passive archived asset checks. The absence applies to the queried exact worker URL and date range. No Pine compiler or simulated broker was executed.",
    }
    target.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(f"Verified {len(evidence['strategy'])} pinned source copies and {len(evidence['thread'])} worker references, {sha256(target.read_bytes()).hexdigest()}")


if __name__=="__main__":
    check(*map(Path,sys.argv[1:]))
