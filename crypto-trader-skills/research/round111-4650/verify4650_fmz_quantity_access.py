from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import re

from bs4 import BeautifulSoup


FILES = {
    "tutorial_2022": ("official-2022-pine-tutorial-zh.html", "https://www.fmz.com/bbs-topic/9390"),
    "archived_reference_en": ("fmz-doc-2023-en.html", "https://web.archive.org/web/20230726054557id_/https://www.fmz.com/bbs-topic/9293"),
    "archived_reference_zh": ("fmz-doc-2023-zh.html", "https://web.archive.org/web/20230726054647id_/https://www.fmz.com/bbs-topic/9315"),
    "current_reference": ("fmz-pine-reference-live.html", "https://www.fmz.com/bbs-topic/9293"),
    "current_local_engine": ("fmz-backtest-local-guide.html", "https://www.fmz.com/user-guide/backtesting-system/local-backtesting-engine"),
    "current_hosted_authorization": ("fmz-hosted-setup.md", "https://www.fmz.com/agent/setup.md"),
    "current_backtest_modes": ("fmz-backtest-overview.html", "https://www.fmz.com/user-guide/backtesting-system/overview-and-starting-a-backtest"),
    "current_publisher": ("publisher-live.html", "https://www.fmz.com/strategy/431665"),
}
PIN = "f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c"


def html(body):
    return BeautifulSoup(body.decode("utf8", errors="replace"), "html.parser")


def chapter(text, signature):
    offset = text.index(signature)
    return text[offset : offset + 4000]


def main():
    parser = ArgumentParser()
    parser.add_argument("--folder", required=True, type=Path)
    parser.add_argument("--archived-docs", required=True, type=Path)
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args()
    bodies, provenance = {}, {}
    for key, (name, url) in FILES.items():
        base = args.archived_docs if key.startswith("archived_reference") else args.folder
        bodies[key] = (base / name).read_bytes()
        provenance[key] = {"filename": name, "url": url, "sha256": sha256(bodies[key]).hexdigest()}
    assert provenance["archived_reference_en"]["sha256"] == "a4d8415928a2d08a770bc96be3523f55fa8efae914f8cc9585fe3a84532f2921"
    assert provenance["archived_reference_zh"]["sha256"] == "b0ca75be7494526c72d5aaa445f9388a3165d82284ed4ae3c61e3fc13e638ef4"
    source_bytes = args.source.read_bytes()
    assert sha256(source_bytes).hexdigest() == PIN
    source = source_bytes.decode("utf8").replace("\r\n", "\n")
    code = re.search(r"``` pinescript\n(.*?)```", source, re.S).group(1)
    assert re.search(r'\bstrategy\.entry\("Long", strategy\.long, limit = long\)', code)
    short_calls = re.findall(r'(^\s+strategy\.entry\("(?:Take|Stop)", strategy\.short, 0,.*\)$)', code, re.M)
    assert len(short_calls) == 2 and "limit =" in short_calls[0] and "stop =" in short_calls[1]
    assert not re.search(r"\bstrategy\.(exit|close|close_all)\s*\(", code)
    assert re.search(r'if strategy\.position_size == 0\s+strategy\.cancel\("Take"\)\s+strategy\.cancel\("Stop"\)', code)

    tutorial = html(bodies["tutorial_2022"]).get_text(" ", strip=True)
    for phrase in (
        "2022-05-30",
        "2022-09-28",
        'strategy.close("long1")',
        'strategy.exit("exit1", "long1", profit=50)',
        'strategy.entry("short", strategy.short, 0.3',
        "不指定qty参数，全部平仓",
        "如果不传这个参数使用的就是默认下单量",
    ):
        assert phrase in tutorial, phrase

    archive_en = html(bodies["archived_reference_en"]).get_text(" ", strip=True)
    archive_zh = html(bodies["archived_reference_zh"]).get_text(" ", strip=True)
    for message in ("Minimum contract size", "qty_percent = 50", "qty_percent = 80"):
        assert message in archive_en, message
    for message in ("最小合约张数", "qty_percent = 50", "qty_percent = 80"):
        assert message in archive_zh, message

    reference = html(bodies["current_reference"]).get_text(" ", strip=True)
    assert "when their 'qty' argument is not defined" in reference
    for function in ("strategy.close", "strategy.exit"):
        contract = chapter(reference, function + "(id")
        assert "The default value is 'NaN'" in contract, function
        assert "Its priority is lower than that of the 'qty' argument" in contract, function
        assert "Optional. The default is 100." in contract, function

    publisher = html(bodies["current_publisher"])
    [copy_link] = [a.get("href") for a in publisher("a") if a.get_text(" ", strip=True) == "Copy and Backtest"]
    assert copy_link == "/login?redirect=%2Fm%2Fcopy-strategy%2F431665"
    local = html(bodies["current_local_engine"]).get_text(" ", strip=True)
    assert "PINE and MyLanguage strategies depend on trading libraries" in local
    hosted = bodies["current_hosted_authorization"].decode("utf8")
    assert "| backtest | Start, poll and stop backtests |" in hosted
    assert "Approve" in hosted
    overview = html(bodies["current_backtest_modes"]).get_text(" ", strip=True)
    assert "Backtests started through MCP always use the simulated-tick mode." in overview

    report = {
        "strategy_id": 4650,
        "coverage": [[4650, "Pending · native FMZ exit contracts and unchanged replay access verified",
                      "FMZ's dated tutorial distinguishes omitted exit quantities and positive reversals. The pinned strategy uses two explicit zero-size opposite entries instead. Current FMZ's local runtimes exclude Pine and publisher Copy and Backtest requires sign-in. A hosted run needs authorized backtest access. The original planner's zero handling and the historical closing quantity remain unresolved."]],
        "results": [],
        "pinned_strategy": {
            "sha256": PIN,
            "publisher": FILES["current_publisher"][1],
            "specification": "Pine v4; one omitted-quantity long limit entry; a zero-quantity short limit and a zero-quantity short stop; cancel both when flat.",
            "exit_or_close_calls": 0,
            "authored_reverse_order_quantity": 0,
            "outcome_boundary": "Archived FMZ chart identified the September 11 long-close marker and separated short marker in prior Round100. It supplies no admitted close quantity, fill price, funding or fees.",
        },
        "first_party_semantics": {
            "dated_tutorial_last_update": "2022-09-28 17:10:21, FMZ displayed clock",
            "dated_tutorial_examples": [
                "Omission uses a default on an entry. A different example shows a positive 0.3-unit opposite entry reversing a long.",
                "An omitted-size market close flattens the open entries with the selected ID.",
                "An omitted-size conditional exit linked to an unfilled entry waits for that entry fill. A separate example specifies a partial quantity.",
            ],
            "july_2023_archived_reference": "Both archived language references identify a minimum contract size and separately demonstrate percent-based close orders. The documented minimum describes the threshold and gives no zero-to-minimum conversion rule.",
            "current_reference": "Entry uses default quantity for an undefined argument. Close and exit default quantity to NaN and use 100% of the relevant position when no overriding quantity is supplied. The documented parameter default supplies no explicit-zero planner rule.",
            "venue_boundary": "Round104 already verified that a Binance Close-All flag is separate from quantity and only applies to specific stop-market/take-profit-market types. That venue contract cannot resolve the Pine planner's translation of a short limit/stop entry.",
        },
        "native_reproduction_boundary": {
            "publisher_copy_backtest_url": "https://www.fmz.com" + copy_link,
            "local_pine_supported": False,
            "current_hosted_route": "FMZ website editor or permissioned run_backtest then get_backtest. MCP runs simulated ticks. Exchange accounts and credentials are not required to stage a simulated replay once FMZ backtest access is authorized.",
            "historical_equivalence": "Preserve the exact Pine v4 source and embedded BTCUSDT perpetual settings, reconcile historical runtime/template arguments and the UTC signal clock, and inspect an admitted close tied to price, positive executed base quantity, fees/funding and a settled position. A present-day FMZ run without original runtime parity establishes present-day behavior.",
            "run_started": False,
        },
        "public_references": provenance,
    }
    payload = (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode("utf8")
    output = args.folder / "fmz-native-round111-4650-quantity-and-native-access.json"
    output.write_bytes(payload)
    print(output.name, sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
