"""Audit publicly released FMZ template and route bindings for strategy #4756."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import quote
from urllib.request import Request, urlopen
from zipfile import ZipFile


PUBLISHER = "https://www.fmz.com/strategy/323894"
ARCHIVE = "https://codeload.github.com/fmzquant/strategies/zip/"
RAW = "https://raw.githubusercontent.com/fmzquant/strategies/"
TARGET = "有人爆仓时开反向单.md"
SYMBOLS = ("CloseAmount", "GetPosByDirection")
REVISIONS = {
    "0266943430b105e721102c86baf5eaa86895e40d": (
        "2021-12-06", "6a0317f63eb47ef1a8dbfb359b7c9d994f24f59acf91fc9f4f20a2aefefff0c7"
    ),
    "9e5ffa14ef85b9cfdd3c457b24fec42a81b692d2": (
        "2023-01-11", "aa9553e556f8f91fe7e8fdd62a03c125a09e48044c46ea3b040dada914a24ea2"
    ),
    "c8182b234935139452bb0fc259bd4c19ffc7b580": (
        "2023-07-14", "d6406ab6d455aaae0debd9aafe959b8d72e65a7367bd35fb49abd8b7fd4b49f8"
    ),
}
ARCHIVES = {
    "official-strategies-2021.zip": (
        "0266943430b105e721102c86baf5eaa86895e40d", "2021-12-06", 573,
        "f3944ce9250104dde67d15a93b1a480ee519ac03abfee1bc0cce1522f3bfb6ec",
    ),
    "official-strategies-pinned.zip": (
        "7853bb2bf262c4567ac238d3552d97f0e50cb801", "2025-04-30", 5807,
        "a231a84e9f994446fe8a2ba89a7fda15e804b02f175c0bf608214a7f55295a9f",
    ),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(folder, name, url, expected, fetch):
    path = folder / name
    if fetch and not path.exists():
        with urlopen(Request(url, headers={"User-Agent": "historical-research/1.0"}), timeout=60) as response:
            data = response.read()
        assert sha(data) == expected, name
        path.write_bytes(data)
    data = path.read_bytes()
    assert sha(data) == expected, name
    return data


def scan(path, commit, count, target_sha):
    hits = []
    author_documents = []
    candidate = None
    tokens = {word: re.compile(rb"\b" + word.encode() + rb"\b") for word in SYMBOLS}
    namespace = re.compile(rb"\$\s*(?:\.\s*CloseAmount|\[\s*['\"]CloseAmount['\"]\s*\])")
    declaration = re.compile(rb"\bfunction\s+CloseAmount\s*\(")
    with ZipFile(path) as archive:
        members = [item for item in archive.infolist() if not item.is_dir()]
        assert len(members) == count
        assert all(item.filename.startswith(f"strategies-{commit}/") for item in members)
        for item in members:
            name = item.filename.split("/", 1)[1]
            body = archive.read(item)
            author = re.search(rb"(?m)^> (?:Author|" + "策略作者".encode() + rb")\r?\n\s*([^\r\n]+)", body)
            if author and author[1].startswith(b"Exodus"):
                author_documents.append(name)
            counts = {word: len(pattern.findall(body)) for word, pattern in tokens.items() if word.encode() in body}
            if any(counts.values()):
                hits.append({"file": name, "sha256": sha(body), "literal_identifier_counts": counts,
                             "close_amount_namespace_references": len(namespace.findall(body)),
                             "close_amount_named_function_declarations": len(declaration.findall(body))})
            if b"https://www.fmz.com/strategy/203258" in body and name.endswith(".md"):
                exports = re.findall(rb"(?m)^\s*\$\.([A-Za-z_]\w*)\s*=\s*function\s*\(", body)
                if {b"CoverLong", b"CoverShort"}.issubset(exports):
                    candidate = {"file": name, "sha256": sha(body),
                                 "function_assignment_exports": [name.decode() for name in exports]}
    target = next(record for record in hits if record["file"] == TARGET)
    assert target["sha256"] == target_sha
    assert target["literal_identifier_counts"] == {"CloseAmount": 2, "GetPosByDirection": 4}
    assert target["close_amount_namespace_references"] == 2
    assert all(not item["close_amount_named_function_declarations"] for item in hits)
    assert all(not item["close_amount_namespace_references"] for item in hits if item is not target)
    assert all(not item["literal_identifier_counts"].get("GetPosByDirection") for item in hits if item is not target)
    assert candidate and not set(SYMBOLS).intersection(candidate["function_assignment_exports"])
    return {"members_scanned": count, "identifier_matches": hits,
            "exodus_author_documents": author_documents, "candidate_futures_template_203258": candidate}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing pinned public inputs")
    args = parser.parse_args()
    folder = args.folder
    folder.mkdir(parents=True, exist_ok=True)

    revisions = {}
    source_blocks = set()
    for commit, (date, digest) in REVISIONS.items():
        url = f"{RAW}{commit}/{quote(TARGET)}"
        raw = load(folder, f"source-{commit}.md", url, digest, args.fetch)
        blocks = re.findall(rb"(?ms)^``` javascript\r?\n(.*?)^```\r?$", raw)
        assert len(blocks) == 1
        source = blocks[0]
        source_blocks.add(source)
        revisions[commit] = {"date_utc": date, "url": url, "document_sha256": digest,
                             "javascript_sha256": sha(source)}
    assert len(source_blocks) == 1
    source = source_blocks.pop()
    assert source.count(b"$.CloseAmount(") == 2
    assert re.findall(rb"\$\.CloseAmount\((PD_\w+),\w+\.Amount,\w+,this\.exchange\)", source) == [b"PD_SHORT", b"PD_LONG"]
    assert not re.search(rb"(?:\$\.CloseAmount\s*=|function\s+CloseAmount\b)", source)
    required_route_strings = [b'this.currency.replace("_", "").toLowerCase()', b'eName+"t@forceOrder"',
                              b'eName+"@forceOrder"', b'wss://fstream.binance.com/ws/',
                              b'FindExchange(asset.asset+"_USD")', b'if(this.walletBalance==0)',
                              b'"currency":"BTC_USDT"', b'"currency":"ETH_USDT"']
    assert all(fragment in source for fragment in required_route_strings)

    archive_reports = {}
    for name, (commit, date, count, digest) in ARCHIVES.items():
        url = f"{ARCHIVE}{commit}"
        load(folder, name, url, digest, args.fetch)
        first_revision = next(iter(revisions.values()))
        latest_revision = next(reversed(revisions.values()))
        target = first_revision if date == "2021-12-06" else latest_revision
        archive_reports[commit] = {"date_utc": date, "url": url, "sha256": digest,
                                   **scan(folder / name, commit, count, target["document_sha256"])}

    report = {
        "round": 109, "strategy_id": 4756, "status": "pending", "results": [],
        "coverage": [4756, "Pending · Original FMZ template binding remains unavailable",
                     "All three published strategy revisions have byte-identical JavaScript. The December 2021 FMZ archive and later pinned archive contain the caller but no matching helper. A complete original FMZ export and a date-matched coin-settled liquidation route remain necessary."],
        "publisher": PUBLISHER,
        "publisher_stated_source_last_update": "2021-10-18 23:05:15 (timezone unstated)",
        "publisher_file_history": f"https://github.com/fmzquant/strategies/commits/master/{quote(TARGET)}",
        "published_strategy_revisions": revisions,
        "official_archives": archive_reports,
        "unrelated_identifier_matches": "The Bybit page uses CloseAmount in descriptive text. The Thermostat page uses it as a local numeric amount.",
        "source_route_audit": {
            "host": "fstream.binance.com",
            "embedded_usdt_xbtApi_false": ["btcusdtt@forceOrder", "ethusdtt@forceOrder"],
            "embedded_usdt_xbtApi_true": ["btcusdt@forceOrder", "ethusdt@forceOrder"],
            "coin_alias_xbtApi_false": ["btcusdt@forceOrder", "ethusdt@forceOrder"],
            "coin_alias_xbtApi_true": ["btcusd@forceOrder", "ethusd@forceOrder"],
            "coin_wallet_aliases": ["BTC_USD", "ETH_USD"],
            "opposite_position_close_attempts": ["PD_SHORT before opening long", "PD_LONG before opening short"],
        },
        "first_party_references": {
            "fmz_template_exports": "https://www.fmz.com/bbs-topic/10145",
            "fmz_complete_export_guide": "https://www.fmz.com/lang/zh/user-guide/" + quote("完整策略的导入与导出"),
            "fmz_trade_direction_primitives": "https://www.fmz.com/syntax-guide/fun/futures/exchange.setdirection",
            "fmz_candidate_separate_futures_template": "https://www.fmz.com/strategy/203258",
            "author_separate_fapi_account_lookup": "https://www.fmz.com/bbs-topic/9012",
            "binance_dated_liquidation_snapshot_split": "https://www.binance.com/en/support/announcement/detail/bcc9e902421a46398771c5f15f550685",
            "binance_coin_m_domain_family": "https://www.binance.com/en/support/announcement/detail/5b006e97f5b8434f98f86d7e0be4e6c7",
        },
        "replay_boundary": "FMZ documents template exports separately from primitive order directions and omits template references in source-only exports. The public template candidate exports CoverLong and CoverShort with a different interface. The author's later forum screenshot illustrates an /fapi/v2/account lookup and supplies no binding to this strategy. The published caller ignores the helper return value, then cancels outstanding orders before the opposite open. The original price, quantity, wait/retry and fill checks cannot be recovered from the call alone.",
        "remaining_dependency": "An original complete FMZ export or equivalent dated author binding identifying the exact template version and compatible causal liquidation subscription, together with a replayable order, position and settlement contract. No trade, fee, funding, P&L or drawdown is verified by this archive check.",
    }
    output = folder / "fmz-native-round109-4756-template-binding.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Verified {len(revisions)} identical JavaScript revisions and {sum(row['members_scanned'] for row in archive_reports.values())} archive members")
    print(f"{output.name} {sha(output.read_bytes())}")


if __name__ == "__main__":
    main()
