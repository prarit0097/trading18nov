from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256
from html import unescape
import json
from pathlib import Path
import re
import sys

folder = Path(__file__).resolve().parent
previous = Path(sys.argv[1]) if len(sys.argv) > 1 else folder.parents[1]
receipts = json.loads((folder / "796-round126-source-receipts.json").read_text(encoding="utf-8"))

def proof(name, stamp):
    receipt = receipts[name]
    path = folder / (name + ".body")
    raw = path.read_bytes()
    assert receipt["status"] == 200
    assert f"/web/{stamp}" in receipt["final_url"]
    assert receipt["sha256"] == sha256(raw).hexdigest()
    assert receipt["bytes"] == len(raw)
    return raw, {"url": receipt["final_url"], "sha256": receipt["sha256"],
                 "bytes": len(raw), "capture_utc": datetime.strptime(stamp, "%Y%m%d%H%M%S")
                 .replace(tzinfo=timezone.utc).isoformat(), "local_payload": path.name}

def text_block(raw):
    html = raw.decode("utf-8")
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html)))

def verify_text(raw, snippets):
    body = text_block(raw)
    for snippet in snippets:
        assert snippet in body, snippet

old_file = previous / "round65" / "weekly4762" / "rules-20140829.txt"
old_rules = old_file.read_bytes()
old_hash = sha256(old_rules).hexdigest()
assert old_hash == "a498cf646b9aaa84c1de63dc6d2b797c52321a414e92108a018a788182885cfb"
verify_text(old_rules, [
    "$500<=Settlement price<$600 10% 60 600 ±60 ±60",
    "The maximum/minimum price limitation is USD60 above/below the weighted average price over the last hour of BraveNewCoin",
    "starting on 16th Aug 2014",
    "the simple average of the prior twelve index values of BTC/LTC will be the settlement prices",
])

dynamic_raw, dynamic = proof("price-band-replay-20140829", "20150316221337")
dynamic["requested_archive_url"] = receipts["price-band-replay-20140829"]["url"]
dynamic["archive_redirect"] = "The requested August 2014 replay redirected to the exact March 16, 2015 capture. The local payload name records the request date."
verify_text(dynamic_raw, [
    "系统会对「买单」的买价设上限，对「卖单」的卖价设下限",
    "当发生止损或爆仓时，系统为相应仓位平仓所提交的挂单价也受动态限价机制的约束",
    "不会阻止已经在订单簿中的挂单在限价线外进行撮合和成交",
    "「微移动值」= 「市场动态系数」/100",
    "「指数移动值」= 「市场动态系数」/10",
    "对于日合约和周合约，合约高位 =「买入基准价」+ 80%「微移动值」",
    "「买入基准价」取前60～120秒期间所有成交价的最高者",
    "如前60～120秒期间没有合约成交，则取前120～180秒成交价最高者",
    "如前120～180秒期间还是没有成交，则取180秒前最后的一个成交价",
    "对于日合约和周合约，合约低位 ＝「卖出基准价」- 80%「微移动值」",
    "「卖出基准价」取前60～120秒期间所有成交价的最低者",
    "如前60～120秒期间没有合约成交，则取前120～180秒成交价最低者",
    "如前120～180秒期间没有成交，则取180秒前最后的一个成交价",
])
diagram, diagram_proof = proof("weekly-diagram", "20150320104408")
assert diagram.startswith(b"\x89PNG\r\n\x1a\n")
bnc_raw, bnc = proof("bnc-policy", "20150316224448")
verify_text(bnc_raw, [
    "http://api.bravenewcoin.com/ticker/bnc_ticker_btc_data.json",
    "动态价格限制(Dynamic Price Limit, 'DPL')机制，也会随着 BNCPI 的值而改变",
])
order_raw, order = proof("order-apr-replay", "20150406004320")
assert b"/login/redirect-%2FweeklyFutures%2Fbuy" in order_raw
venue_bnc_raw, venue_bnc = proof("venue-bnc-records-apr-replayed", "20150405175703")
venue_rows = re.findall(
    r"<td>(2015-04-06 \d\d:\d\d:\d\d)</td>\s*"
    r"<td>(2015-04-06 \d\d:\d\d:\d\d)</td>\s*"
    r"<td>\d+\.\d+</td>\s*<td>(\d+\.\d+)</td>.*?code=\"(\d+)\"",
    venue_bnc_raw.decode("utf-8"), re.DOTALL,
)
assert len(venue_rows) == 20
venue_clock = timezone(timedelta(hours=8))
venue_points = []
for loaded, source_time, value, epoch in venue_rows:
    observation = datetime.fromtimestamp(int(epoch), tz=timezone.utc)
    assert observation == datetime.fromisoformat(source_time).replace(tzinfo=venue_clock)
    request_utc = datetime.fromisoformat(loaded).replace(tzinfo=venue_clock).astimezone(timezone.utc)
    assert observation <= request_utc
    venue_points.append((request_utc, observation, value))
venue_last_loaded, venue_last_index, venue_last_index_usd = max(venue_points)
assert len({row[1] for row in venue_points}) == 9
assert venue_last_index == datetime(2015, 4, 5, 17, 53, 2, tzinfo=timezone.utc)
assert venue_last_index_usd == "258.5020"
signed_file = previous / "round65" / "weekly4762" / "trades-20150406.txt"
tape = signed_file.read_bytes()
assert sha256(tape).hexdigest() == "8a6319bbd690aea50b21bb30e74c5fe90d0cb375de2ad0253ce3d6db5f91393c"
tape_rows = json.loads(tape)
last = max(row["date"] for row in tape_rows)
book = datetime(2015, 4, 6, 3, 20, 43, tzinfo=timezone.utc)
assert len(tape_rows) == 100 and int(book.timestamp()) - last == 408
assert (book - venue_last_index).total_seconds() == 34061
lookback = [row for row in tape_rows if 60 <= book.timestamp() - row["date"] <= 180]
assert not lookback

if "mdc-exact-raw" in receipts and receipts["mdc-exact-raw"]["status"] == 200:
    mdc_row = "mdc-exact-raw"
elif "mdc-policy" in receipts and receipts["mdc-policy"]["status"] == 200:
    mdc_row = "mdc-policy"
elif "mdc-exact-replayed" in receipts and receipts["mdc-exact-replayed"]["status"] == 200:
    mdc_row = "mdc-exact-replayed"
else:
    mdc_row = None
mdc_proof = proof(mdc_row, "20150317040630")[1] if mdc_row else None
if mdc_proof:
    mdc_proof["scope"] = "The archived mobile page has the heading but an empty document body. It supplies no coefficient values."

archive_keys = ("bnc-history-index", "bnc-current-index", "mdc-policy-index", "venue-bnc-records-index")
archive_queries = {key: receipts[key] for key in archive_keys}
provider_history = []
for stamp, modifier in (
    ("20150112021851", "if_"),
    ("20150217164747", "if_"),
    ("20150511222252", "id_"),
):
    history_raw, history_proof = proof("bnc-history-" + stamp + "-" + modifier, stamp)
    history = json.loads(history_raw)
    points = history["ticker_data"]
    assert (history["coin_id"], history["ticker_currency"]) == ("BTC", "USD")
    assert len(points) == 289 and points[-1] == history["last_price"]
    anchor = datetime.fromtimestamp(int(history["time_stamp"]), tz=timezone.utc)
    provider_history.append({
        **history_proof,
        "last_sample_utc": anchor.isoformat(),
        "point_count": len(points),
        "inferred_first_sample_utc_at_documented_five_minute_cadence": (anchor - timedelta(minutes=5 * (len(points) - 1))).isoformat(),
        "per_sample_timestamps": False,
    })
candidate_dates = (datetime(2014, 8, 29, 16, 58, 19, tzinfo=timezone.utc), book)
assert not any(
    datetime.fromisoformat(row["inferred_first_sample_utc_at_documented_five_minute_cadence"])
    <= candidate <= datetime.fromisoformat(row["last_sample_utc"])
    for row in provider_history for candidate in candidate_dates
)
price = Decimal("509.21")
band = Decimal("60")
report = {
    "strategy_id": 4762,
    "status": "Pending · dated 796 order-admission bands verified",
    "coverage": [[4762, "Pending · dated 796 order-admission bands verified",
                  "August 2014 issuer rules tie the $60 weekly-contract price bounds to the prior-hour BraveNewCoin index. March 2015 rules document entry and close limits using lagged contract prints and that index. The last native April benchmark is 9h27m41s before the candidate book, and the signed tape stops 408s before it. Admission and ordered fills remain unverified."]],
    "results": [],
    "source_evidence": {
        "august_rules": {
            "url": "https://web.archive.org/web/20140829213820id_/https://796.com/help/futures.html",
            "sha256": old_hash,
            "capture_utc": "2014-08-29T21:38:20+00:00",
        },
        "march_dynamic_limit": dynamic,
        "march_weekly_diagram": diagram_proof,
        "march_bnc_policy": bnc,
        "march_market_dynamic_coefficient": mdc_proof,
        "april_order_page": order,
        "april_venue_bnc_table": venue_bnc,
        "archive_queries": archive_queries,
        "provider_history_captures": provider_history,
    },
    "august_2014": {
        "previous_weekly_settlement_usd": "507.40",
        "actual_rules": "The BTC band from $500 inclusive to $600 exclusive applies to the previous settlement. The issuer states a price limitation of $60 above and below its previous-hour BraveNewCoin weighted-average reference. It also names BNC as the matching-limit reference and dates the new settlement methodology to August 16, 2014.",
        "illustrative_entry_limit_usd": str(price),
        "benchmark_interval_if_both_limit_bounds_apply_usd": [str(price - band), str(price + band)],
        "boundary": "No timestamped BNC sample sequence or source order acknowledgment was verified for the August 29 entry.",
    },
    "march_2015": {
        "buy_max_formula": "min(lagged_contract_high + 0.008*MDC, latest_BNC_index + 0.1*MDC)",
        "sell_min_formula": "max(lagged_contract_low - 0.008*MDC, latest_BNC_index - 0.1*MDC)",
        "lagged_contract_reference": "High for buys and low for sells over the 60–120 seconds preceding admission. If empty, use the 120–180 second window. If also empty, use the last trade preceding that window.",
        "applicability": "New long entries and short closes are buy orders. New short entries and long closes are sell orders. System-submitted stop and liquidation closes are subject to the limit. Orders already standing may match beyond the current price bounds.",
        "historical_index_endpoint": "http://api.bravenewcoin.com/ticker/bnc_ticker_btc_data.json",
        "index_history_scope": "Three recovered payloads contain 289 index prices each and a single latest UTC timestamp. Using the documented five-minute cadence implies a 24-hour range for each. None contains either previously isolated quote date. Two other indexed captures returned HTTP 429 in both replay modes.",
        "boundary": "The March capture dates these formulas by March 16. Their first activation date is undetermined. The August 2014 run must use a date-supported rule.",
    },
    "april_2015": {
        "book_capture_utc": book.isoformat(),
        "last_available_signed_print_utc": datetime.fromtimestamp(last, tz=timezone.utc).isoformat(),
        "seconds_from_last_available_signed_print": 408,
        "available_prints_in_combined_reference_windows": len(lookback),
        "archived_venue_index_display_rows": len(venue_points),
        "archived_venue_index_distinct_points": len({row[1] for row in venue_points}),
        "archived_venue_latest_index_utc": venue_last_index.isoformat(),
        "archived_venue_latest_index_usd": venue_last_index_usd,
        "archived_venue_latest_poll_utc": venue_last_loaded.isoformat(),
        "seconds_from_venue_latest_index_to_book": int((book - venue_last_index).total_seconds()),
        "boundary": "The archived API response covers 100 prints and ends before both needed windows. The blank windows establish missing coverage. The issuer's order page is a login redirect.",
    },
    "remaining_evidence": "Causal maker/taker book or equivalent matching data, the actual admission inputs or native responses, four-decimal handling, and attributable order/position and fee records through a full close.",
}
out = folder / "round126-4762-order-admission.json"
out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"{out.name} {sha256(out.read_bytes()).hexdigest()}")

