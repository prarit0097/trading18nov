"""Independently reconstruct #30's decisions, fills, reservations and closed pairs."""

import gzip
import json
import sys
from collections import defaultdict
from dataclasses import asdict, dataclass
from decimal import Decimal
from hashlib import sha256
from heapq import merge
from pathlib import Path

import orjson

ONE = 100_000_000
CASH = ONE**2
SIZE = 2_000_000


@dataclass
class Wallet:
    cash: int
    coins: int
    cash_held: int = 0
    coins_held: int = 0


@dataclass
class Order:
    id: int
    slot: int
    side: int
    limit: int
    tick: int
    time: int
    q: int = SIZE
    left: int = SIZE
    accepted: bool = True
    resting: bool = False


class Audit:
    def __init__(self, job, quotes, books, prints):
        self.job = job
        self.quotes, self.books = quotes, books
        self.start = job["assigned_start_us"]
        self.end = job["assigned_end_exclusive_us"]
        self.step = job["step_us"]
        self.bps = job["fee_bps_per_venue"]
        self.initial_cash = CASH * job["starting_quote_usdt_per_venue"]
        self.initial_coin = job["starting_coin_atoms_per_venue"]
        self.wallet = [Wallet(self.initial_cash, self.initial_coin) for _ in range(2)]
        self.pending = [{}, {}]
        self.orders, self.fills, self.rejections = [], [], []
        self.used = defaultdict(int)
        self.trade_ids = [set(), set()]
        self.duplicates = [0, 0]
        self.trade_matches = [0, 0]
        self.eligible_polls = []
        self.reads = [1, 1]
        self.marked_peak_x2 = 0
        self.marked_dd_x2 = 0
        self.marked_dd_witness = None
        self.prints = merge(
            *[self.tag_tape(slot, tape) for slot, tape in enumerate(prints)]
        )
        self.next_print = next(self.prints, None)

    @staticmethod
    def tag_tape(slot, tape):
        for event in tape:
            yield event[0], slot, event

    def fees(self, slot, value):
        return value * self.bps[slot] // 10000

    def cost(self, slot, p, q):
        value = p * q
        return value + self.fees(slot, value)

    def fill(self, order, t, p, q, role, witness):
        assert 0 < q <= order.left and t >= order.time
        old = order.left
        order.left -= q
        wallet = self.wallet[order.slot]
        if order.resting:
            if order.side == 1:
                wallet.cash_held -= self.cost(order.slot, order.limit, old) - self.cost(
                    order.slot, order.limit, order.left
                )
            else:
                wallet.coins_held -= q
            if not order.left:
                del self.pending[order.slot][order.id]
        value, charge = p * q, self.fees(order.slot, p * q)
        wallet.cash -= order.side * value + charge
        wallet.coins += order.side * q
        assert wallet.cash >= wallet.cash_held >= 0
        assert wallet.coins >= wallet.coins_held >= 0
        self.fills.append(
            {
                "id": order.id,
                "slot": order.slot,
                "time": t,
                "p": p,
                "q": q,
                "role": role,
                "value": str(value),
                "charge": str(charge),
                "witness": witness,
            }
        )

    def accept(self, slot, side, limit, tick, t):
        wallet = self.wallet[slot]
        order = Order(len(self.orders) + 1, slot, side, limit, tick, t)
        self.orders.append(order)
        reserve = self.cost(slot, limit, SIZE)
        if not (
            wallet.cash - wallet.cash_held >= reserve
            if side > 0
            else wallet.coins - wallet.coins_held >= SIZE
        ):
            order.accepted = False
            self.rejections.append(
                {
                    "id": order.id,
                    "reason": "insufficient unreserved inventory at submission",
                }
            )
            return
        depth = self.books[slot].get(str(tick))
        if depth is not None:
            revision, _, book_side, levels = depth
            assert revision <= t and book_side == ("ask" if side > 0 else "bid")
            assert [p for p, _, _ in levels] == sorted(
                (p for p, _, _ in levels), reverse=(side < 0)
            )
            for p, cap, version in levels:
                assert (p - limit) * side <= 0 and version <= revision
                key = (slot, side, p, version)
                q = min(order.left, cap - self.used[key])
                assert q >= 0
                if q:
                    self.fill(
                        order, t, p, q, "crossing-l2", [revision, version, p, cap]
                    )
                    self.used[key] += q
                if not order.left:
                    break
        if order.left:
            order.resting = True
            self.pending[slot][order.id] = order
            if side == 1:
                wallet.cash_held += self.cost(slot, limit, order.left)
            else:
                wallet.coins_held += order.left

    def advance(self, t):
        while self.next_print and self.next_print[0] <= t:
            _, slot, event = self.next_print
            self.next_print = next(self.prints, None)
            when, exchange, id_, aggressor, p, available = event
            if id_ in self.trade_ids[slot]:
                self.duplicates[slot] += 1
                continue
            self.trade_ids[slot].add(id_)
            if not self.pending[slot]:
                continue
            remaining = available
            matching = [
                order
                for order in self.pending[slot].values()
                if order.side != aggressor
                and order.time < when
                and (p - order.limit) * order.side < 0
            ]
            matching.sort(key=lambda order: (-order.side * order.limit, order.id))
            for order in matching:
                take = min(remaining, order.left)
                self.fill(
                    order,
                    when,
                    order.limit,
                    take,
                    "resting-through",
                    [id_, exchange, p, available],
                )
                remaining -= take
                if not remaining:
                    break
            self.trade_matches[slot] += int(remaining < available)

    def mark_against_passive(self, pair, t):
        change_x2 = sum(
            2 * (wallet.cash - self.initial_cash)
            + (wallet.coins - self.initial_coin) * (quote[2] + quote[3])
            for wallet, quote in zip(self.wallet, pair, strict=True)
        )
        self.marked_peak_x2 = max(self.marked_peak_x2, change_x2)
        drawdown_x2 = self.marked_peak_x2 - change_x2
        if drawdown_x2 > self.marked_dd_x2:
            self.marked_dd_x2 = drawdown_x2
            self.marked_dd_witness = t

    def simulate(self):
        # Mirror source account caching, the original double loop and its strict inequalities.
        cache = [(wallet.cash, wallet.coins) for wallet in self.wallet]
        for tick, pair in enumerate(zip(*self.quotes, strict=True)):
            t = self.start + tick * self.step
            assert t < self.end
            self.advance(t)
            if not all(pair):
                continue
            assert all(quote[0] <= t for quote in pair)
            for slot in range(2):
                other = 1 - slot
                bid, ask = pair[slot][2], pair[other][3]
                # For coins at this scale, both raw price columns are exact two-decimal ticks.
                if bid - ask <= 10 * ONE:
                    continue
                limit = (bid + ask) // (2 * (ONE // 100)) * (ONE // 100)
                self.eligible_polls.append([tick, slot, limit])
                if cache[slot][1] > SIZE and cache[other][0] * 2 > SIZE * (bid + ask):
                    self.accept(slot, -1, limit, tick, t)
                    self.accept(other, 1, limit, tick, t)
                    for i in (slot, other):
                        wallet = self.wallet[i]
                        cache[i] = (
                            wallet.cash - wallet.cash_held,
                            wallet.coins - wallet.coins_held,
                        )
                        self.reads[i] += 1
            self.mark_against_passive(pair, t)
        self.advance(self.end - 1)
        self.mark_against_passive(pair, self.end - 1)

    def compare(self, native):
        assert self.eligible_polls == self.job["qualified_polls"]
        assert [asdict(o) for o in self.orders] == native["orders"]
        assert self.fills == native["fills"]
        assert self.rejections == native["rejections"]
        assert [list(p) for p in self.pending] == native["open_ids"]
        assert native["counters"]["duplicateTradeIds"] == self.duplicates
        assert native["counters"]["matchedTradeMessages"] == self.trade_matches
        assert native["counters"]["accountReads"] == self.reads
        assert (
            native["counters"]["scans"]
            == len(self.quotes[0])
            == len(self.quotes[1])
            == 288000
        )
        for w, recorded in zip(self.wallet, native["wallets"], strict=True):
            assert (w.cash, w.coins, w.cash_held, w.coins_held) == (
                int(recorded["cash"]),
                recorded["coins"],
                int(recorded["cashHeld"]),
                recorded["coinsHeld"],
            )
        assert len(self.orders) % 2 == 0

    def score(self):
        fills = defaultdict(list)
        for item in self.fills:
            fills[item["id"]].append(item)
        closed, unresolved = [], []
        for sell, buy in zip(self.orders[::2], self.orders[1::2], strict=True):
            assert sell.side == -1 and buy.side == 1 and sell.tick == buy.tick
            s, b = fills[sell.id], fills[buy.id]
            sq, bq = sum(x["q"] for x in s), sum(x["q"] for x in b)
            gross = sum(int(x["value"]) for x in s) - sum(int(x["value"]) for x in b)
            fees = sum(int(x["charge"]) for x in s + b)
            if sq == bq == SIZE:
                closed.append((max(s[-1]["time"], b[-1]["time"]), sell.id, gross, fees))
            else:
                unresolved.append(
                    {
                        "tick": sell.tick,
                        "sell_id": sell.id,
                        "buy_id": buy.id,
                        "sell_filled_atoms": sq,
                        "buy_filled_atoms": bq,
                        "unmatched_delta_atoms": bq - sq,
                        "charged_fee_cash_atoms": fees,
                    }
                )
        closed.sort()
        record = {
            "rows": len(closed),
            "gross_cash_atoms": sum(x[2] for x in closed),
            "fee_cash_atoms": sum(x[3] for x in closed),
            "net_cash_atoms": sum(x[2] - x[3] for x in closed),
            "gross_wins": sum(x[2] > 0 for x in closed),
            "net_wins": sum(x[2] > x[3] for x in closed),
            "gross_dd_atoms": drawdown(x[2] for x in closed),
            "net_dd_atoms": drawdown(x[2] - x[3] for x in closed),
            "unresolved": unresolved,
            "ending_base_delta_atoms": sum(w.coins for w in self.wallet)
            - 2 * self.initial_coin,
            "all_trade_fees_atoms": sum(int(x["charge"]) for x in self.fills),
            "end_total_cash_delta_atoms": sum(w.cash for w in self.wallet)
            - 2 * self.initial_cash,
        }
        assert record["ending_base_delta_atoms"] == sum(
            x["unmatched_delta_atoms"] for x in unresolved
        )
        return record


def drawdown(changes):
    peak = equity = draw = 0
    for delta in changes:
        equity += delta
        peak = max(peak, equity)
        draw = max(draw, peak - equity)
    return draw


def main(root):
    def raw(name):
        return (root / name).read_bytes()

    job_bytes = raw("job30.json")
    job = orjson.loads(job_bytes)
    first = raw("replay-first.json")
    assert first == raw("replay-repeat.json")
    native = orjson.loads(first)
    assert native["job_sha256"] == sha256(job_bytes).hexdigest()
    assert (
        native["source_sha256"]
        == job["javascript_sha256"]
        == sha256(job["source"].encode()).hexdigest()
    )
    assert native["worker_sha256"] == sha256(raw("replay30.cjs")).hexdigest()

    def load(meta):
        body = raw(meta["file"])
        assert sha256(body).hexdigest() == meta["sha256"]
        return orjson.loads(gzip.decompress(body))

    audit = Audit(
        job, *(load(job[key]) for key in ("quote_polls", "books", "signed_prints"))
    )
    audit.simulate()
    audit.compare(native)
    scores = audit.score()
    first_marks = next(pair for pair in zip(*audit.quotes, strict=True) if all(pair))
    reference = Decimal(audit.initial_cash * 2) / CASH + sum(
        Decimal(q[2] + q[3]) * audit.initial_coin / Decimal(2 * CASH)
        for q in first_marks
    )
    proof = {
        "source": sha256(job["source"].encode()).hexdigest(),
        "replay": sha256(first).hexdigest(),
        "verifier": sha256(Path(__file__).read_bytes()).hexdigest(),
        "fills": len(audit.fills),
        "orders": len(audit.orders),
        "rejections": len(audit.rejections),
        "open_ids": native["open_ids"],
        "wallets": native["wallets"],
        "reference_start_equity_usdt": str(reference),
        "passive_inventory_relative_mtm_drawdown_usdt": str(Decimal(audit.marked_dd_x2) / (2 * CASH)),
        "passive_inventory_relative_mtm_drawdown_capture_us": audit.marked_dd_witness,
        "scores": scores,
    }
    target = root / "verified30.json"
    target.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf8", newline="\n")
    print(
        {
            **{k: v for k, v in proof.items() if k != "scores"},
            "closed_pairs": scores["rows"],
            "unsettled_pairs": len(scores["unresolved"]),
            "net_usdt": str(Decimal(scores["net_cash_atoms"]) / CASH),
        },
        flush=True,
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
