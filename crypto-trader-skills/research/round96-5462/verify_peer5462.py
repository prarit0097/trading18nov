"""Independent read-only poll and quote recheck for the pinned FMZ July replay."""
import hashlib
import json
import math
import mmap
import struct
import sys
from pathlib import Path


class Tape:
    def __init__(self, path, width):
        self.file = path.open("rb")
        self.data = mmap.mmap(self.file.fileno(), 0, access=mmap.ACCESS_READ)
        self.row = struct.Struct("<" + "d" * width)
        self.count = len(self.data) // self.row.size

    def at(self, i):
        assert 0 <= i < self.count
        return self.row.unpack_from(self.data, i * self.row.size)

    def index(self, timestamp, after_equal=False):
        low, high = 0, self.count
        while low < high:
            middle = (low + high) // 2
            current = self.at(middle)[0]
            if current < timestamp or (after_equal and current == timestamp):
                low = middle + 1
            else:
                high = middle
        return low

    def prior(self, t):
        return self.at(self.index(t, True) - 1)

    def next(self, t):
        return self.at(self.index(t))


def recheck(root, symbol, profile):
    payload = json.loads((root / f"{symbol[:3].lower()}-{profile}.json").read_text(encoding="utf-8"))
    assert payload["markdown_sha256"] == hashlib.sha256((root / "late.md").read_bytes()).hexdigest()
    assert payload["markdown_sha256"] == "39c29783036482360dccb096040c988c976e4c92ee83bc63d0a0bd413256fdda"
    config = payload["parameters"]
    assert config["IsAuto"] is False and config["OpType"] == 0 and config["Jt"] is True
    assert config["Z"] is True and config["K4"] == 8 and config["HcK4"] == 8
    remote = payload["profile"] == "remote"
    pos_to_tick = 100000 if remote else 0
    poll_step = 760000 if remote else 60000
    trades = Tape(root / f"{symbol}-trades.bin", 6)
    marks = Tape(root / f"{symbol}-derivative_ticker.bin", 5)
    quotes = Tape(root / f"{symbol}-quotes.bin", 6)
    receipts = payload["orders"]
    assert payload["hostError"] is None and payload["position"] == 0
    assert payload["exitReason"] == "source-defined full flat"
    identifiers = {o["request"]["newClientOrderId"] for o in receipts}
    assert len(identifiers) == len(receipts)
    for order in receipts:
        t = order["intent_us"]
        quote = quotes.next(t + payload["host_latency_us"])
        assert tuple(order["quote"]) == quote
        assert tuple(order["previous_print"]) == trades.prior(t)
        assert tuple(order["decision_mark"]) == marks.prior(t)
        price, size = (quote[4], quote[5]) if order["method"] == "Buy" else (quote[2], quote[3])
        assert order["price"] == price and order["quantity"] <= size
        assert math.isclose(order["fee_usdt"], price * order["quantity"] * payload["fee_rate"])

    first, *rest = receipts
    startup_us = payload["start_us"] + (300000 if remote else 0)
    first_size = math.trunc(config["P"] / trades.prior(startup_us)[3] * 1000) / 1000
    assert first_size == first["quantity"]
    unit = first_size
    entry = first["price"]
    grid_anchor = first["previous_print"][3]
    last_fill = first["quote"][0]
    source_pnl_history = []
    add_count = 0
    decisions = []
    fees = sum(o["fee_usdt"] for o in receipts)
    assert math.isclose(fees, payload["fees"])
    for expected in rest:
        found = None
        stop = expected["intent_us"]
        assert (stop - last_fill) % poll_step == 0
        for at in range(last_fill + poll_step, stop + 1, poll_step):
            last = trades.prior(at)[3]
            mark = marks.prior(at - pos_to_tick)[4]
            pnl = (mark - entry) * unit
            arm = .01 * config["Z"] * last * unit
            if pnl > arm:
                source_pnl_history.append(pnl)
                extreme = max(source_pnl_history)
                threshold = (1 - .01 * config["K4"]) * extreme
                if pnl < threshold:
                    found = (at, "SELL", unit, pnl, arm, extreme, threshold, at - pos_to_tick)
                    break
            spacing = config["E1"] if add_count < 2 else config["E2"] if add_count < 4 else config["E3"] if add_count < 6 else config["E4"]
            grid_trigger = grid_anchor * (1 - spacing / 100)
            if pnl < 0 and last < grid_trigger:
                source_pnl_history.append(pnl)
                extreme = min(source_pnl_history)
                threshold = (1 - .01 * config["HcK4"]) * extreme
                if pnl > threshold:
                    found = (at, "BUY", first_size * 2 ** add_count, pnl, grid_trigger, extreme, threshold, at - pos_to_tick)
                    break
        assert found and found[0] == stop and found[1] == expected["request"]["side"]
        assert found[2] == expected["quantity"]
        decisions.append(dict(zip(("intent_us", "order_side", "quantity", "source_position_profit_usdt",
                                   "armed_profit_usdt_for_sell_or_grid_price_for_buy", "source_polled_extremum_usdt",
                                   "trailing_or_rebound_threshold_usdt", "source_GetPosition_clock_us"), found)))
        if found[1] == "BUY":
            quantity = found[2]
            entry = (entry * unit + expected["price"] * quantity) / (unit + quantity)
            unit += quantity
            add_count += 1
            grid_anchor = expected["previous_print"][3]
            last_fill = expected["quote"][0]
    assert decisions[-1]["order_side"] == "SELL"
    independently_realized = (receipts[-1]["price"] - entry) * unit
    funding = sum(-f["quantity"] * f["mark"][4] * f["rate"] for f in payload["funding"])
    for event in payload["funding"]:
        assert tuple(event["mark"]) == marks.prior(event["time_us"])
    assert math.isclose(payload["gross"], independently_realized)
    assert math.isclose(payload["net"], independently_realized - fees + funding)
    return {
        "symbol": symbol, "profile": profile, "first_size": first_size, "position_before_close": unit,
        "cash": {"gross": independently_realized, "fees": fees, "funding": funding,
                 "net": independently_realized - fees + funding,
                 "same_fill_net_at_source_ui_0.075pct": independently_realized + funding - .00075 * sum(o["quantity"] * o["price"] for o in receipts)},
        "quote_checked_order_count": len(receipts), "decisions": decisions,
    }


def main():
    root = Path(sys.argv[1])
    result = [
        recheck(root, symbol, mode)
        for symbol in ("BTCUSDT", "ETHUSDT")
        for mode in (["hex-remote", "base36-remote"] if symbol == "BTCUSDT" else ["hex-remote", "base36-remote", "hex-cache"])
    ]
    for first, other in ((result[0], result[1]), (result[2], result[3])):
        assert dict(first, profile=None) == dict(other, profile=None)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()


