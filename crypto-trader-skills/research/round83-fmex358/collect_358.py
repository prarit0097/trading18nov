from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote
import json
import requests
import sys

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "archive"
ARCHIVE.mkdir(exist_ok=True)
SLUG = quote("FMEX简单交易挖矿机器人.md")
RULE_SLUG = quote("FMex交易挖矿算法说明")
ZENDESK = "fcoin.zendesk.com/hc/zh-cn/articles/360037172894"
ARTICLE = "https://medium.com/@FCoinOfficial/"
SOURCES = {}
for role, ref in (
    ("first", "276639d2f093ece1c8d933c9368b87985cbf2fdb"),
    ("reintroduced", "e66fc89c051f5f26aa04a0b563f11a0d06552566"),
    ("last", "c8182b234935139452bb0fc259bd4c19ffc7b580"),
    ("removed", "243db7e816558a875b22361fd12a3eeb29f64d54"),
):
    SOURCES[role + ".md"] = "https://raw.githubusercontent.com/fmzquant/strategies/" + ref + "/" + SLUG
SOURCES |= {
    "legacy-adapter.go": "https://raw.githubusercontent.com/zsmartex/goex/v1.0.6/fcoin/fcoin_swap.go",
    "stage-source-cpp.cpp": "https://raw.githubusercontent.com/test-scenarios/boost_beast_websocket_echo/blog-2020-09-step-2/pre-cxx20/blog-2020-09/fmex_connection.cpp",
    "fcoin-vintage-fees.html": ARTICLE + "shopkeeper-investigation-agency-dividends-mining-and-the-community-autonomy-the-troika-of-the-43ba18749dd2",
    "fcoin-initial-contract.html": ARTICLE + "zhang-jians-comprehensive-interpretation-about-the-first-appearance-of-fmex-contract-exchange-by-9cd633d760b4",
    "fmz-2019-guide.html": "https://www.fmz.com/digest-topic/4586",
    "fmz-guide-demo.png": "https://www.fmz.com/upload/asset/168ecfe45e5a6bcf9d03.png?width=1300",
    "fmz-guide-settings.png": "https://www.fmz.com/upload/asset/16611230536d262d4e93.png?width=1300",
    "fmz-debt-derivative.png": "https://www.fmz.com/upload/asset/20facdf6ef97366d259.png?width=1300",
    "fmz-debt-optimum.png": "https://www.fmz.com/upload/asset/243ca96088de1f72b6f.png?width=1300",
    "fmz-native.html": "https://www.fmz.com/strategy/171560",
    "fmz-debt-formula.html": "https://www.fmz.com/digest-topic/5834",
    "fmz-debt-formula.png": "https://www.fmz.com/upload/asset/1fd76b8fac5a922987d.png?width=1300",
    "fmz-debt-bound.png": "https://www.fmz.com/upload/asset/258c1184c17491be08d.png?width=1300",
    "legacy-market-ticker.html": "https://cppalliance.org/newsmedia/news/richards-september-update/",
    "zendesk-live.body": "https://" + ZENDESK + "-" + RULE_SLUG,
}
for idx, address in enumerate((
    ZENDESK,
    ZENDESK + "-" + RULE_SLUG,
    ZENDESK.replace("fcoin.zendesk.com", "support.fcoin.com"),
    ZENDESK.replace("fcoin.zendesk.com", "support.fcoin.com") + "-" + RULE_SLUG,
    ZENDESK.replace("zh-cn", "en-us"),
    ZENDESK.replace("fcoin.zendesk.com", "fcoin.zendesk.com/api/v2").replace("/hc/zh-cn", "/help_center/zh-cn") + ".json",
)):
    SOURCES[f"wayback-rule-{idx}.json"] = "https://archive.org/wayback/available?timestamp=20191209&url=" + quote("https://" + address, safe="")
SOURCES["wayback-cdx-exact.json"] = (
    "https://web.archive.org/cdx/search/cdx?url=" + quote(ZENDESK + "*", safe="") + "&output=json"
)

def retrieve(item):
    name, url = item
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        with requests.get(url, headers=headers, timeout=(8, 18), stream=True) as response:
            payload = response.raw.read(4_000_000, decode_content=True)
            assert len(payload) < 4_000_000
            (ARCHIVE / name).write_bytes(payload)
            row = {"requested": url, "final_url": response.url, "status": response.status_code,
                   "bytes": len(payload), "sha256": sha256(payload).hexdigest()}
            if name.startswith("wayback-rule-"):
                row["matching_snapshot"] = json.loads(payload).get("archived_snapshots")
            if name == "wayback-cdx-exact.json" and response.ok:
                row["matching_records"] = max(0, len(json.loads(payload or b"[]")) - 1)
            return name, row
    except (OSError, ValueError, requests.RequestException) as error:
        return name, {"requested": url, "error": type(error).__name__, "message": str(error)}

if __name__ == "__main__":
    selected = {name: url for name, url in SOURCES.items() if not sys.argv[1:] or name in sys.argv[1:]}
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = dict(pool.map(retrieve, selected.items()))
    (ROOT / "downloads358.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, row in rows.items():
        print(name, row.get("status", row.get("error")), row.get("bytes"),
              row.get("matching_snapshot", row.get("matching_records", "")))
