"""Verify public upstream binding and unchanged decision logic for FMZ #4650."""
import argparse
import hashlib
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup
from PIL import Image

BASE = "https://www.tradingview.com"
LISTING = "https://www.fmz.com/strategy/431665"
PINE_V4 = BASE + "/pine-script-docs/v4/essential/strategies/#order-placement-commands"
CATALOG = BASE + "/scripts/search/ShiftMA%20TP%20SL/"
ARCHIVED_FMZ = "https://web.archive.org/web/20231206180135id_/https://www.fmz.com/strategy/431665"
REFERENCE_IMAGE = "https://www.fmz.com/upload/asset/d761aeb2d9d27ca74e.png"
NATIVE_REPORT = "fmz-native-round100-4650-final-long-close-witness.json"

def sha256(raw):
    return hashlib.sha256(raw).hexdigest()

def original_item(raw):
    soup = BeautifulSoup(raw, "html.parser")
    cards = soup.select('article a[href*="m2a04xmb"]')
    assert len(cards) >= 1
    for script in soup.find_all("script"):
        text = script.string
        if text and '"script_id_part"' in text and '"image_url":"m2a04xmb"' in text:
            data = json.loads(text)
            for node in data.values():
                if isinstance(node, dict):
                    items = node.get("data", {}).get("data", {}).get("ideas", {}).get("data", {}).get("items", [])
                    for item in items:
                        if item["image_url"] == "m2a04xmb":
                            return item, cards[0].find_parent("article").find("img")["src"]
    raise ValueError("No matching origin metadata")

def executable_lines(source):
    return [line.rstrip() for line in source.splitlines() if line.strip() and not line.lstrip().startswith("//")]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--pinned-source", type=Path, required=True)
    parser.add_argument("--native-report", type=Path, required=True)
    args = parser.parse_args()
    folder = args.scratch
    manifest = json.loads((folder / "catalog-receipt.json").read_text(encoding="utf-8-sig"))
    root_source = json.loads((folder / "upstream-source-receipt.json").read_text(encoding="utf-8-sig"))
    pinned = args.pinned_source.read_bytes()
    prior_native = args.native_report.read_bytes()
    assert sha256(pinned) == "f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c"
    assert args.native_report.name == NATIVE_REPORT
    assert "september_11_short" in json.loads(prior_native)["pixel_witness"]["markers"]

    catalog = []
    for key, factory in [("tv-title-alt", CATALOG), ("tv-title", BASE + "/scripts/search/shiftma/")]:
        record = next(x for x in manifest if x["Name"] == key)
        raw = (folder / (key + ".body")).read_bytes()
        assert record["Url"] == factory and record["Status"] == "200"
        assert record["Bytes"] == len(raw) and record["Hash"].lower() == sha256(raw)
        item, chart = original_item(raw)
        catalog.append((item, chart, {"url": factory, "sha256": sha256(raw), "status": 200, "bytes": len(raw)}))
    a, chart_url, _ = catalog[0]
    b, second_chart, _ = catalog[1]
    for key in ("image_url", "script_id_part", "version", "chart_url", "created_at", "date_timestamp", "symbol"):
        assert a[key] == b[key]
    assert chart_url == second_chart
    assert a["user"]["username"] == b["user"]["username"] == "ROBO_Trading"
    assert a["symbol"]["full_name"] == "BITMEX:BTCUSD.P" and a["symbol"]["interval"] == "60"
    assert a["is_public"] and a["is_visible"] and a["script_type"] == "strategy"
    description = a["description"].lower()
    for phrase in ("opening of a long position (limit order)", "take-profit (limit order)", "stop-loss (stop order)"):
        assert phrase in description

    upstream_body = (folder / "noro-upstream-source.body").read_bytes()
    assert root_source["Status"] == "200" and root_source["Bytes"] == len(upstream_body)
    assert root_source["Hash"].lower() == sha256(upstream_body)
    origin = json.loads(upstream_body)
    original = origin["source"]
    assert origin["scriptAccess"] == "open_no_auth" and origin["extra"]["isCompiled"]
    assert origin["version"] == "1.0"
    md = pinned.decode("utf-8")
    (fmz,) = re.findall(r"``` pinescript\n(.*?)\n```", md, re.S)
    assert "//" + a["chart_url"] in fmz
    assert "//@version=4" in original and "//@version=4" in fmz
    upstream_core = executable_lines(original)
    fmz_core = executable_lines(fmz.split("*/", 1)[1])
    first = re.sub(r'^strategy\("[^"]+"', 'strategy("<title>"', upstream_core[0])
    second = re.sub(r'^strategy\("[^"]+"', 'strategy("<title>"', fmz_core[0])
    assert [first, *upstream_core[1:]] == [second, *fmz_core[1:len(upstream_core)]]
    assert sum(bool(re.search(r"strategy\.short,\s*0,", line)) for line in upstream_core) == 2
    assert not any(re.search(r"strategy\.(entry|order|close|exit|cancel)", line) for line in fmz_core[len(upstream_core):])
    assert not any(re.search(r"strategy\.(exit|close)", line) for line in upstream_core)
    chart = folder / "noro-upstream-chart.png"
    with Image.open(chart) as im:
        assert im.format == "PNG" and im.size == (932, 550)
    chart_digest = sha256(chart.read_bytes())
    assert chart_digest == "fc01d3fe53b2e713eb359b5b98bfa016079bf2a4c1a12a3230ba8aa60f7a8dd1"
    doc = (folder / "tradingview-pine-v4-strategies.body").read_bytes()
    doc_text = " ".join(BeautifulSoup(doc, "html.parser").get_text(" ", strip=True).split())
    assert "size of the opened market position will be equal to the order size specified" in doc_text
    archive = json.loads((folder / "archive-receipt.json").read_text(encoding="utf-8-sig"))
    index = []
    for key in ("bare-worker", "worker-prefix"):
        row = next(x for x in archive if x["Name"] == key)
        raw = (folder / (key + ".body")).read_bytes()
        assert row["Status"] == "200" and sha256(raw) == row["Hash"].lower() and json.loads(raw) == []
        index.append({"url": row["Url"], "sha256": sha256(raw), "status": 200, "records": 0})
    return {
        "strategy_id": 4650,
        "results": [],
        "coverage": [[4650, "Pending · original zero-quantity closes verified in TradingView",
                      "The original Pine v4 source and author chart show equal-size stop and target closes. The FMZ chart shows a later short. Binance's sampled depth cannot establish the bid or fill after the reconstructed February stop, so a complete historical outcome remains unverified."]],
        "qualification": "Pending historical FMZ replay. The TradingView author's closed long examples do not establish order normalization, quantities, fill prices or settlement for the later FMZ run.",
        "original_publication": {
            "publisher": a["user"]["username"],
            "title": a["name"],
            "script_title": origin["scriptName"],
            "url": a["chart_url"],
            "published_utc": a["created_at"],
            "source_created_utc": origin["created"],
            "source_version": origin["version"],
            "script_access": origin["scriptAccess"],
            "compiled": origin["extra"]["isCompiled"],
            "market": a["symbol"]["full_name"],
            "interval_minutes": int(a["symbol"]["interval"]),
            "intent": "Long limit opening, with protective take-profit limit and stop-loss stop.",
            "catalog_receipts": [r[2] for r in catalog],
            "source_receipt": {"url": root_source["Url"], "sha256": sha256(upstream_body), "status": 200, "bytes": len(upstream_body)}
        },
        "source_comparison": {
            "fmz_publisher": LISTING,
            "archived_fmz": ARCHIVED_FMZ,
            "pinned_fmz_source_sha256": sha256(pinned),
            "pine_version_both": 4,
            "matching_executable_lines_after_title_normalization": len(upstream_core),
            "after_core_non_order_lines_added_by_fmz": len(fmz_core) - len(upstream_core),
            "differences": "FMZ added embedded market and backtest settings, renamed the strategy, linked this publication and appended panel calculations and commented panel calls. Sizing, signals, entry, stop, take, cancellation and price plot expressions are unchanged.",
            "explicit_quantity_zero_calls": ["Take limit", "Stop stop"],
            "explicit_exit_calls": 0
        },
        "original_visual_witness": {
            "url": chart_url,
            "sha256": chart_digest,
            "size_pixels": [932, 550],
            "method": "Manual inspection of the publisher-linked chart. The plus/minus labels are shown to the displayed precision. The screenshot does not export calendar bounds, fills or fees.",
            "examples": [
                {"entry_label": "Long", "entry_quantity": "15.702", "exit_label": "Stop", "exit_quantity": "-15.702", "entry_near_x_px": 264, "exit_near_x_px": 324},
                {"entry_label": "Long", "entry_quantity": "16.2402", "exit_label": "Stop", "exit_quantity": "-16.2402", "entry_near_x_px": 555, "exit_near_x_px": 579},
                {"entry_label": "Long", "entry_quantity": "17.3384", "exit_label": "Take", "exit_quantity": "-17.3384", "entry_near_x_px": 614, "exit_near_x_px": 667}
            ],
            "inference": "The chart associates literal-zero opposite entry intents with visible simulated same-quantity closes. The displayed net position goes flat in these pairs, with no separate short marker visible for them."
        },
        "tradingview_v4_reference": {
            "url": PINE_V4, "sha256": sha256(doc),
            "rule": "When an opposite entry is generated while a position is open, the emulator adds existing size to the transaction and opens the specified residual quantity. A residual of zero yields a close-to-flat if the command is admitted. The chart supplies the admission witness.",
            "scope": "Versioned TradingView documentation. FMZ runtime equivalence remains unverified."
        },
        "fmz_native_boundary": {
            "public_2023_image": REFERENCE_IMAGE,
            "prior_report_sha256": sha256(prior_native),
            "observation": "The published 2023 FMZ chart shows distinct long-close and short-open markers and continuing short exposure. Attribution to the pinned source remains conditional on publication provenance, with no saved build, order ledger or exact zero normalization.",
            "new_historical_worker_indexes": index,
            "playback": "No licensed historical FMZ compiler or equivalent runtime recovered. Implementing the TradingView rule inside FMZ would assume away the discrepancy."
        },
        "round39_3835_scope": "Shows explicit calculated zero quantity on a separate flat-start strategy under an offline Pine Compat run after a declaration relocation. It supplies no held opposite-position or historical FMZ rule."
    }

if __name__ == "__main__":
    print(json.dumps(main(), indent=2, ensure_ascii=True))
