from argparse import ArgumentParser
from hashlib import sha256
from html import unescape
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json
import re

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parent
PIN = "https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/"
ARCHIVE = "https://web.archive.org/cdx/search/cdx?"
CC = "https://index.commoncrawl.org/CC-MAIN-{}-index?"
CM_AGG = "https://data.binance.vision/data/futures/cm/daily/aggTrades/"
URLS = {
    "fmz-323894.html": "https://www.fmz.com/strategy/323894",
    "fmz-203258.html": "https://www.fmz.com/strategy/203258",
    "fmz-124178.html": "https://www.fmz.com/strategy/124178",
    "4756-pinned.md": PIN + "%E6%9C%89%E4%BA%BA%E7%88%86%E4%BB%93%E6%97%B6%E5%BC%80%E5%8F%8D%E5%90%91%E5%8D%95.md",
    "5092-pinned.md": PIN + "%E7%A7%BB%E6%A4%8D-OKCoin-%E9%9F%AD%E8%8F%9C%E6%94%B6%E5%89%B2%E6%9C%BA-%E6%B3%A8%E9%87%8A.md",
    "binance-migration.html": "https://developers.binance.info/en/docs/products/derivatives-trading-coin-futures/Important-CM-UM-Integration-Notice",
    "binance-url-split.html": "https://developers.binance.info/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/Important-WebSocket-Change-Notice",
    "binance-market-routes.html": "https://developers.binance.info/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/ws-streams/market",
    "binance-cm-btc-checksum.txt": CM_AGG + "BTCUSD_PERP/BTCUSD_PERP-aggTrades-2021-06-01.zip.CHECKSUM",
    "binance-cm-eth-checksum.txt": CM_AGG + "ETHUSD_PERP/ETHUSD_PERP-aggTrades-2021-06-01.zip.CHECKSUM",
    "5092-chen-shared-studies.body": "https://jiakaichen.github.io/files/loopbtc_20220816.pdf",
    "wayback-cn-depth-size2.body": ARCHIVE + urlencode({
        "output": "json", "from": 2016, "to": 2017, "limit": 100,
        "url": "www.okcoin.cn/api/v1/depth.do?symbol=btc_cny&size=2",
    }),
}
for crawl in ["2016-26", "2016-30"]:
    URLS[f"cc-cn-{crawl}.body"] = CC.format(crawl) + urlencode({
        "url": "www.okcoin.cn/api/v1/depth.do", "matchType": "prefix", "output": "json", "limit": 100,
    })


def digest(value):
    if isinstance(value, str):
        value = value.encode("utf-8")
    return sha256(value).hexdigest()


def fetch():
    for filename, url in URLS.items():
        request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
        try:
            response = urlopen(request, timeout=25)
        except HTTPError as error:
            if not filename.startswith("cc-cn-") or error.code != 404:
                raise
            response = error
        with response:
            body = response.read(3_000_001)
            assert 0 < len(body) <= 3_000_000, filename
            (ROOT / filename).write_bytes(body)


def raw(name):
    return (ROOT / name).read_bytes()


def page_text(name):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", raw(name).decode())).split())


def receipt(name):
    body = raw(name)
    return {"url": URLS[name], "bytes": len(body), "sha256": digest(body)}


def strategy(id):
    html = raw(f"fmz-{id}.html").decode()
    encoded = re.search(r'streamController\.enqueue\(("(?:[^"\\]|\\.)*")\)', html)
    table = json.loads(json.loads(encoded[1]))

    def record(value):
        return {table[int(key[1:])]: val for key, val in value.items()}

    root = record(table[0])
    loaders = record(table[root["loaderData"]])
    route = record(table[loaders["routes/app/strategy.$id"]])
    fields = record(table[route["strategy"]])
    fields = {key: table[val] if val >= 0 else None for key, val in fields.items()}
    assert fields["id"] == id and fields["is_owner"] is False
    assert "Login to view full source" in html and f"/login?redirect=%2Fm%2Fcopy-strategy%2F{id}" in html
    assert fields["meta"] is None and fields["premium_meta"] is None
    assert not set(fields).intersection({"template", "templates", "dependencies", "references", "libs"})
    return fields, {arg[0]: arg[3] for arg in json.loads(fields["args"])}


def compare_source(id, filename, document_hash):
    fields, args = strategy(id)
    document = raw(filename)
    assert digest(document) == document_hash
    code = re.search(r'``` javascript\n(.*?)\n```', document.decode().replace("\r\n", "\n"), re.S)[1]
    assert fields["source"] == code
    return fields, args, digest(code)


def write_report(name, data):
    output = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()
    (ROOT / name).write_bytes(output)
    print(name, digest(output))


def audit_liquidation():
    public, defaults, code_hash = compare_source(
        323894, "4756-pinned.md", "d6406ab6d455aaae0debd9aafe959b8d72e65a7367bd35fb49abd8b7fd4b49f8"
    )
    assert public["last_modified"] == "2021-10-18 23:05:15"
    assert defaults == {
        "openDistance": 0, "cancelOrderTime": 1, "tickPeriod": 15, "margin": 20, "buyMinute": -1,
        "sellMinute": -1, "contractType": "swap", "orderType": "$$$__list__$$$固定张数|余额百分比",
        "orderVolume": 3, "qtyValueSequence": "0.4626,", "xbtApi": False,
    }
    assert type(defaults["openDistance"]) is int and type(defaults["cancelOrderTime"]) is int
    code = public["source"]
    assert '|openDistance|false|' in raw("4756-pinned.md").decode()
    assert '|cancelOrderTime|true|' in raw("4756-pinned.md").decode()
    assert 'args: [["stopProfitRate",100],["cancelOrderTime",15]]' in code
    assert code.count("$.CloseAmount(") == 2 and '"wss://fstream.binance.com/ws/"' in code
    assert 'this.currency.replace("_", "").toLowerCase()' in code
    assert 'let symbol=eName+"t@forceOrder";' in code and 'symbol=eName+"@forceOrder";' in code
    assert 'FindExchange(asset.asset+"_USD")' in code
    assert '/*if (IsVirtual() == false) {' in code and 'streamClient = Dial(str1);\n    }*/' in code
    template, _ = strategy(203258)
    assert all(f"$.{name} = function" in template["source"] for name in ["CoverLong", "CoverShort"])
    assert "CloseAmount" not in template["source"] and "203258" not in code

    split = page_text("binance-url-split.html")
    market = page_text("binance-market-routes.html")
    assert "2026-04-23" in split and "permanently decommissioned" in split
    assert "wss://fstream.binance.com/market/ws/{symbol}@forceOrder" in market
    migration = page_text("binance-migration.html")
    assert "since 2026-06-24, fully effective by 2026-06-30" in migration
    assert "both fstream and dstream deliver the same merged UM + CM content" in migration
    assert "!forceOrder@arr" in migration

    routes = {}
    official_catalogue = {}
    for asset in ("BTC", "ETH"):
        file = f"binance-cm-{asset.lower()}-checksum.txt"
        checksum, zip_name = raw(file).decode().split()
        assert re.fullmatch(r"[0-9a-f]{64}", checksum)
        native = f"{asset}USD_PERP"
        assert zip_name == f"{native}-aggTrades-2021-06-01.zip"
        candidate_routes = {
            f"{alias}, xbtApi={flag}": alias.replace("_", "").lower() + ("" if flag else "t") + "@forceOrder"
            for alias in (f"{asset}_USD", f"{asset}_USDT") for flag in (True, False)
        }
        assert native.lower() + "@forceOrder" not in candidate_routes.values()
        routes[asset] = candidate_routes
        official_catalogue[native] = {"file": zip_name, "published_zip_sha256": checksum, **receipt(file)}

    write_report("round129-4756-publisher-settings-and-transport.json", {
        "round": 129, "strategy_id": 4756, "status": "pending", "results": [],
        "coverage": [[4756, "Pending · Publisher defaults and dated transport verified",
                      "FMZ’s public strategy record confirms numeric market-entry distance 0 and a 1-minute cancellation default. Its copy route asks for sign-in and the public record supplies no closing-template binding. Binance retired the fixed fstream path in April 2026. Its later cross-host liquidation array is commented out in this source, and the active symbol builder never yields BTCUSD_PERP or ETHUSD_PERP."]],
        "publisher_record": {
            **receipt("fmz-323894.html"), "source_last_modified_timezone_unspecified": public["last_modified"],
            "source_sha256": code_hash, "pinned_document": receipt("4756-pinned.md"), "public_argument_values": defaults,
            "alternate_comment_only": {"cancelOrderTime": 15, "stopProfitRate": 100},
            "public_strategy_keys": sorted(public), "copy_requires_sign_in": True, "closed_helper_export_recovered": False,
        },
        "public_template_candidate": {
            **receipt("fmz-203258.html"), "publisher_source_sha256": digest(template["source"]),
            "close_exports_found": ["CoverLong", "CoverShort"], "CloseAmount_export_found": False,
        },
        "active_subscription": {"host_path": "wss://fstream.binance.com/ws/", "generated": routes},
        "issuer_2021_coin_settled_contract_identity": official_catalogue,
        "later_publisher_interface": {
            "legacy_sunset_utc_date": "2026-04-23", "legacy_migration_notice": receipt("binance-url-split.html"),
            "usd_m_raw_route": "wss://fstream.binance.com/market/ws/{symbol}@forceOrder",
            "route_documentation": receipt("binance-market-routes.html"),
            "coin_m_implementation_window": ["2026-06-24", "2026-06-30"],
            "coin_m_integration_notice": receipt("binance-migration.html"),
            "integration_scope": "Issuer documents the merged all-market liquidation array on both hosts. The inspected code comments out its array subscription.",
        },
        "remaining": "A date-matched author export with the exact settlement and order helpers and an original compatible liquidation stream. Archive checksums identify instruments without providing executable depth, fills, fees, funding or drawdown evidence.",
    })


def audit_okcoin():
    public, defaults, code_hash = compare_source(
        124178, "5092-pinned.md", "a1797fda315a7468d1f665412e8eefe2d90242bb678e954265f58bfeabc83df8"
    )
    assert public["last_modified"] == "2018-10-31 13:43:19"
    assert defaults == {
        "BurstThresholdPct": 0.00005, "BurstThresholdVol": 10, "MinStock": 0.1,
        "CalcNetInterval": 60, "BalanceTimeout": 10000, "TickInterval": 280,
    }
    assert "GetTrades" in public["description"] and "被模拟出来" in public["description"]

    pdf = PdfReader(ROOT / "5092-chen-shared-studies.body")
    methods = pdf.pages[9].extract_text()
    table = pdf.pages[34].extract_text()
    assert "spreads as well as the sum of orders at a daily frequency" in methods
    assert "June 1, 2014 to December 31, 2016." in table and "OKcoin" in table
    assert "Obs. 921 917 929 895 706 886 575 192" in table
    assert "volume normalized orderbook size within 1% of the price" in table

    exact = "wayback-cn-depth-size2.body"
    assert json.loads(raw(exact)) == []
    indexes = [{**receipt(exact), "http_status": 200, "capture_count": 0, "scope": "Exact China route, 2016–2017"}]
    for crawl in ("2016-26", "2016-30"):
        file = f"cc-cn-{crawl}.body"
        assert json.loads(raw(file))["message"] == "No Captures found for: www.okcoin.cn/api/v1/depth.do"
        indexes.append({**receipt(file), "http_status": 404, "capture_count": 0, "scope": f"CC-MAIN-{crawl} route prefix"})

    write_report("round129-5092-publisher-settings-and-archive-boundary.json", {
        "round": 129, "strategy_id": 5092, "status": "pending", "results": [],
        "coverage": [[5092, "Pending · China size-two archive and daily depth scope checked",
                      "The exact 2016–2017 Wayback China depth query with size=2 and merge omitted returned zero records. Two early-period Common Crawl indexes also returned zero for the route prefix. The Chen–Sarkar study's OKCoin BTC/CNY sample quotes daily Bitcoinity summary inputs, and FMZ’s port confirms simulated backtest trade prints. Causal three-level depth, native print IDs, financing and fills remain unverified."]],
        "publisher_port": {
            **receipt("fmz-124178.html"), "source_last_modified_timezone_unspecified": public["last_modified"],
            "source_sha256": code_hash, "pinned_document": receipt("5092-pinned.md"), "public_argument_values": defaults,
            "platform_historical_trade_input": "FMZ's port description states that its backtest GetTrades is simulated.",
        },
        "archive_indexes": indexes,
        "independent_candidate": {
            **receipt("5092-chen-shared-studies.body"), "authors": ["Jiakai Chen", "Asani Sarkar"],
            "report_date": "2022-08-15", "source_approximate_sample": ["2014-06-01", "2016-12-31"],
            "methodology_pdf_page": 10, "okcoin_cny_summary_pdf_page": 35, "okcoin_cny_summary_observations": 192,
            "data_granularity": "The paper uses daily Bitcoinity bid-ask spreads and order-book sums. Its OKCoin BTC/CNY summary gives no level prices or subsecond receipt clock.",
        },
        "remaining": "A time-matched OKCoin China wire depth and print archive, financed inventory and attributable order outcomes. These sources do not establish what the old venue returned for the exact unmerged size-two call.",
    })


def main():
    parser = ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        fetch()
    audit_liquidation()
    audit_okcoin()


if __name__ == "__main__":
    main()
