"""Reconcile two isolated original-script runs with the dated OKX book and signed trades."""

import csv
import gzip
import hashlib
import io
import json
import sys
import tarfile
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

base, archive_dir, report = map(Path, sys.argv[1:4])
box = base / "sandbox"
quarter, weekly = "BTC-USD-260925", "BTC-USD-260904"
markets = [quarter, weekly]
one = D(1)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(name):
    return json.loads(gzip.decompress((box / name).read_bytes()), parse_float=D)


def close(a, b, tolerance=D("1e-12")):
    assert abs(D(a) - D(b)) < tolerance, (a, b)


def json_file(data):
    return json.dumps(data, ensure_ascii=False, indent=2, default=float) + "\n"


raw_book = next(base.glob("*.tar.gz"))
raw_trades = next(archive_dir.glob("*trades*.zip"))
receipt = load("replay2.json.gz")
assert receipt == load("replay3.json.gz")
job = load("study.json.gz")
assert sha(box / "study.json.gz") == receipt["inputSha256"]
assert sha(box / "prints.json.gz") == receipt["printInputSha256"]
assert hashlib.sha256(job["source"].encode()).hexdigest() == receipt["sourceSha256"]
assert sha(box / "replay.cjs") == receipt["workerSha256"]
assert sha(raw_book) == receipt["marketHashes"]["book"]
assert sha(raw_trades) == receipt["marketHashes"]["trades"]
assert sha(base / "1119.md") == receipt["marketHashes"]["source_document"]
assert sha(base / "144406.html") == receipt["marketHashes"]["form"]
assert job["params"] == {
    "_Begin": 1,
    "_Add": 1,
    "_Profit": 1,
    "_Count": 10,
    "_ContractNum": 1,
}
start, stop = job["start"], job["end"]
assert stop - start == (172797 - 1) * 500
assert start == 1788393601000 and stop == 1788479999000

# Recover entry depth separately from the primary book, using decimal values.
book_at_entry = {}
with tarfile.open(raw_book, "r:gz") as f:
    for market in markets:
        member = f.getmember(market + "-L2orderbook-400lv-2026-09-03.data")
        reader = f.extractfile(member)
        book = {"bids": {}, "asks": {}}
        clock = -1
        for line in reader:
            event = json.loads(line)
            t = int(event["ts"])
            if t > start:
                break
            assert t >= clock and event["instId"] == market
            clock = t
            if event["action"] == "snapshot":
                book = {"bids": {}, "asks": {}}
            for side in book:
                for price, qty, _ in event[side]:
                    p, q = D(price), D(qty)
                    if q:
                        book[side][p] = q
                    else:
                        book[side].pop(p, None)
        book_at_entry[market] = (clock, book)

fee = D(0)
available = [book_at_entry[quarter][1]["bids"], book_at_entry[weekly][1]["asks"]]
hedge = [[], []]
witness_use = defaultdict(D)
groups = receipt["tradeLog"]
assert len(groups) == 20
trade_evidence = {}
with ZipFile(raw_trades) as z, z.open(z.namelist()[0]) as f:
    trade_reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))
    for row in trade_reader:
        if row["instrument_name"] == quarter and int(row["trade_id"]) == 1949075:
            assert not trade_evidence
            trade_evidence = row
assert trade_evidence["side"] == "buy" and trade_evidence["source"] == "0"

for idx, order in enumerate(groups):
    side = idx % 2
    market = markets[side]
    assert order["id"] == idx + 1 and order["time"] == start
    assert order["instrument"] == market and order["quote"] == book_at_entry[market][0]
    assert order["direction"] == ("sell" if side == 0 else "buy")
    assert not order["rejected"] and order["resting"] == 0
    assert sum(D(x["q"]) for x in order["fills"]) == order["qty"] == one
    for fill in order["fills"]:
        qty, price = D(fill["q"]), D(fill["p"])
        assert not fill["closed"]
        if "witness" in fill:
            assert side == 0 and D(order["limit"]) == price
            w = fill["witness"]
            assert int(trade_evidence["trade_id"]) == w["id"]
            assert int(trade_evidence["created_time"]) == w["when"] > order["time"]
            assert D(trade_evidence["price"]) == D(w["price"]) > price
            assert D(trade_evidence["size"]) == D(w["amount"])
            witness_use[w["id"]] += qty
            assert witness_use[w["id"]] <= D(w["amount"])
            rate = D("0.0002")
            effective = w["when"]
        else:
            p = max(available[side]) if side == 0 else min(available[side])
            assert price == p
            assert (
                (price >= D(order["limit"]))
                if side == 0
                else (price <= D(order["limit"]))
            )
            assert available[side][p] >= qty
            available[side][p] -= qty
            if not available[side][p]:
                del available[side][p]
            rate = D("0.0005")
            effective = start
        paid = qty * 100 / price * rate
        close(paid, fill["fee"])
        fee += paid
        hedge[side].append((effective, qty, price, paid))
assert witness_use == {1949075: D(7)}
for i, p in enumerate(hedge):
    assert sum(x[1] for x in p) == 10
    assert list(p) == sorted(p, key=lambda x: x[0])
    assert sum(D(x["quantity"]) for x in receipt["open"][i]) == 10

# Validate the source predicate and every cyclic mark independently.
initial = D("0.2")
peak, dd = initial, D(0)
min_cover = None
for i, (qrow, wrow) in enumerate(
    zip(job["books"][quarter], job["books"][weekly], strict=True)
):
    now = start + i * 500
    assert max(qrow[0], wrow[0]) <= now
    qbid, qask = qrow[1][0][0], qrow[2][0][0]
    wbid, wask = wrow[1][0][0], wrow[2][0][0]
    assert qbid < qask and wbid < wask
    close_spread = D(qask - wbid) / 10
    min_cover = close_spread if min_cover is None else min(min_cover, close_spread)
    assert close_spread >= 9
    if i == 0:
        assert D(qbid - wask) / 10 > 10
        assert groups[0]["limit"] == D(qbid) / 10 - 5
        assert groups[1]["limit"] == D(wask) / 10 + 5
    mids = [D(qbid + qask) / 20, D(wbid + wask) / 20]
    expenses, mark = D(0), D(0)
    for s in [0, 1]:
        leg_quantity, leg_expenses, leg_mark = D(0), D(0), D(0)
        for timestamp, qty, price, paid in hedge[s]:
            if timestamp <= now:
                leg_quantity += qty
                leg_expenses += paid
                leg_mark += (
                    (-1 if s == 0 else 1) * qty * 100 * (one / price - one / mids[s])
                )
        assert (
            D("0.1") - leg_expenses + min(leg_mark, D(0)) > leg_quantity * 100 / mids[s]
        )
        expenses += leg_expenses
        mark += leg_mark
    equity = initial - expenses + mark
    dd = max(dd, peak - equity)
    peak = max(peak, equity)
assert receipt["checks"] == 2 * 172797 and receipt["statuses"] == 172797
assert receipt["lastMark"]["time"] == stop
assert receipt["lastMark"]["midpoints"] == mids
close(receipt["lastMark"]["fees"], fee)
close(receipt["lastMark"]["equity"], equity)
close(receipt["lastMark"]["unrealized"], mark)
close(receipt["maxMarkDrawdown"], dd)
assert receipt["lastMark"]["realized"] == 0
for ts, qty, px, paid in [p for leg in hedge for p in leg]:
    assert start <= ts <= stop and qty > 0 and px > 0 and paid > 0
record = {
    "coverage": [
        [
            1119,
            "Tested · original OKEx REST calendar hedge on dated BTC contracts",
            "The unchanged JavaScript and exact published defaults run against synchronized official BTC quarter and last weekly L2, with shared liquidity, causal signed prints and separately reconciled BTC balance. Ten paired opens fully modelled and zero exit triggers in this day.",
        ]
    ],
    "results": [
        {
            "id": 1119,
            "market": "OKX BTC-USD-260925 / BTC-USD-260904 inverse pair",
            "quote_currency": "BTC",
            "period": "2026-09-03 00:00:01–23:59:59 UTC",
            "interval": "Recorded L2 and signed trades / source 500 ms polls",
            "group": "Original JavaScript / OKEx REST calendar hedge",
            "exit": "Ten paired hedges open at study cutoff",
            **dict.fromkeys(
                (
                    "gross",
                    "fees",
                    "after_fees",
                    "net",
                    "execution",
                    "funding",
                    "gross_dd",
                    "fee_dd",
                    "net_dd",
                    "net_dd_pct",
                    "gross_wins",
                    "fee_wins",
                    "net_wins",
                    "trades",
                ),
                0,
            ),
            "unsettled": 10,
        }
    ],
    "source": {
        "publisher": "https://www.fmz.com/strategy/144406",
        "archive_commit": "7853bb2bf262c4567ac238d3552d97f0e50cb801",
        "source_document_sha256": receipt["marketHashes"]["source_document"],
        "script_sha256": receipt["sourceSha256"],
        "publisher_html_sha256": receipt["marketHashes"]["form"],
        "params": job["params"],
        "contract_discontinuation": "https://www.okx.com/zh-hans-sg/help/okx-to-discontinue-weekly-expiry-dates-for-coin-margined-expiry-futures",
        "expiry_and_face_spec": "https://www.okx.com/en-us/help/expiry-futures",
        "orderbook_index_api": "https://app.okx.com/api/v5/public/market-data-history?module=4&instType=FUTURES&instFamilyList=BTC-USD&dateAggrType=daily&begin=1788436800000&end=1788436800000",
        "orderbook_input": "https://static.okx.com/cdn/okx/match/orderbook/pro/L2/400lv/daily/20260903/BTC-USD-futureschain-L2orderbook-400lv-2026-09-03.tar.gz",
        "trades_input": "https://static.okx.com/cdn/okex/traderecords/trades/monthly/202609/BTC-USD-futureschain-trades-2026-09.zip?v=1001",
    },
    "proof": {
        "raw_market_sha256": {"book": sha(raw_book), "trades": sha(raw_trades)},
        "input_sha256": receipt["inputSha256"],
        "signed_input_sha256": receipt["printInputSha256"],
        "identical_isolated_receipts_sha256": sha(box / "replay2.json.gz"),
        "worker_sha256": receipt["workerSha256"],
        "node_sha256": sha(box / "node.exe"),
        "launcher_sha256": sha(box / "sandbox.ps1"),
        "polls_each_instrument": 172797,
        "marks_independently_reconciled": 172797,
        "market_coverage": job["counts"],
        "minimum_exit_spread_usd": min_cover,
        "maximum_exit_threshold_usd": 9,
        "marketable_legs": 13,
        "resting_short_fills": 7,
        "resting_remaining": 0,
        "rejected": 0,
        "strict_through_trade": {
            **trade_evidence,
            "modeled_quantity": witness_use[1949075],
        },
    },
    "terminal": {
        "quarter_shorts": 10,
        "weekly_longs": 10,
        "closed_round_trips": 0,
        "closed_win_rate": None,
        "marked_gross_btc": mark,
        "fees_paid_btc": fee,
        "marked_net_btc": equity - initial,
        "marked_max_drawdown_btc": dd,
        "collateral_btc": initial,
    },
    "method": [
        "The publisher supplied the strategy, parameter defaults and tenor choices. The replay selected the last complete trading day before the weekly contract ended and provided 0.1 BTC per exchange object.",
        "Historical book and signed trade data drive a custom FMZ host adapter in an offline Windows AppContainer. The source code and its 500 ms loop are unchanged.",
        "Consume available dated book levels once across all simultaneous intents. Resting sells require distinct later signed taker-buy print volume strictly through their limits in order submission order. Fills are conditional on the model, with no observed private queue identity or measured order entry latency.",
        "Fees are modeled at 0.05% taker and 0.02% maker. BTC inverse mark variation uses contemporaneous top-of-book midpoint and $100 face. No forced close, settlement, funding or roll crosses the chosen day.",
        "The workbook performance row records closed-lot P&L, fees and drawdown. The open-inventory fees, unrealized marks and mark-equity drawdown are reported separately here.",
    ],
}
report.write_text(json_file(record), encoding="utf-8", newline="\n")
print(json_file({"proof": record["proof"], "terminal": record["terminal"]}))
