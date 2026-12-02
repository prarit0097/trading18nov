from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
import json

here = Path(__file__).parent
research = here.parents[1]
round65 = research / "round65" / "weekly4762"
round107 = research / "round107" / "legacy4762"
round107_report = json.loads((round107 / "fmz-native-round107-4762-796-overlap.json").read_bytes())
sources = {}

def evidence(name, path, url, expected):
    raw = path.read_bytes()
    actual = sha256(raw).hexdigest()
    assert actual == expected, (name, actual, expected)
    sources[name] = {"url": url, "sha256": actual, "bytes": len(raw), "source_file": path.name}
    return raw

def receipt(name, path, item):
    return evidence(name, path, item["url"], item["sha256"])

def fetch_record(manifest, key):
    item = json.loads((here / manifest).read_bytes())[key]
    assert item["status"] == 200 and item["final_url"] == item["url"]
    return receipt(key, here / (key + ".raw"), item)

for key in ("strategy", "rules", "settlement"):
    item = round107_report[key]
    receipt(key, round65 / item["source_file"], item)
for key in ("entry_book", "api_documentation", "signed_trade_history"):
    item = round107_report["book_and_trade_witnesses"][key]
    receipt(key, (round107 if key == "entry_book" else round65) / item["source_file"], item)
item = round107_report["official_trade_csv"]["2014_directory"]
archive_schema = receipt("official_trade_schema", round107 / item["source_file"], item)
assert b"type: Aggressive order direction" in archive_schema
assert b"Sell Limit Order" in archive_schema

publisher = evidence("publisher", round65 / "publisher.txt", "https://www.fmz.com/strategy/3648",
                     "4da883fd1e3840882c706e7f2614da5c04f0af8c19e72621ca95e82b910de7e2")
assert b'2015-01-02 15:52:17' in publisher
older = fetch_record("supplement-fetch.json", "original-pinned")
companion = fetch_record("supplement-fetch.json", "companion-pinned")
assert b'OpAmount     0.1 ' in older and b'exchange.SetContractType("week")' in older
assert b'precision = _IsOKCoin ? 3 : 2' in companion
assert b'_Is796 = eName.indexOf("796")' in companion
assert b'_IsBitVC = eName.indexOf("BitVC")' in companion
trade_landing = fetch_record("supplement-fetch.json", "trade-api-aug-new")
assert b'/wiki/api.html' in trade_landing and b'/wiki/errno.html' in trade_landing
for key in ("wiki-near-api1", "wiki-near-api2"):
    assert json.loads(fetch_record("history-fetch.json", key)) == []
june_schedule = fetch_record("history-fetch.json", "fee-raw-retry")
march_schedule = fetch_record("supplement-fetch.json", "fees-march-new")
assert b'<td>0.1%</td>' in june_schedule and b'<td>0.03%</td>' in june_schedule
assert b'will only be charged at time of closing positions' in june_schedule
assert march_schedule.count(b'0.03%') >= 7
match_page = fetch_record("matching-exact-fetch.json", "matching-exact-id_").decode("utf-8")
for witness in ("只提供限价委托订单", "先进入订单簿", "384.30", "等待市场上再次出现", "才会为该订单的盈亏进行对账"):
    assert witness in match_page, witness

book_time = datetime.fromisoformat(round107_report["entry_book"]["capture_utc"])
book_price = Decimal(round107_report["entry_book"]["best_ask_usd"])
trade_size = Decimal(round107_report["conditional_order_arithmetic"]["configured_open_size_btc"])
assert Decimal(round107_report["entry_book"]["best_ask_btc"]) >= trade_size
limit_price = book_price + Decimal("0.10")
print_rows = json.loads((round65 / "trades-20140829.txt").read_bytes())
later = sorted(
    (row for row in print_rows if row["date"] > int(book_time.timestamp())),
    key=lambda row: int(row["tid"]),
)
assert [int(row["tid"]) for row in later] == list(range(464466, 464518))
target = book_price * Decimal("1.002")
stop = book_price * Decimal("0.999")
first = next(row for row in later if row["type"] == "buy" and Decimal(row["price"]) > target)
prior = later[:later.index(first)]
assert int(first["tid"]) == 464478 and Decimal(first["amount"]) / 2 >= trade_size
assert min(Decimal(row["price"]) for row in prior) > stop
assert min(Decimal(row["price"]) for row in later) > limit_price * Decimal("0.999")
assert max(Decimal(row["price"]) for row in later) < (limit_price * Decimal("1.002")).quantize(
    Decimal(".01"), rounding=ROUND_DOWN
)
result = {
    "id": 4762,
    "status": "Pending · venue price priority documented, causal entry and close acceptance unverified",
    "sources": sources,
    "source_revision": {
        "scored_source": "Round 107 archived 2019 revision, publisher settings 1 BTC and this_week",
        "historical_fork": "BotVS 3648 source in a 2016-04-03 public fork requires 796, week and 0.1 BTC by default. It passes four-decimal prices into Buy and Sell as does the later source. FMZ gives the strategy page publication as 2015-01-02. An August 2014 test is consequently retrospective.",
        "companion": "Zero's BotVS strategy 1484 code floors open and close prices to two decimals when the adapter is not OKCoin and detects 796 and BitVC separately. This is a client convention, not an adapter acceptance or transformation guarantee.",
    },
    "venue": {
        "2014_rules": "Limit opens queue for matching, closing a long enters a sell order, unfilled orders are cancellable and expiry clears remaining orders. No opening fee. The contemporaneous rule describes 0.03% on closing volume and uses the same rate for VIP3.",
        "fee_version": "June 2014 formal schedule shows tiered 0.03%-0.10% closing commission. March 2015 formal schedule shows 0.03% for VIP0-VIP6, calculated only on executed close volume. The August rule is the nearest date for the tested contract.",
        "matching_spec_2015_03_17": "The venue documents limit-only, serial intake, best price first, FIFO at equal prices, executions at resting prices in its worked example, and resting unfilled quantity. A close order's P&L reconciles after all partial matches and can still lag for a single-price maker close. The archive does not date when these exact matching rules were introduced.",
        "side": "The July 2014 venue trade schema defines buy as an incoming buyer matching a resting sell and sell as its reverse. The same venue public API tape shows the labeled buy and sell prints and two-decimal prices.",
    },
    "arithmetic": {
        "entry_book_utc": book_time.isoformat(),
        "book_ask_usd": str(book_price),
        "entry_limit_usd": str(limit_price),
        "entry_size_btc": str(trade_size),
        "post_book_prints": len(later),
        "first_post_book_print_delay_seconds": later[0]["date"] - int(book_time.timestamp()),
        "first_post_book_print": later[0],
        "pre_target_min_usd": str(min(Decimal(row["price"]) for row in prior)),
        "tape_min_usd": str(min(Decimal(row["price"]) for row in later)),
        "tape_max_usd": str(max(Decimal(row["price"]) for row in later)),
        "conditional_ask_fill_stop_usd": str(stop),
        "conditional_ask_fill_target_usd": str(target),
        "conditional_ask_fill_target_cents_floor_usd": str(target.quantize(Decimal(".01"), rounding=ROUND_DOWN)),
        "conditional_ask_fill_target_cents_nearest_usd": str(target.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)),
        "first_strict_buy_trade_through": first,
        "conditional_limit_fill_stop_usd": str(limit_price * Decimal("0.999")),
        "conditional_limit_fill_target_usd": str(limit_price * Decimal("1.002")),
    },
    "eligibility": {
        "entry": "The crossing buy can execute 1 BTC at the displayed ask if it arrives while 20.16 BTC is still available. Display and match times are separate. The no-fill branch remains feasible because the book might change by cancellation or repricing without a public trade. The source cancels any surviving entry on the first post-submit loop after Sleep(1000), subject to returned calls and cancellation acknowledgement. The first public print 29 seconds later is itself buyer-initiated, so it provides no evidence of a resting entry fill.",
        "exit": "An accepted resting sell at 509.5170 or under either cent rounding convention, present before trade 464478, is inside that buy's demonstrated reach. The observed 10 BTC size is sufficient even halved. This supports a conditional counterfactual exit under published best-price matching. The source retries ten times then aborts if it receives no ID, and native acceptance and position confirmation are not observable. A fill at the 508.60 limit produces 509.6172, above the entire 509.59 maximum recorded later.",
        "remaining_dependency": "Timestamped arrival, quote-state/order updates or an equivalent documented replay rule, native treatment of four-decimal price and back-to-back order and position reports. A dated account/order trace or bounded venue-native matching replay can establish these. Neither observed trade-through nor published matching rules alone establishes the entry or accepted close.",
    },
    "historical_trades": None,
    "results": [],
}
output = here / "fmz-native-round108-4762-matching-boundary.json"
output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"{output.name} {sha256(output.read_bytes()).hexdigest()}")
print(json.dumps(result["arithmetic"], indent=2))
