from bisect import bisect_left, bisect_right
from collections import deque
import csv
from datetime import UTC, datetime
from decimal import Decimal as D, ROUND_DOWN
from hashlib import sha256
import io
import json
from pathlib import Path
import zipfile

HERE = Path(__file__).resolve().parent
START = 1635724800000000
STOP = 1635732000000000
FEE = D("0.0004")
QUANTITY_STEP = D("0.001")
PRICE_TICK = D("0.01")
MIN_NOTIONAL = D(5)
SEED = D(1000)
MANIFEST_SHA = "d57932b126418588688b99d3bbc990e21f103c7e74272c398e72e5ab8b3254cb"
RAW_SHA = "978383a9b16434d73b9e105eb7d9157f5565d51f2ba21fcdff607e8680f33ab6"
SYMBOLS = "BTC,ETH,BCH,XRP,EOS,LTC,TRX,ETC,LINK,XLM,ADA,XMR,DASH,ZEC,XTZ,BNB,ATOM,ONT,IOTA,BAT,VET,NEO,QTUM,IOST".split(",")


def utc(us):
    return datetime.fromtimestamp(us / 1_000_000, UTC).isoformat()


def quant(value, precision):
    return D(str(value)).quantize(D(1).scaleb(-precision), rounding=ROUND_DOWN)


def n(value, precision):
    return float(quant(value, precision))


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def official_archive(suffix):
    name = f"ETHUSDT-{suffix}.zip"
    archive = HERE / name
    check = (HERE / (name + ".CHECKSUM")).read_text().split()
    assert check == [hash_file(archive), name]
    return archive, check[0]


def select_funding():
    archive, digest = official_archive("fundingRate-2021-11")
    with zipfile.ZipFile(archive) as zipped, zipped.open(zipped.namelist()[0]) as raw:
        reader = csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8"))
        events = [r for r in reader if int(r["calc_time"]) < START // 1000 + 86_400_000]
    assert len(events) == 3 and all(r["funding_interval_hours"] == "8" for r in events)
    assert int(events[0]["calc_time"]) < (START + 5_000_000) // 1000
    assert int(events[1]["calc_time"]) > STOP // 1000
    return {"sha256": digest, "utc_day_first_three": events,
            "charge_in_modeled_nonflat_interval": "0"}


def market_native_prices(windows):
    archive, digest = official_archive("aggTrades-2021-11-01")
    ranges = sorted(windows)
    windows_seen = {t: {"count": 0, "min_price": None, "max_price": None,
                        "quantities_observed": set(), "prices_observed": set()} for t in ranges}
    sizes = set()
    prices = set()
    rows = 0
    prior_milli = 0
    with zipfile.ZipFile(archive) as zipped, zipped.open(zipped.namelist()[0]) as raw:
        for row in csv.reader(io.TextIOWrapper(raw, encoding="utf-8")):
            t = int(row[5]) * 1000
            if t > STOP:
                break
            assert t >= START and t >= prior_milli
            prior_milli = t
            rows += 1
            price, size = D(row[1]), D(row[2])
            assert price % PRICE_TICK == 0 and size % QUANTITY_STEP == 0
            if size <= D("0.01"):
                sizes.add(size)
            prices.add(price)
            for clock in ranges[bisect_left(ranges, t - 250_000):bisect_right(ranges, t + 250_000)]:
                w = windows_seen[clock]
                w["count"] += 1
                w["min_price"] = price if w["min_price"] is None else min(w["min_price"], price)
                w["max_price"] = price if w["max_price"] is None else max(w["max_price"], price)
                w["quantities_observed"].add(size)
                w["prices_observed"].add(price)
    assert D("0.001") in sizes and D("0.004") in sizes
    assert any(p + PRICE_TICK in prices for p in prices)
    for clock, window in windows_seen.items():
        observed_prices = window.pop("prices_observed")
        window["modeled_prices_with_an_independent_nearby_trade_print"] = sorted(
            p for p in windows[clock] if p in observed_prices)
        window["quantities_observed"] = sorted(window["quantities_observed"])
    return {"sha256": digest, "archive_rows_in_window": rows, "minimum_observed_quantity": min(sizes),
            "observed_quantity_0.004": True, "observed_price_increment_0.01": True,
            "trade_witness_within_250ms_each_decision": {utc(t): row for t, row in windows_seen.items()}}


class QuoteCursor:
    def __init__(self, path):
        self.file = path.open(newline="", encoding="utf-8")
        self.rows = csv.DictReader(self.file)
        self.next = next(self.rows, None)
        self.current = None

    def asof(self, clock):
        while self.next and int(self.next["local_timestamp"]) <= clock:
            self.current = self.next
            self.next = next(self.rows, None)
        assert self.current
        return self.current


class IndependentLedger:
    def __init__(self, delay, allow_partial, quote_file):
        self.delay = delay
        self.allow_partial = allow_partial
        self.book = QuoteCursor(quote_file)
        self.qty = D(0)
        self.cash = SEED
        self.peak = SEED
        self.max_dd = D(0)
        self.lots = deque()
        self.fills = []
        self.matched = []
        self.campaign_count = 0
        self.attempts = []
        self.total_fees = D(0)
        self.minimum_balance = SEED

    def mark(self, mid):
        value = self.cash
        for lot in self.lots:
            value += lot["size"] * (mid - lot["price"])
        self.peak = max(self.peak, value)
        self.max_dd = max(self.max_dd, self.peak - value)
        self.minimum_balance = min(self.minimum_balance, value)

    def step(self, time, target, diff, eth):
        bid, ask = D(eth["bid_price"]), D(eth["ask_price"])
        mid = (bid + ask) / 2
        self.mark(mid)
        ask_value = n(float(self.qty) * float(ask), 2)
        bid_value = n(float(self.qty) * float(bid), 2)
        if target - ask_value >= 20 and diff > -.5:
            direction, side, limit = 1, "ask", ask
        elif target - bid_value <= -20 and diff < .5:
            direction, side, limit = -1, "bid", bid
        else:
            return
        qty = quant(20 / float(limit), 3)
        assert qty >= QUANTITY_STEP and qty * limit >= MIN_NOTIONAL
        assert limit % PRICE_TICK == 0
        receipt_time = time + self.delay * 1000
        if receipt_time > STOP:
            return
        quote = self.book.asof(receipt_time)
        price = D(quote[side + "_price"])
        size = D(quote[side + "_amount"])
        row = {"utc": utc(time), "side": "BUY" if direction > 0 else "SELL", "limit": limit,
               "quantity": qty, "visible_book_price": price, "visible_book_amount": size,
               "relay_us": int(quote["local_timestamp"]), "exchange_us": int(quote["timestamp"])}
        self.attempts.append(row)
        if (price - limit) * direction > 0:
            row["outcome"] = "price_outside_ioc"
            return
        if size < qty and not self.allow_partial:
            row["outcome"] = "insufficient_l1_for_full_size"
            return
        executed = quant(min(size, qty), 3)
        assert executed > 0 and executed <= qty
        row["outcome"] = "full" if executed == qty else "partial"
        after = self.qty + executed * direction
        fee = executed * price * FEE
        self.total_fees += fee
        self.cash -= fee
        while self.lots and self.lots[0]["size"] * direction < 0 and executed > 0:
            lot = self.lots[0]
            matched = min(abs(lot["size"]), executed)
            pnl = (price - lot["price"]) * matched * -direction
            self.cash += pnl
            self.matched.append(dict(entry_utc=lot["utc"], close_utc=utc(time),
                                     initial_side="BUY" if direction < 0 else "SELL",
                                     quantity=matched, entry_price=lot["price"], close_price=price,
                                     gross=pnl, matched_fees=matched * (price + lot["price"]) * FEE,
                                     net=pnl - matched * (price + lot["price"]) * FEE))
            lot["size"] += matched * direction
            executed -= matched
            if lot["size"] == 0:
                self.lots.popleft()
        if executed > 0:
            self.lots.append({"size": executed * direction, "price": price, "utc": utc(time)})
        if self.qty and after == 0:
            self.campaign_count += 1
        self.qty = after
        assert after == sum((lot["size"] for lot in self.lots), D(0))
        row["position_after"] = after
        self.fills.append(row)
        self.mark(mid)


def replay_all():
    quote_folder = HERE / "extended-quotes"
    receipt_file = quote_folder / "archive-quotes-manifest.json"
    assert hash_file(receipt_file) == MANIFEST_SHA
    receipts = json.loads(receipt_file.read_bytes())
    raw_path = HERE / "round110-4629-extended-eth.json"
    assert hash_file(raw_path) == RAW_SHA
    raw = json.loads(raw_path.read_bytes())
    assert set(SYMBOLS) == set(receipts)
    cursors = {}
    for symbol in SYMBOLS:
        path = quote_folder / f"{symbol}.csv"
        assert hash_file(path) == receipts[symbol]["bounded_slice_sha256"]
        cursors[symbol] = QuoteCursor(path)
    ledgers = [IndependentLedger(delay, partial, quote_folder / "ETH.csv")
               for partial in (False, True) for delay in (0, 25, 100, 250)]
    basis = None
    for time in range(START + 5_000_000, STOP + 1, 5_000_000):
        snapshot = {s: cursor.asof(time) for s, cursor in cursors.items()}
        quote_sums = {s: float(q["ask_price"]) + float(q["bid_price"]) for s, q in snapshot.items()}
        ratios = {s: quote_sums[s] / quote_sums["BTC"] for s in SYMBOLS}
        if basis is None:
            basis = ratios
            diff = 0.0
        else:
            basis = {s: basis[s] * .999 + .001 * ratios[s] for s in SYMBOLS}
            level = {s: n(ratios[s] / basis[s], 4) for s in SYMBOLS}
            average = n(sum(level.values()) / len(level), 4)
            diff = n(level["ETH"] - average, 4)
        target = -50 * n(diff / .01, 3)
        for ledger in ledgers:
            ledger.step(time, target, diff, snapshot["ETH"])
    seen = {}
    summaries = []
    for i, ledger in enumerate(ledgers):
        if not ledger.allow_partial:
            reference = raw["runs"][i]
            assert ledger.campaign_count == reference["window_closes"]
            assert ledger.qty == D(reference["terminal_qty"])
            assert ledger.max_dd == D(reference["peak_to_trough_midpoint_drawdown"])
            assert ledger.total_fees == D(reference["total_conditional_fees"])
            assert len(ledger.matched) == len(reference["closed"])
            assert len(ledger.attempts) == len(reference["attempts"])
            for independent, prior in zip(ledger.attempts, reference["attempts"]):
                outcome = "conditional_full_fill" if independent["outcome"] == "full" else independent["outcome"]
                assert outcome == prior["status"]
                assert tuple(independent[k] for k in ("utc", "side", "relay_us", "exchange_us")) == (
                    prior["utc"], prior["side"], prior["book_receipt_us"], prior["book_exchange_us"])
            for close, prior in zip(ledger.matched, reference["closed"]):
                assert close["net"] == D(prior["net"])
        for fill in ledger.fills:
            t = int(datetime.fromisoformat(fill["utc"]).timestamp()) * 1_000_000
            seen.setdefault(t, set()).add(fill["visible_book_price"])
        summaries.append(dict(delay_ms=ledger.delay, partial_l1=ledger.allow_partial,
                              terminal_qty=ledger.qty, fills=ledger.fills, matched_lots=ledger.matched,
                              full_flattenings=ledger.campaign_count,
                              total_fees_including_open_lot=ledger.total_fees,
                              eth_midpoint_max_drawdown=ledger.max_dd))
    return summaries, seen


def main():
    runs, seen = replay_all()
    for run in runs:
        first = run["matched_lots"][0]
        assert first["entry_utc"] == "2021-11-01T00:02:45+00:00"
        assert first["close_utc"] == "2021-11-01T00:33:20+00:00"
        assert first["quantity"] == D("0.004")
    report = {
        "strategy_id": 4629,
        "coverage": [[4629, "Pending · Automatic ETH closure on dated quotes under a modeled fill",
                      "The unchanged 24-coin index and one-way IOC rules produce a conditional short opening and full opposite close on the November 2021 tape under all four tested delays. An independent partial-fill ledger confirms the first close. FMZ host JSON, signed timestamp handling and original portfolio startup remain unverified."]],
        "results": [],
        "november_1_validation_utc": [utc(START), utc(STOP)],
        "inputs": {"quote_slice_manifest_sha256": MANIFEST_SHA, "exact_source_trace_sha256": RAW_SHA,
                   "pinned_source_sha256": "68054f6cd423202ba1912c49a4c5626c734f2d9327eaab8e6841e66244e62bd6",
                   "published_executable_sha256": "eb429c868590b130a968bfde09e3b32552a9f9405a64b48ea7d2c97031e53484"},
        "source_boundary": {
            "same_symbol_rotation": "A short reduces through BUY when target minus signed ask-value is >=20 and diff > -0.5. A long reduces through SELL when target minus signed bid-value is <= -20 and diff < 0.5.",
            "zero_target": "At the dated first close quote, 0.004 ETH marks to 17.26 USDT, so a zero target still leaves the position open. The actual +3.45 USDT target moves the gap to 20.71 USDT and generated a 0.004 ETH order.",
            "qualifiers": "Frozen public defaults, newly initialized archival index, 1,000 USDT artificial one-way flat seed, other coins provide index inputs but their orders remain inert, visible L1 capacity only.",
            "unverified_admission": "Original source does not import json although UpdateAccount requires it. Source sends a decimal timestamp to FMZ Go/IO, while Binance takes LONG. No 2021 host proof was found for global json nor any overwrite of that supplied timestamp. Published FMZ adapter timestamp injection is generic.",
            "post_2023_rule": "Binance changed ETHUSDT minimum notional from 5 to 20 USDT on 2023-11-02. The earlier rule was used here. 2021 native trades corroborate executable grids but do not supply a venue-admission receipt.",
        },
        "references": {
            "strategy": "https://www.fmz.com/strategy/322094",
            "quote_schema": "https://docs.tardis.dev/downloadable-csv-files/data-types",
            "quote_archive_pattern": "https://datasets.tardis.dev/v1/binance-futures/quotes/2021/11/01/{SYMBOL}USDT.csv.gz",
            "september_2021_binance_base_taker_0.04_percent": "https://www.binance.com/en-IN/blog/futures/421499824684902239",
            "issuer_ETH_min_notional_change": "https://www.binance.com/en/support/announcement/detail/e4384cba297a4bd2a154be644d5d76f9",
            "binance_signed_IoC_schema": "https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Order",
            "fmz_staff_timestamp_injection": "https://www.fmz.com/bbs-topic/9931",
            "nov_2021_native_aggTrades": "https://data.binance.vision/data/futures/um/daily/aggTrades/ETHUSDT/ETHUSDT-aggTrades-2021-11-01.zip",
            "nov_2021_native_funding": "https://data.binance.vision/data/futures/um/monthly/fundingRate/ETHUSDT/ETHUSDT-fundingRate-2021-11.zip",
        },
        "native_funding": select_funding(),
        "native_trades": market_native_prices(seen),
        "independent_lot_reconciliation": runs,
    }
    output = HERE / "fmz-native-round110-4629-auto-rotations.json"
    output.write_text(json.dumps(report, default=str, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(output.name, hash_file(output))
    for run in runs:
        print(run["delay_ms"], run["partial_l1"], run["terminal_qty"], run["full_flattenings"],
              [(r["quantity"], r["net"]) for r in run["matched_lots"]])


if __name__ == "__main__":
    main()

