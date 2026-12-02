"""Check the pinned FMZ monitor and the strategy's separate historical data call."""

import argparse
import ast
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile


REVISION = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
MONITOR = "检查https-quantla-Argus-是否正常.md"
STRATEGY = "三行代码实现阿尔戈斯机器学习快速解读行业新闻的反指策略.md"
PREDICT = "https://quant.la/API/Argus/predict"
HISTORY = "https://www.quantinfo.com/API/Argus/history?symbol=比特币"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()

    with ZipFile(args.archive) as archive:
        monitor = archive.read(f"strategies-{REVISION}/{MONITOR}")
        strategy = archive.read(f"strategies-{REVISION}/{STRATEGY}")

    text = monitor.decode("utf-8")
    monitor_source = re.search(r"``` python\n(.*?)\n```", text, re.DOTALL)[1]
    tree = ast.parse(monitor_source)
    assert [node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)] == []
    assert [alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names] == ["urllib2"]
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert sorted(ast.unparse(node.func) for node in calls) == ["Log", "Log", "Log", "Sleep", "_D", "urllib2.urlopen"]
    fetch = next(node for node in calls if ast.unparse(node.func) == "urllib2.urlopen")
    assert any(
        isinstance(node, ast.Expr) and node.value is fetch for node in ast.walk(tree)
    )
    assert ast.literal_eval(fetch.args[0]) == PREDICT
    assert [(kw.arg, ast.literal_eval(kw.value)) for kw in fetch.keywords] == [("timeout", 15)]
    assert "Sleep(10*60*1000)" in monitor_source
    assert "2018-06-22 10:29:01" in text
    assert f"DATA('{HISTORY}')" in strategy.decode("utf-8")

    report = {
        "strategy_id": 1201,
        "revision": REVISION,
        "documents": {name: hashlib.sha256(data).hexdigest() for name, data in ((MONITOR, monitor), (STRATEGY, strategy))},
        "sources": {
            "health_monitor": "https://www.fmz.com/strategy/100344",
            "trading_strategy": "https://www.fmz.com/strategy/201665",
            "provider_method": "https://www.quantinfo.com/Article/View/817.html",
        },
        "monitor": {"method": "GET", "url": PREDICT, "timeout_seconds": 15, "sleep_between_attempts_seconds": 600,
                    "path": "Checks whether opening the URL raises. The response body is never read or retained."},
        "strategy_history_url": HISTORY,
        "results": [],
        "coverage": [1201, "Pending · historical Argus score series unavailable", "The 2018 FMZ Argus monitor confirms the legacy prediction endpoint. Its ten-minute loop logs whether the request opens and discards the body. The authored historical BTC probability values and their availability clock remain missing."],
    }
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
