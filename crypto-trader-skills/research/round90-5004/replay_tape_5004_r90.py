from dataclasses import dataclass
from decimal import Decimal as D, ROUND_DOWN, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import importlib.util
from datetime import datetime, timezone
from itertools import groupby
import json
import os
import sys

ROOT = Path(__file__).resolve().parent
R89 = Path(os.environ.get(
    "R89_ENVELOPE_PATH", ROOT.parent.parent / "round89" / "envelope5004"
))
spec = importlib.util.spec_from_file_location("model_5004_r89", R89 / "model_5004_r89.py")
source = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = source
spec.loader.exec_module(source)
from model_5004_r89 import CAPITAL, END, H, LEVELS, PUBLIC, QTY_TICK, START, feed, iso, prices, tick

MAKER = D(".0002")
TAKER = D(".0005")
LEVERAGE = D(10)
BOOK_LATENCY_LIMIT = 30_000
TAPES = ROOT / "tapes"


@dataclass(frozen=True)
class Limit:
    id: str
    side: int
    price: D
    size: D
    set_at: int
    exit: bool


@dataclass(frozen=True)
class Position:
    side: int
    price: D
    qty: D
    entered: int
    fee: D


def raw_stream(path):
    if not path.exists():
        raise FileNotFoundError(path.name)
    with ZipFile(path) as z, z.open(z.namelist()[0]) as handle:
        for raw in handle:
            row = raw.strip().split(b",")
            if row[0].isdigit():
                yield row


def trade_stream(path):
    prev_id, prev_timestamp = 0, 0
    for row in raw_stream(path):
        stamp, ident = int(row[5]), int(row[0])
        assert len(row) == 7 and (ident == prev_id+1 or prev_id == 0)
        assert stamp >= prev_timestamp
        prev_id, prev_timestamp = ident, stamp
        yield stamp, ident, row[1], row[2], row[6] == b"true"


def snapshot_stream(path):
    prev_id, prev_timestamp = 0, 0
    for row in raw_stream(path):
        assert len(row) == 7
        time, event_time, ident = int(row[5]), int(row[6]), int(row[0])
        if time < prev_timestamp or ident <= prev_id:
            raise ValueError(("Out-of-order book archive", prev_id, ident, prev_timestamp, time))
        prev_id, prev_timestamp = ident, time
        yield max(time, event_time), ident, row[1:5], time, event_time


class DayReader:
    def __init__(self, market, part, parser):
        self.market, self.part, self.parser = market, part, parser
        self.active_date = ""
        self.current = None
        self.stream = None
        self.hourly_coverage = []

    def move_until(self, time):
        active_date = iso(time)[:10]
        if active_date != self.active_date:
            self.active_date = active_date
            if self.stream:
                self.stream.close()
            self.stream = self.parser(TAPES / f"{self.market}-{self.part}-{active_date}.zip")
            self.current = next(self.stream, None)
        while self.current and self.current[0] < time:
            self.current = next(self.stream, None)
        return self.current

    def watch_trades(self, hour, ohlc):
        ev = self.move_until(hour)
        first, maximum, minimum, last = None, None, None, None
        count = 0
        while ev and ev[0] < hour + H:
            price = D(ev[2].decode("ascii"))
            first = first if first is not None else price
            maximum = max(maximum or price, price)
            minimum = min(minimum or price, price)
            last = price
            count += 1
            yield (*ev[:2], price, D(ev[3].decode("ascii")), ev[4])
            ev = self.current = next(self.stream, None)
        assert count and ohlc[2] <= minimum <= maximum <= ohlc[1], (
            self.market, iso(hour), count, ohlc, first, maximum, minimum, last,
        )
        self.hourly_coverage.append({
            "hour": iso(hour), "count": count, "tape_ohlc": [first, maximum, minimum, last],
            "official_kline_ohlc": list(ohlc[:4]),
            "tape_minus_kline_ohlc": [a-b for a,b in zip((first, maximum, minimum, last), ohlc[:4],strict=True)],
        })

    def best_by(self, time, order_side, qty):
        ev = self.move_until(time + 1)
        while ev and ev[0] <= time + BOOK_LATENCY_LIMIT:
            t, ident, bidask, transaction, exchange_event = ev
            bid, bid_qty, ask, ask_qty = (D(x.decode('ascii')) for x in bidask)
            assert bid <= ask and min(bid, ask, bid_qty, ask_qty) > 0
            if transaction > time and exchange_event > time and (ask_qty if order_side > 0 else bid_qty) >= qty:
                return {
                    "time": t, "id": ident, "bid": bid, "ask": ask, "bid_qty": bid_qty, "ask_qty": ask_qty,
                    "transaction_time": transaction, "exchange_event_time": exchange_event,
                }
            ev = self.current = next(self.stream, None)
        raise ValueError(("Displayed BBO capacity unavailable", self.market, iso(time), order_side, qty))


def dd(values):
    peak = CAPITAL
    maximum, ratio = D(0), D(0)
    for value in values:
        peak = max(value, peak)
        maximum = max(maximum, peak - value)
        ratio = max(ratio, (peak-value)/peak)
    return maximum, ratio


def backtest(market):
    chart, _, _, official_rates = feed(market)
    marks = prices("mark-"+market, "1h")
    trades = DayReader(market, "aggTrades", trade_stream)
    book = DayReader(market, "bookTicker", snapshot_stream)
    archive_rates = json.loads((PUBLIC / f"{market}-funding-rest.json").read_bytes())
    rates = {}
    for r in archive_rates:
        t = r["fundingTime"]
        rate = D(r["fundingRate"])
        hour = t // H * H
        assert official_rates[hour][0] == rate
        if r["markPrice"]:
            rates[hour] = (t, rate, D(r["markPrice"]), "rest")
        else:
            rates[hour] = (t, rate, marks[hour][0], "hourly_mark_open")
    assert len(rates) == 90
    pricescale = D(".1" if market == "BTCUSDT" else ".01")
    entries, exits, pos = {}, {}, {}
    executions, lots, carry = [], [], []
    cash_mark, min_spare, peak_notional = [], CAPITAL, D(0)
    gross = entry_fees = exit_fees = closed_fees = funding = D(0)

    def pnl_before_cost(mark):
        return sum(p.side * p.qty * (mark - p.price) for p in pos.values())

    def check_margin(mark):
        nonlocal min_spare, peak_notional
        gross_exposure = sum(abs(p.qty) * mark for p in pos.values())
        equity = CAPITAL + gross - entry_fees - exit_fees + funding + pnl_before_cost(mark)
        min_spare = min(min_spare, equity - gross_exposure / LEVERAGE)
        peak_notional = max(peak_notional, gross_exposure)
        assert min_spare > 0

    def close(name, when, price, record_type, evidence, quote_reason):
        nonlocal gross, exit_fees, closed_fees
        p = pos.pop(name)
        change = (price - p.price)*p.qty*p.side
        cost = price * p.qty * (TAKER if record_type == "BBO" else MAKER)
        gross += change
        exit_fees += cost
        closed_fees += cost + p.fee
        executions.append({"when": when, "market": market, "id": name, "action": "close",
                           "qty": p.qty, "side": -p.side, "price": price, "fee": cost,
                           "reason": quote_reason, "proof_type": record_type, "evidence": evidence})
        lots.append({"id": name, "side": p.side, "enter_time": p.entered, "exit_time": when,
                     "entry_price": p.price, "exit_price": price, "qty": p.qty,
                     "gross_price_pnl": change, "trade_fees": p.fee+cost})

    def open_trade(name, order, when, ref):
        nonlocal entry_fees
        assert not any(p.side != order.side for p in pos.values()), ("Unsupported opposite-side source reverse", name, iso(when))
        assert name not in pos and len(pos) < 4
        quantity = order.size
        fee = order.price * quantity * MAKER
        entry_fees += fee
        pos[name] = Position(order.side, order.price, quantity, when, fee)
        executions.append({"when": when, "market": market, "id": name, "action": "entry",
                           "qty": quantity, "side": order.side, "price": order.price,
                           "fee": fee, "proof_type": "signed_strict_through", "evidence": ref})
        exits[name] = Limit(name, -order.side, current_base, quantity, when, True)

    for h in range(START, END, H):
        current_base = tick(sum(sum(chart[h - offset * H][:4]) for offset in (1,2,3)) / 12, pricescale)
        quote = chart[h]
        prev_close = chart[h-H][3]
        sizing_equity = CAPITAL + gross - closed_fees
        sizes = {s: sizing_equity / (current_base * (1-s*D("0.07"))) for s in (-1,1)}
        units = {s: (sum(p.qty for p in pos.values() if p.side==s)/sizes[s]).quantize(D(1), rounding=ROUND_HALF_UP) for s in (-1,1)}
        for key, (side, multiplier, gate) in LEVELS.items():
            if units[side] <= gate:
                amount = sizes[side].quantize(QTY_TICK, rounding=ROUND_DOWN)
                new_price = tick(current_base*multiplier, pricescale)
                previous = entries.get(key)
                stable = previous and previous.price == new_price and previous.size == amount
                if not stable:
                    entries[key] = Limit(key, side, new_price, amount, h, False)
            if key in pos:
                p = pos[key]
                previous = exits.get(key)
                if not previous or previous.price != current_base:
                    exits[key] = Limit(key, -p.side, current_base, p.qty, h, True)
            elif key in exits:
                del exits[key]
        requested = [n for n,p in pos.items() if (prev_close-current_base)*p.side > 0]
        bbo = None
        if requested:
            side = -pos[requested[0]].side
            assert all(pos[n].side == -side for n in requested)
            bbo = book.best_by(h, side, sum(pos[n].qty for n in requested))

        def maybe_fund(t):
            nonlocal funding, fmz_rate
            if fmz_rate and fmz_rate[0] <= t:
                when, rate, settle, provider = fmz_rate
                for name, p in pos.items():
                    value = -p.side * p.qty * rate * settle
                    funding += value
                    carry.append({"when": when, "entry_id": name, "side": p.side, "qty": p.qty,
                                  "rate": rate, "mark": settle, "amount": value, "mark_source": provider})
                fmz_rate = None

        def maybe_market(t):
            nonlocal bbo
            if bbo and bbo["time"] <= t:
                when = bbo["time"]
                maybe_fund(when)
                for name in requested:
                    if name in pos:
                        is_buy = pos[name].side < 0
                        fill = bbo["ask" if is_buy else "bid"]
                        close(name, when, fill, "BBO", bbo, "source_strategy_close")
                        exits.pop(name)
                check_margin((bbo["bid"]+bbo["ask"])/2)
                bbo = None

        fmz_rate = rates.get(h)
        orders = list(entries.values()) + list(exits.values())
        live = [o for o in orders if (o.price > quote[2] if o.side > 0 else o.price < quote[1])]
        if live or bbo:
            for when, trade_id, event_price, event_qty, buyer_is_maker in trades.watch_trades(h, quote):
                if event_price > quote[1] or event_price < quote[2]:
                    raise ValueError(("Tape outside matching venue bar", market, iso(when), str(event_price)))
                maybe_market(when)
                maybe_fund(when)
                book_side = 1 if buyer_is_maker else -1
                selectable = [
                    o for o in (*entries.values(), *exits.values())
                    if o.side == book_side and o.set_at < when and o.size <= event_qty
                    and o.side*(event_price-o.price) < 0
                ]
                selectable.sort(key=lambda o: (-o.price * o.side, o.set_at, o.id, not o.exit))
                source_tape_qty = event_qty
                for order in selectable:
                    if event_qty < order.size:
                        continue
                    if order.exit and order.id not in pos:
                        continue
                    if order.exit and order.id in requested and order.set_at == h:
                        # On a source market-close hour a freshly repriced attached limit is
                        # already marketable at the decision reference. Avoid maker attribution.
                        continue
                    if not order.exit and order.id in pos:
                        continue
                    proof = {"agg_trade_id": trade_id, "recorded_price": event_price,
                             "recorded_base_qty": source_tape_qty, "available_to_model": event_qty, "buyer_is_maker": buyer_is_maker,
                             "order_live_since": order.set_at}
                    if order.exit:
                        close(order.id, when, order.price, "signed_strict_through", proof, "linked_tp_limit")
                        exits.pop(order.id)
                    else:
                        assert order.side*(quote[0]-order.price) > 0, (
                            "Opening hour might be marketable — needs recorded initial BBO", market, order.id, iso(h)
                        )
                        entries.pop(order.id)
                        open_trade(order.id, order, when, proof)
                    event_qty -= order.size
                    check_margin(event_price)
        maybe_market(h + H - 1)
        maybe_fund(h + H - 1)
        check_margin(marks[h][3])
        cash_mark.append({"hour_end": h+H-1, "realized_gross_equity": CAPITAL+gross,
                          "closed_after_fees_equity": CAPITAL+gross-closed_fees,
                          "settled_after_all_costs_equity": CAPITAL+gross-entry_fees-exit_fees+funding,
                          "mark_equity": CAPITAL+gross-entry_fees-exit_fees+funding+pnl_before_cost(marks[h][3]),
                          "position_base_qty_signed":sum(p.side*p.qty for p in pos.values())})

    assert not pos, ("Open exposure after window", market, pos)
    carry_by_lot = {}
    for r in carry:
        name = r["entry_id"]
        eligible = [x for x in lots if x["id"]==name and x["enter_time"] < r["when"] <= x["exit_time"]]
        assert len(eligible) == 1
        x = eligible[0]
        key = (name,x["enter_time"])
        carry_by_lot[key] = carry_by_lot.get(key,D(0)) + r["amount"]

    for row in lots:
        row["funding"] = carry_by_lot.get((row["id"],row["enter_time"]),D(0))
        row["net"] = row["gross_price_pnl"] - row["trade_fees"] + row["funding"]
    assert sum(r["net"] for r in lots) == gross - closed_fees + funding
    assert sum(r["trade_fees"] for r in lots) == entry_fees+exit_fees and len(executions) == 2*len(lots)
    before, after, net = [[CAPITAL] for i in range(3)]
    for _, group in groupby(lots, key=lambda x:x["exit_time"]):
        same_time = list(group)
        before.append(before[-1] + sum(row["gross_price_pnl"] for row in same_time))
        after.append(after[-1] + sum(row["gross_price_pnl"]-row["trade_fees"] for row in same_time))
        net.append(net[-1] + sum(row["net"] for row in same_time))
    return {
            "trades":len(lots), "wins_gross":sum(r["gross_price_pnl"]>0 for r in lots),
            "wins_after_fees":sum(r["gross_price_pnl"]-r["trade_fees"]>0 for r in lots),
            "wins_all_in":sum(r["net"]>0 for r in lots),
            "gross":gross, "fees":closed_fees, "funding":funding,
            "after_fees":gross-closed_fees, "net":gross-closed_fees+funding,
            "maximum_closed_gross_drawdown_amount":dd(before)[0],
            "maximum_closed_after_fee_drawdown_amount":dd(after)[0],
            "maximum_closed_net_drawdown_amount":dd(net)[0],
            "maximum_closed_net_drawdown_ratio":dd(net)[1],
            "maximum_hourly_marked_drawdown_amount":dd([x["mark_equity"] for x in cash_mark])[0],
            "maximum_hourly_marked_drawdown_ratio":dd([x["mark_equity"] for x in cash_mark])[1],
            "peak_observed_notional":peak_notional, "minimum_observed_margin_surplus":min_spare,
            "execution_evidence":executions,"funding_records":carry,"trade_lots":lots,
            "market_hour_coverage":trades.hourly_coverage,"equity_history":cash_mark}


if __name__ == "__main__":
    ms = sys.argv[1:] or ["BTCUSDT","ETHUSDT"]
    for m in ms:
        result = backtest(m)
        out=ROOT/f"{m}-r90-offline5004.json"
        out.write_text(json.dumps(result, indent=2, default=str)+"\n",encoding="utf-8")
        print(m,sha256(out.read_bytes()).hexdigest(), {k:v for k,v in result.items() if not isinstance(v,list)},flush=True)
