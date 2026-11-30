"""Cross-check FMZ #2490 against raw OKX books, signed trade receipts and inverse FIFO."""

import csv
import gzip
import hashlib
import json
import sys
from collections import defaultdict, deque
from decimal import Decimal as D
from pathlib import Path

US = 1_000_000
PERIOD = 300
FACE = D(100)
AMOUNT = 100
MAKER = D("0.0002")
TAKER = D("0.0005")
OPEN_SIDES = {"buy", "sell"}
LONG_SIDES = {"buy", "closebuy"}
BUY = {"buy", "closesell"}
MARKET = "BTC-USD-SWAP"
EXCHANGE = "okex-swap"


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def read(path):
    with gzip.open(path, "rt", encoding="utf-8") as blob:
        return json.load(blob)


def price_tick(text):
    whole, separator, fraction = text.partition(".")
    if not separator:
        return 10 * int(whole)
    assert fraction and not fraction[1:].strip("0")
    return 10 * int(whole) + int(fraction[0])


def contracts(text):
    whole, _, fraction = text.partition(".")
    assert not fraction.strip("0")
    return int(whole)


def compare(got, expected, tolerance=D("0.0000000000001")):
    assert abs(D(str(got)) - expected) <= tolerance, (got, expected)


def bump_bar(states, first, slots, received, exchanged, price, stop):
    stamp = exchanged // US // PERIOD * PERIOD
    index = (received + US - 1) // US - first
    if not (0 <= index <= stop - first and first <= stamp < stop):
        return
    previous = states.get(stamp)
    if previous is not None:
        opening, high, low, old_close = previous
        if old_close == price:
            return
        sent = (opening, max(high, price), min(low, price), price)
    else:
        sent = (price, price, price, price)
    states[stamp] = sent
    entry = [stamp, *sent]
    changes = slots[index]
    if changes and changes[-1][0] == stamp:
        changes[-1] = entry
    else:
        changes.append(entry)


def raw_trades(path, packed):
    begin, first, stop = (packed[k] for k in ("source_start", "start", "end"))
    passive = []
    normal = [[] for _ in range(stop - first + 1)]
    conservative = [[] for _ in range(stop - first + 1)]
    original_states = {}
    causal_states = {}
    clock = -1
    skewed = 0
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        assert next(reader) == [
            "exchange",
            "symbol",
            "timestamp",
            "local_timestamp",
            "id",
            "side",
            "price",
            "amount",
        ]
        for venue, symbol, ts, local, identity, direction, rate, amount in reader:
            assert venue == EXCHANGE and symbol == MARKET
            exchange = int(ts)
            local = int(local)
            assert local >= clock and direction in ("buy", "sell")
            clock = local
            if local >= stop * US:
                break
            price = price_tick(rate)
            event = max(exchange, local)
            bump_bar(original_states, first, normal, local, exchange, price, stop)
            bump_bar(causal_states, first, conservative, event, exchange, price, stop)
            skewed += int(exchange > local)
            if local >= begin * US and event < stop * US:
                passive.append(
                    [
                        event,
                        local,
                        exchange,
                        identity,
                        direction,
                        price,
                        contracts(amount),
                    ]
                )
    packed_slots = [
        [[bar[0], *(round(p * 10) for p in bar[1:])] for bar in slot]
        for slot in packed["data"]["trades"]
    ]
    assert normal == packed_slots, next(
        (
            (i, n, p)
            for i, (n, p) in enumerate(zip(normal, packed_slots, strict=True))
            if n != p
        ),
        None,
    )
    return sorted(passive), normal, conservative, skewed


def authored_orders(job, bar_updates):
    first, begin, stop = (job[k] for k in ("start", "source_start", "end"))
    quotes = job["data"]["quotes"]
    previous_bar = None
    positions = "idle"
    bars = {}
    epoch = begin
    processed = first
    read_count = idle_waits = 0
    output = []
    while epoch < stop:
        while processed <= epoch:
            for stamp, *ohlc in bar_updates[processed - first]:
                bars[stamp] = ohlc[3]
            processed += 1
        bar = max(bars)
        read_count += 1
        if bar != previous_bar:
            closes = [bars[t] for t in sorted(bars)[-20:]]
            close = closes[-1]
            quote = quotes[epoch - first]
            if positions == "long" and 10 * close < sum(closes[-10:]):
                output.append((epoch, "closebuy", quote[2], epoch, close))
                positions = "idle"
            elif positions == "short" and 10 * close > sum(closes[-10:]):
                output.append((epoch, "closesell", quote[3], epoch, close))
                positions = "idle"
            read_epoch = epoch
            epoch += 1
            idle_waits += 1
            if epoch == stop:
                break
            if positions == "idle" and 20 * close > sum(closes):
                output.append((epoch, "buy", quote[3], read_epoch, close))
                positions = "long"
            elif positions == "idle" and 20 * close < sum(closes):
                output.append((epoch, "sell", quote[2], read_epoch, close))
                positions = "short"
            previous_bar = bar
        epoch += 5
    return output, read_count, idle_waits


def raw_books(path, epochs):
    """Retain full books and level revisions only at admissible order times."""
    epochs = iter(sorted(set(epochs)))
    epoch = next(epochs, None)
    result = {}
    sides = ({}, {})
    cursor = last_snapshot = None
    assert epoch is not None
    with gzip.open(path, "rt", encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        assert next(reader) == [
            "exchange",
            "symbol",
            "timestamp",
            "local_timestamp",
            "is_snapshot",
            "side",
            "price",
            "amount",
        ]
        for serial, fields in enumerate(reader, 1):
            venue, symbol, when, local, snapshot, side, raw_price, raw_qty = fields
            assert (venue, symbol) == (EXCHANGE, MARKET)
            local = int(local)
            if cursor is not None:
                assert local >= cursor[0]
            while epoch is not None and local > epoch * US:
                assert cursor and max(cursor) <= epoch * US
                result[epoch] = (
                    cursor,
                    (
                        sorted(sides[0].items(), reverse=True),
                        sorted(sides[1].items()),
                    ),
                )
                epoch = next(epochs, None)
            if epoch is None:
                break
            exchange = int(when)
            cursor = (local, exchange)
            if snapshot == "true" and cursor != last_snapshot:
                sides[0].clear()
                sides[1].clear()
                last_snapshot = cursor
            price = price_tick(raw_price)
            qty = contracts(raw_qty)
            ladder = sides[side == "ask"]
            if qty:
                ladder[price] = (qty, serial)
            else:
                ladder.pop(price, None)
    assert epoch is None
    return result


class Portfolio:
    def __init__(self, output):
        self.inventory = {"long": deque(), "short": deque()}
        self.active = {}
        self.cash = D(1)
        self.fills = deque(output["fills"])
        self.matched = deque(output["matched"])
        self.failures = []
        self.display_used = defaultdict(int)
        self.raw_level_used = defaultdict(int)
        self.reused_fills = []
        self.counts = defaultdict(int)
        self.closed = defaultdict(lambda: [D(0), D(0), 0])
        self.closed_pnl = D(0)
        self.closed_peak = D(0)
        self.closed_dd = D(0)

    @staticmethod
    def held_side(direction):
        return "long" if direction in LONG_SIDES else "short"

    def quantity(self, direction):
        return sum(lot["left"] for lot in self.inventory[direction])

    def close(self, order, qty, price, later_fee, got):
        match = deque(got["lotMatches"])
        direction = self.held_side(order["direction"])
        position = self.inventory[direction]
        scale = FACE if direction == "long" else -FACE
        filled = qty
        realization = D(0)
        closed_fees = D(0)
        while qty:
            assert position
            head = position[0]
            fill = min(head["left"], qty)
            earlier = head["fee"] * fill / head["left"]
            later = later_fee * fill / filled
            profit = scale * fill * (1 / head["price"] - 1 / price)
            match_row = match.popleft()
            packed_match = self.matched.popleft()
            assert packed_match[0] == order["id"] and match_row == packed_match[1:]
            assert match_row[:2] == [head["order"], fill]
            for actual, expected in zip(
                match_row[2:], (profit, earlier, later), strict=True
            ):
                compare(actual, expected)
            realization += profit
            closed_fees += earlier + later
            head["left"] -= fill
            head["fee"] -= earlier
            qty -= fill
            if not head["left"]:
                position.popleft()
        assert not match
        summary = self.closed[order["id"]]
        summary[0] += realization
        summary[1] += closed_fees
        summary[2] += filled
        self.closed_pnl += realization - closed_fees
        self.closed_peak = max(self.closed_peak, self.closed_pnl)
        self.closed_dd = max(self.closed_dd, self.closed_peak - self.closed_pnl)
        return realization

    def settle(self, order, qty, price_tick_value, maker, timestamp, witness):
        assert self.fills, (order["id"], qty, price_tick_value, maker)
        observed = self.fills.popleft()
        kind = "maker" if maker else "taker"
        direction = self.held_side(order["direction"])
        assert observed["kind"] == kind
        assert [observed[key] for key in ("id", "qty", "time", "side", "witness")] == [
            order["id"],
            qty,
            timestamp,
            direction,
            witness,
        ]
        price = D(price_tick_value) / 10
        assert D(str(observed["price"])) == price
        fee = qty * FACE / price * (MAKER if maker else TAKER)
        compare(observed["fee"], fee)
        if order["direction"] in OPEN_SIDES:
            self.inventory[direction].append(
                {
                    "order": order["id"],
                    "left": qty,
                    "price": price,
                    "fee": fee,
                }
            )
            gross = D(0)
            assert not observed["lotMatches"]
        else:
            gross = self.close(order, qty, price, fee, observed)
        compare(observed["gross"], gross)
        self.cash += gross - fee
        order["remainder"] -= qty
        order["total_fee"] += fee
        self.counts[kind + "_contracts"] += qty
        self.counts[kind + "_fills"] += 1

    def admitted(self, order):
        left = order["remainder"]
        direction = order["direction"]
        price = D(str(order["limit"]))
        if direction not in OPEN_SIDES:
            side = self.held_side(direction)
            reserved = sum(
                o["remainder"]
                for o in self.active.values()
                if o["direction"] not in OPEN_SIDES
                and self.held_side(o["direction"]) == side
            )
            if self.quantity(side) - reserved < left:
                return "reduce-only quantity exceeds unreserved held side"
            return None
        open_margin = sum(
            lot["left"] * FACE / lot["price"]
            for queue in self.inventory.values()
            for lot in queue
        )
        waiting_margin = sum(
            o["remainder"] * FACE / D(str(o["limit"]))
            for o in self.active.values()
            if o["direction"] in OPEN_SIDES
        )
        if self.cash - open_margin - waiting_margin < left * FACE / price * (1 + TAKER):
            return "insufficient modeled one-times collateral"
        return None

    def request(self, order, exact):
        order["remainder"] = AMOUNT
        order["total_fee"] = D(0)
        fail = self.admitted(order)
        assert order.get("rejected") == fail
        if fail:
            self.failures.append([order["id"], fail])
            return
        stamp, sides = exact
        buy = order["direction"] in BUY
        side = 1 if buy else -1
        limit = price_tick(str(order["limit"]))
        for rate, (shown, revision) in sides[buy]:
            if buy and rate > limit or not buy and rate < limit:
                break
            key = (*stamp, side, rate)
            previous = self.display_used[key]
            quantity = min(shown - previous, order["remainder"])
            if quantity > 0:
                self.display_used[key] += quantity
                self.raw_level_used[revision] += quantity
                if self.raw_level_used[revision] > shown:
                    self.reused_fills.append(
                        {
                            "order": order["id"],
                            "price_ticks": rate,
                            "size": shown,
                            "raw_level_revision_row": revision,
                            "combined_quantity": self.raw_level_used[revision],
                        }
                    )
                self.settle(
                    order,
                    quantity,
                    rate,
                    False,
                    order["time"] * US,
                    [*stamp, rate, shown, previous],
                )
            if order["remainder"] == 0:
                break
        if order["remainder"]:
            self.active[order["id"]] = order

    def consume_print(self, row, serial):
        time, local, exchange, identity, aggressor, price, quantity = row
        if aggressor == "buy":
            eligible = [
                o
                for o in self.active.values()
                if o["direction"] not in BUY and price_tick(str(o["limit"])) < price
            ]
            eligible.sort(key=lambda o: (o["limit"], o["id"]))
        else:
            eligible = [
                o
                for o in self.active.values()
                if o["direction"] in BUY and price_tick(str(o["limit"])) > price
            ]
            eligible.sort(key=lambda o: (-o["limit"], o["id"]))
        for order in eligible:
            if min(local, exchange) <= order["time"] * US:
                continue
            taken = min(quantity, order["remainder"])
            if not taken:
                break
            self.settle(
                order,
                taken,
                price_tick(str(order["limit"])),
                True,
                time,
                [serial, identity, price, row[-1]],
            )
            quantity -= taken
            if not order["remainder"]:
                del self.active[order["id"]]

    def mark(self, point):
        _, wallet, long, short, price, unrealized = point
        assert (self.quantity("long"), self.quantity("short")) == (long, short)
        compare(wallet, self.cash)
        market = D(str(price))
        value = sum(
            sign * lot["left"] * FACE * (1 / lot["price"] - 1 / market)
            for name, sign in (("long", 1), ("short", -1))
            for lot in self.inventory[name]
        )
        compare(unrealized, value)
        return value

    def finish(self, scope, orders, peak, drawdown, unrealized):
        assert not self.fills and not self.matched
        assert scope["rejections"] == self.failures
        for order in orders:
            assert order["left"] == order["remainder"]
            assert order["filled"] + order["left"] == AMOUNT
            compare(order["fee"], order["total_fee"])
        compare(scope["cash"], self.cash)
        for side, lots in scope["lots"].items():
            queue = self.inventory[side]
            for original, audited in zip(lots, queue, strict=True):
                assert (
                    original["order"] == audited["order"]
                    and original["qty"] == audited["left"]
                )
                compare(original["price"], audited["price"])
                compare(original["fee"], audited["fee"])
        closed = list(self.closed.values())
        return {
            "admissions": len(orders),
            "accepted": len(orders) - len(self.failures),
            "rejections": self.failures,
            "fills": dict(self.counts),
            "pending_orders_and_contracts": [
                [i, o["remainder"]] for i, o in self.active.items()
            ],
            "raw_level_reuse": self.reused_fills,
            "win_loss": [sum(gross > fee for gross, fee, _ in closed), len(closed)],
            "gross_closed_btc": str(sum(gross for gross, _, _ in closed)),
            "fee_closed_btc": str(sum(fee for _, fee, _ in closed)),
            "net_closed_btc": str(self.closed_pnl),
            "closed_drawdown_btc": str(self.closed_dd),
            "ending_long_contracts": self.quantity("long"),
            "ending_short_contracts": self.quantity("short"),
            "equity_peak_btc": str(peak),
            "marked_drawdown_btc": str(drawdown),
            "final_mark_to_market_net_btc": str(self.cash + unrealized - 1),
        }


def verify_scope(root, packed, micro, output):
    day = output["day"]
    assert output.get("issue") is None
    start, end = (packed[key] for key in ("source_start", "end"))
    assert output["finished_at"] == end
    trades = root / f"2490-{day}-trades.csv.gz"
    book = root / f"2490-{day}-incremental_book_L2.csv.gz"
    assert micro["source_sha256"] == {
        "incremental_book_L2": digest(book),
        "trades": digest(trades),
    }
    signed, normal, conservative, skewed = raw_trades(trades, packed)
    assert signed == micro["signed"]
    identities = [row[3] for row in signed]
    assert len(set(identities)) == len(identities) and all(identities)
    expected, reads, gated = authored_orders(packed, normal)
    causal_expected, _, _ = authored_orders(packed, conservative)
    assert causal_expected == expected, {"provider_clock_order_difference": day}
    assert output["counts"] == {
        "updates": reads,
        "sleep": reads + gated,
        "ticker": reads,
        "MA": 3 * reads,
    }
    orders = output["orders"]
    assert len(expected) == len(orders)
    for index, (order, wanted) in enumerate(zip(orders, expected, strict=True), 1):
        clock, direction, price, read, close = wanted
        ticker = order["saved_ticker"]
        assert (
            order["id"],
            order["time"],
            order["direction"],
            order["limit"],
            order["size"],
            ticker["source_second"],
            ticker["Last"],
        ) == (index, clock, direction, price, AMOUNT, read, close / 10)
        assert ticker["quote"] == packed["data"]["quotes"][read - packed["start"]]
        assert order["quote"] == packed["data"]["quotes"][clock - packed["start"]]
    books = raw_books(book, [order["time"] for order in orders])
    for order in orders:
        clock = order["time"]
        stamp, full = books[clock]
        stage_sec, stage_stamp, top, matches = micro["book"][clock - start]
        assert stage_sec == clock and tuple(stage_stamp) == stamp
        assert list(stamp) == order["depth"]
        assert 0 <= clock * US - stamp[0] <= 2 * US
        assert [[[price, info[0]] for price, info in side[:40]] for side in full] == top
        assert order["BBOmatch"] is matches
    submissions = defaultdict(list)
    for order in orders:
        submissions[order["time"]].append(order)
    mark_series = output["marks"]
    assert [p[0] for p in mark_series] == list(range(start, end + 1))
    peak = D(1)
    drawdown = D(0)
    position = Portfolio(output)
    current_prints = deque(enumerate(signed))
    for point in mark_series:
        clock = point[0]
        while current_prints and current_prints[0][1][0] <= clock * US:
            serial, row = current_prints.popleft()
            position.consume_print(row, serial)
        for order in submissions[clock]:
            position.request(order, books[clock])
        mark_record = packed["data"]["derivative_ticker"][clock - packed["start"]]
        assert max(mark_record[:2]) <= clock * US and point[4] == mark_record[2]
        unrealized = position.mark(point)
        equity = position.cash + unrealized
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    assert not current_prints
    result = position.finish(output, orders, peak, drawdown, unrealized)
    result.update(
        receipt_scope=day,
        exact_raw_depth_timestamps=len(books),
        exact_raw_signed_trades=len(signed),
        source_reads=reads,
        source_bar_updates=gated,
        max_order_depth_age_us=max(
            order["time"] * US - order["depth"][0] for order in orders
        ),
        admission_BBO_mismatches=sum(not order["BBOmatch"] for order in orders),
        raw_trade_local_exchange_clock_skews=skewed,
    )
    return result


def main(root, out, receipt_path):
    sandbox = root / "sandbox"
    cold = sandbox / "round23-2490-okx-swap-cold-start.json.gz"
    micro_path = sandbox / "2490-microstructure.json.gz"
    receipt = read(receipt_path)
    original = read(cold)
    market = read(micro_path)
    assert original["author"]["args"] == {"Amount": AMOUNT}
    assert (
        original["source_sha256"]
        == receipt["source_sha256"]
        == hashlib.sha256(original["source"].encode()).hexdigest()
    )
    assert digest(cold) == market["base_sha256"] == receipt["job_sha256"]
    assert digest(micro_path) == receipt["l2_sha256"]
    assert digest(sandbox / "replay.cjs") == receipt["worker_sha256"]
    result = {
        "strategy_id": 2490,
        "verification": "Independent raw OKX archive, unchanged 5-minute order intents and inverse FIFO",
        "receipt_sha256": digest(receipt_path),
        "microstructure_sha256": digest(micro_path),
        "source_sha256": original["source_sha256"],
        "audit_verifier_sha256": digest(Path(__file__)),
        "scopes": [
            verify_scope(
                root, original["scopes"][s["day"]], market["evidence"][s["day"]], s
            )
            for s in receipt["scopes"]
        ],
    }
    out.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(*(Path(arg) for arg in sys.argv[1:]))
