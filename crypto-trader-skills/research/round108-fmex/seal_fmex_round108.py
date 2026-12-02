from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path

from bs4 import BeautifulSoup
from PIL import Image

receipts = json.loads(Path("source-receipts.json").read_text(encoding="utf-8"))
for item in receipts.values():
    if "path" in item:
        assert sha256(Path(item["path"]).read_bytes()).hexdigest() == item["sha256"], item["path"]

notice_path = Path("archived-issuer-notice.html")
notice_bytes = notice_path.read_bytes()
notice = BeautifulSoup(notice_bytes, "html.parser")
text = notice.select_one(".article-body").get_text(" ", strip=True)
assert "2020年6月23日" in text
assert notice.select_one("time")["datetime"] == "2020-11-12T02:55:07Z"
for required in (
    "用户在该交易对的成交量",
    "1/2880",
    "1/288",
    "必须是当天0点（GMT+8）之后的新挂单",
    "仍然按照全部订单金额计算",
    "初始按2:7:1",
    "若用户账户中不存在FUSD则数据不计入解锁统计",
    "以3月1日（折算债务时间）币价作为依据",
    "所有解锁额度将于次日计算完毕后到账",
):
    assert required in text, required
assert all(f"的{rank}" in text for rank in ("1/4", "1/40", "1/50", "1/100"))
notice_availability = json.loads(Path(receipts["wayback-july-issuer-notice"]["path"]).read_bytes())
archive_entry = notice_availability["archived_snapshots"]["closest"]
assert archive_entry["timestamp"] == "20201126210737" and archive_entry["status"] == "200"
archive_url = archive_entry["url"].replace("http:", "https:", 1).replace("20201126210737/", "20201126210737id_/", 1)

article = BeautifulSoup(Path(receipts["july-fmex-report"]["path"]).read_bytes(), "html.parser")
published = article.find("meta", property="article:published_time")["content"]
modified = article.find("meta", property="article:modified_time")["content"]
assert datetime.fromisoformat(published).date().isoformat() == "2020-09-02"
assert datetime.fromisoformat(modified).date().isoformat() == "2022-02-22"
for label in ("july-issuer-notice-image", "july-fmex-trading-image"):
    assert any(receipts[label]["url"] in str(el) for el in article.find_all("img"))
with Image.open(receipts["july-fmex-trading-image"]["path"]) as frame:
    assert frame.size == (789, 350)
    assert not any(frame.getexif().get(tag) for tag in (306, 36867, 36868))

# Transcribed by visual inspection of the independently archived screenshot.
bids = [321798, 188278, 173575, 74027, 125262, 121044, 164955, 195239, 203351, 161713]
asks = [43273, 2286, 5841, 30529, 104606, 51238, 34418, 2103, 26661, 35283]
bid_totals = [321798, 510076, 683651, 757678, 882940, 1003984, 1168939, 1364178, 1567529, 1729242]
ask_totals = [43273, 45559, 51400, 81929, 186535, 237773, 272191, 274294, 300955, 336238]
assert list(accumulate(bids)) == bid_totals
assert list(accumulate(asks)) == ask_totals
tick = Decimal("0.5")
best_bid = Decimal("11630")
best_ask = Decimal("11630.5")
last = Decimal("11630.5")
assert Decimal("9000") <= last <= Decimal("30000")
assert best_ask - best_bid == tick
rows = lambda origin, step, quantities, totals: [
    {"price_usd": str(origin + i * step), "quantity": q, "visible_cumulative_quantity": total}
    for i, (q, total) in enumerate(zip(quantities, totals, strict=True))
]

history = json.loads(Path(receipts["coingecko-cassette-history"]["path"]).read_bytes())
assert [commit["sha"] for commit in history] == ["24ebe3d290b6083da481911282f3cfb11b78d5de"]
cpp = json.loads(Path(receipts["cpp-sibling-source-tree"]["path"]).read_bytes())
assert cpp["truncated"] is False
prefixes = ("pre-cxx20/blog-2020-09/", "pre-cxx20/fmex_client/")
candidate_paths = [row["path"] for row in cpp["tree"]
                   if row["type"] == "blob" and row["path"].startswith(prefixes)]
assert len(candidate_paths) > 15
assert all(Path(path).suffix in {".txt", ".cpp", ".hpp"} for path in candidate_paths)
common_crawl_completed = ["common-crawl-2020-" + crawl for crawl in ("29", "40", "45")]
for label in common_crawl_completed:
    assert receipts[label]["status"] == 404
    assert "No Captures found" in Path(receipts[label]["path"]).read_text(encoding="utf-8")
unavailable_notices = ["availability-issuer-related-360050591914", "availability-issuer-followup-360057393034"]
for label in unavailable_notices:
    assert json.loads(Path(receipts[label]["path"]).read_bytes())["archived_snapshots"] == {}

report = {
    "round": 108,
    "status": "pending",
    "strategy_ids": [10, 11],
    "related_scope": "Applicable as 2020 policy context for #358/#359, whose earlier venue testnet settings require separate eligibility and execution evidence.",
    "coverage": [
        [10, "Pending · Archived venue UI above price floor and issuer creditor rules recovered",
         "One BTCUSD_P screen shows 11,630.5 and ten displayed levels each side. The dated creditor notice establishes rank, trade and resting-order allocation rules. Native sequence, engine/account records and actual credits remain unavailable."],
        [11, "Pending · Archived venue UI above price floor and issuer creditor rules recovered",
         "One BTCUSD_P screen shows 11,630.5 and ten displayed levels each side. The dated creditor notice establishes rank, trade and resting-order allocation rules. Native sequence, engine/account records and actual credits remain unavailable."],
    ],
    "results": [],
    "metrics": {key: None for key in ("verified_closes", "win_rate", "gross_pnl", "net_pnl",
                                          "fees", "funding_cashflow", "drawdown", "credited_debt_unlock")},
    "single_screen_observation": {
        "source": receipts["july-fmex-trading-image"],
        "publisher_article": receipts["july-fmex-report"],
        "publisher_article_published": published,
        "publisher_article_modified": modified,
        "native_ui_product": "FMEX BTCUSD_P",
        "displayed_last_price_usd": str(last),
        "best_bid_price_usd": str(best_bid),
        "best_ask_price_usd": str(best_ask),
        "spread_usd": str(best_ask - best_bid),
        "bids_best_first": rows(best_bid, -tick, bids, bid_totals),
        "asks_best_first": rows(best_ask, tick, asks, ask_totals),
        "displayed_clock": "15:46:27 (UTC+8)",
        "nearby_chart_day_of_month_marker": 31,
        "market_event_timestamp": None,
        "scope": "News/blog republication of a venue UI image, with a 2020/07 upload path and September HTML publication metadata. The image has no capture-date EXIF. The clock, chart day marker, article text date and upload path do not fix the market event date. An aggregated quote ladder lacks book sequences, signed trades and order or credit identifiers. Price falls inside range for both published settings.",
    },
    "issuer_credit_policy": {
        "url": archive_url,
        "local_file": notice_path.name,
        "sha256": sha256(notice_bytes).hexdigest(),
        "notice_id": 360049970774,
        "issuer": "FCoin interim committee",
        "document_signed_date": "2020-06-23",
        "publisher_last_update": "2020-11-12T02:55:07Z",
        "archive_timestamp": "2020-11-26T21:07:37Z",
        "publisher_mirror_header_only": receipts["july-issuer-notice-image"],
        "eligibility": "Account must hold FUSD. Qualifying orders may independently earn more than one kind of debt unlock.",
        "payment": "Next-day calculation and wallet credit in BTC with a corresponding FUSD deduction using the March 1 debt-conversion price.",
        "initial_share_rank_trade_resting_order": [2, 7, 1],
        "trade_unlock": "Half of the daily pair allotment allocated by whole-day share of fills and the other half by 1-minute shares, each minute distributing 1/2880 of the daily pair allotment.",
        "rank_unlock": "Random snapshot once per 5-minute interval, each receiving 1/288 of the daily pair allotment. Per side, best level receives 1/4 of each interval allotment, ranks 2–5 each 1/40, ranks 6–10 each 1/50 and ranks 11–15 each 1/100, proportional to user order amount at each level. Only orders after local midnight GMT+8 are eligible. Snapshot orders with a partial fill use their original full amount.",
        "resting_order_unlock": "The notice describes original order value-times-hours rules and an upgraded five-minute snapshot allocation, 50% to each side within 5% of the current market price. New orders after local midnight GMT+8 qualify.",
        "rate_boundary": "This archived version does not establish the exact exchange session for the screenshot, the applicable per-day BTC pair allotment, any subsequent adjustment during that session, commission or funding cash flows, or a paid credit for either strategy.",
    },
    "independent_new_archive_checks": {
        "coingecko_cassette_commit_count": len(history),
        "cpp_tutorial_companion_scoped_source_file_count": len(candidate_paths),
        "completed_common_crawl_post_restart_queries_with_no_matches": common_crawl_completed,
        "other_common_crawl_checks": ["common-crawl-2020-50", "common-crawl-fmex-site-control"],
        "no_wayback_snapshot_for_exact_followup_urls": unavailable_notices,
        "scope": "The November rate-change and July reopening announcement titles were located in the archived exchange help center. Exact archive availability returned empty for both. A missing or failed lookup constrains this search only.",
    },
    "prior_evidence": "Round 96 already captured the C++ Alliance September ticker transcript; Round 100 recorded the February CoinIndex snapshot; Round 106 captured November 2019 native REST data at 7,750. None are counted as new evidence.",
    "remaining_requirements": [
        "Date-matched signed BTCUSD_P trades and a sequence-contiguous full depth snapshot/update stream with clock provenance.",
        "Attributed initial manual position basis, exchange orders and matches, commissions, settled funding and both FUSD debit and BTC credit.",
        "Actual exchange-selected reward snapshot time, eligible order ownership and original order amount, applicable pair allotment and date-effective issuer adjustments.",
    ],
    "source_receipts": receipts,
}

report_path = Path("fmz-native-round108-10-11-fmex-credit-and-book-boundary.json")
report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"{report_path.name} {sha256(report_path.read_bytes()).hexdigest()}")
print(f"{notice_path.name} {report['issuer_credit_policy']['sha256']}")
print(f"{receipts['july-fmex-trading-image']['path']} {receipts['july-fmex-trading-image']['sha256']}")
