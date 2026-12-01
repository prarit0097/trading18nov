"""Recover one author-linked catalogue or preserved release entry for FMZ #4855."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

PIN = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
RAW = f"https://raw.githubusercontent.com/fmzquant/strategies/{PIN}/"
FMZ = "https://www.fmz.com/strategy/"
AUTHOR = "https://www.fmz.com/user/93c638bcc9057102d5b39a3db2dba5ce"
GRID = "https://www.cnblogs.com/alinwo/p/10481353.html"
CATALOGUE = "https://www.pcclean.io/quant/"
EMA_GUIDE = "https://www.pcclean.io/" + quote("数字货币ema趋势跟踪策略分享okex版") + "/"
FILES = {
    "turtle": ("海龟汤策略反趋势交易策略.md", "4ab6bfcaef5ef9bae7dba270d7237d94507e360e759b50505dcafc4fc81ae61a"),
    "calendar": ("OKEx跨期对冲策略.md", "125808d890147d2898263d46fad0377c607d135dd6ebe27b463c72b6ed0bce47"),
    "ema": ("EMA趋势跟踪当周次周季度.md", "81e7baac44a858c33a0990f7a2184efdfa1028aa220c2e0f9ec9256f714cf399"),
}
API = "https://www.fmz.com/bbs-topic/5447"
ARCHIVED_CATALOGUE = "https://web.archive.org/web/20190316153116id_/http://www.pcclean.io:80/quant/"
ARCHIVED_CATALOGUE_SHA = "704440a79854d8e71dbb034815d87ff1df51442b428890b01223067a2bc6b374"
RECORD = Path(__file__).with_name("fmz-round101-4855-author-catalogue.json")

def fetch(job):
    key, url = job
    candidate = Path(__file__).with_name("preserved_author_catalogue.html")
    if key == "preserved_author_catalogue" and candidate.is_file():
        cached = candidate.read_bytes()
        assert hashlib.sha256(cached).hexdigest() == ARCHIVED_CATALOGUE_SHA
        return key, {"url": url, "final_url": url, "status": 200}, cached
    try:
        with urlopen(Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=8) as stream:
            data = stream.read(2_000_000)
            return key, {"url": url, "final_url": stream.geturl(), "status": stream.status}, data
    except HTTPError as error:
        return key, {"url": url, "final_url": error.geturl(), "status": error.code}, error.read(20_000)
    except (OSError, URLError) as error:
        return key, {"url":url, "status":"unavailable", "error_type":type(error).__name__}, b""

def text_html(raw):
    return re.sub(r"\s+", " ", BeautifulSoup(raw,"html.parser").get_text(" ", strip=True))

def available(url, stamp):
    return "https://archive.org/wayback/available?" + urlencode({"url":url, "timestamp":stamp})

def call_audit(raw):
    source = re.search(r"\x60{3}\s*javascript\s+(.*?)\x60{3}", raw.decode(), flags=re.S)[1]
    pattern = r'\$\.perform_limited_order\(\s*"([^"]+)"\s*,\s*exchange\s*,\s*[^,\n]+,\s*[^,\n]+,\s*(true|false)\s*,\s*"futures"\s*,\s*"([^"]+)"\s*\)'
    tuples = re.findall(pattern, source)
    assert len(tuples) == source.count("$.perform_limited_order(")
    compatible = {"buy":"buy", "closebuy":"sell", "sell":"sell", "closesell":"buy"}
    return {
        "counts_by_helper_arguments": [{"first":first, "force": force == "true", "direction": direction, "count":count,
                                          "direct_fmz_method_if_first_used_literally": compatible[direction] == first}
                                         for (first, force, direction), count in sorted(Counter(tuples).items())],
        "helper_exports_defined": re.findall(
            r"function\s+(set_params|get_exchange_id|perform_limited_order|get_ChinaTimeString)\s*\(|"
            r"\$\.(set_params|get_exchange_id|perform_limited_order|get_ChinaTimeString)\s*=", source)
    }

def main():
    jobs = {
        "coin989_profile": AUTHOR,
        "turtle_page": FMZ + "157372",
        "ema_page": FMZ + "203272",
        "author_grid": GRID,
        "author_catalogue": CATALOGUE,
        "preserved_author_catalogue": ARCHIVED_CATALOGUE,
        "author_ema_instructions": EMA_GUIDE,
        "publisher_fmz_order_api": API,
        "author_catalogue_wayback": available(CATALOGUE, "20190306"),
        "author_ema_wayback": available(EMA_GUIDE, "20200429"),
    }
    jobs.update({key: RAW + quote(name) for key, (name, _) in FILES.items()})
    with ThreadPoolExecutor(max_workers=7) as pool:
        results = {key:(receipt,data) for key,receipt,data in pool.map(fetch,jobs.items())}
    receipts = {}
    for key, (receipt, data) in results.items():
        receipt.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
        if key.endswith("_wayback") and receipt["status"] == 200:
            receipt["archived_snapshots"] = json.loads(data)["archived_snapshots"]
        receipts[key] = receipt
    catalogue_inputs = {key: results[key][1] for key in ("turtle_page","coin989_profile","author_grid","ema_page")}
    assert AUTHOR.removeprefix("https://www.fmz.com").encode() in catalogue_inputs["turtle_page"]
    assert re.search(r"\bStrategies\s+1\b",text_html(catalogue_inputs["coin989_profile"]))
    assert "wpdmdl=5404" not in catalogue_inputs["coin989_profile"].decode(errors="replace")
    assert b"pcclean.io/quant" in catalogue_inputs["author_grid"], receipts["author_grid"]
    assert "max_wait_order" in text_html(catalogue_inputs["author_grid"])
    assert EMA_GUIDE.encode() in catalogue_inputs["ema_page"] or "数字货币ema趋势跟踪策略分享okex版" in catalogue_inputs["ema_page"].decode()
    assert 'direction is closesell, invalid order type Sell' in text_html(results["publisher_fmz_order_api"][1])
    assert 'direction is sell, invalid order type Buy' in text_html(results["publisher_fmz_order_api"][1])
    callers = {}
    for key, (_, checksum) in FILES.items():
        assert receipts[key]["sha256"] == checksum, (key, receipts[key]["sha256"])
        callers[key] = call_audit(results[key][1])
        assert callers[key]["helper_exports_defined"] == []
    archive_bytes = results["preserved_author_catalogue"][1]
    assert receipts["preserved_author_catalogue"]["sha256"] == ARCHIVED_CATALOGUE_SHA
    catalogue = BeautifulSoup(archive_bytes, "html.parser")
    cards = [node.get_text(" ", strip=True) for node in catalogue.select("main .ptp-plan")]
    buttons = [node["href"] for node in catalogue.select("main a.ptp-button")]
    assert len(cards) == 4 and "海龟趋势策略" in cards
    assert buttons == ["#contact"] * 4 and catalogue.select_one("#contact") is not None
    assert not re.search(r"wpdmdl|botvs_tools|perform_limited_order", str(catalogue.select_one("main")), re.I)
    payload = {
        "strategy_id": 4855,
        "coverage": [[4855, "Pending · Archived author catalogue and conflicting short-close calls verified",
                      "The original March 2019 catalogue lists four paid strategies. Every source-download button links to its contact section. Three exact callers use two different first arguments for the same forced closesell direction. FMZ rejects a literal Sell in that direction. The helper release, BTC/ETH preset and settled lifecycle remain unavailable."]],
        "results": [],
        "primary_sources": {k: {field: value[field] for field in ("url","status")}
                            for k, value in receipts.items() if k not in FILES},
        "preserved_author_catalogue": {
            "sha256": ARCHIVED_CATALOGUE_SHA, "listed_strategy_names": cards,
            "source_download_button_targets": buttons, "linked_helper_release": False,
        },
        "wayback_availability": {k: receipts[k].get("archived_snapshots")
                                 for k in ("author_catalogue_wayback","author_ema_wayback")},
        "pinned_public_callers": {
            k: {"url": receipts[k]["url"], "sha256": receipts[k]["sha256"], **audit}
            for k, audit in callers.items()
        },
        "interpretation": [
            "The original turtle and calendar callers pass sell as the first helper argument for forced closesell, while the EMA caller passes buy for the same direction. FMZ platform documentation requires Buy after SetDirection(closesell) and rejects Sell. An implementation that blindly forwards the helper's first argument would fail the turtle short-close calls.",
            "The source callers do not define four expected helper exports. Caller differences cannot establish the original helper's dispatch, cancellation, retry termination or settlement guarantees.",
            "The archived catalogue and linked-public-page probes use public source material only. No account, order request, simulated fill, or historical execution sample is involved.",
        ],
    }
    output = (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    RECORD.write_bytes(output)
    print(hashlib.sha256(output).hexdigest())

if __name__ == "__main__":
    main()
