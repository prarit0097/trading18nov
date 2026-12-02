import argparse
from bisect import bisect_right
from collections import Counter
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import json
import sys
import os

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
research = os.environ.get("ROUND110_4629_RESEARCH")
PRIOR = Path(research) / "round92-4629" if research else ROOT / "round92" / "basket4629"
QUOTES = ROOT / "round74" / "index4629" / "fresh"
spec = importlib.util.spec_from_file_location("round92", PRIOR / "verify4629.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
SOURCE = Path(__file__).resolve().with_name("source4629.md") if research else PRIOR / "source4629.md"
FEE = D("0.0004")
STEP = D("0.001")
TICK = D("0.01")
NOTIONAL = D("5")
SEED = D("1000")
DELAYS = (0, 25, 100, 250)


def replay(code, config, reader, delay):
    class Replay(prior.Runtime):
        def __init__(self):
            self.qty = D(0)
            self.entry = D(0)
            self.fees = D(0)
            self.realized = D(0)
            self.now = 0
            self.attempts = []
            self.closed = []
            self.campaign = None
            self.previous_mark = D(0)
            self.peak = SEED
            self.drawdown = D(0)
            self.decision_path = []
            super().__init__(code, config)
            self.scope["json"] = json

        def get_position(self):
            return [dict(symbol="ETHUSDT", positionSide="BOTH", entryPrice=str(self.entry),
                         positionAmt=str(self.qty), unRealizedProfit="0",
                         liquidationPrice="0", marginType="cross")]

        def record_intent(self, *args):
            result = super().record_intent(*args)
            fields = self.orders[-1]
            if fields["symbol"] != "ETHUSDT":
                return result
            p, q = map(D, (fields["price"], fields["quantity"]))
            side = fields["side"]
            eth = self.scope["assets"]["ETH"]
            gap = -config["TradeValue"] * prior.truncate(eth["btc_diff"] / .01, 3)
            expected_limit = D(self.snapshot["ETH"]["askPrice" if side == "BUY" else "bidPrice"])
            assert p == expected_limit and q % STEP == 0 and p % TICK == 0 and p * q >= NOTIONAL
            assert fields["timestamp"].count(".") == 1
            assert fields["timeInForce"] == "IOC" and "reduceOnly" not in fields
            arrived = self.now + delay * 1000
            body = dict(utc=prior.utc(self.now), arrive_on_relay_utc=prior.utc(arrived),
                        timestamp_literal=fields["timestamp"], side=side, limit=str(p),
                        quantity=str(q), before=str(self.qty), rounded_diff=eth["btc_diff"],
                        target_usdt=gap, ask_marked_holding=eth["ask_value"],
                        bid_marked_holding=eth["bid_value"])
            self.attempts.append(body)
            if arrived > prior.STOP:
                body["status"] = "beyond_fixed_window"
                return result
            i = bisect_right(reader.times["ETH"], arrived) - 1
            row = reader.rows["ETH"][i]
            assert int(row["local_timestamp"]) <= arrived
            offer = "ask" if side == "BUY" else "bid"
            px = D(row[offer + "_price"])
            depth = D(row[offer + "_amount"])
            body.update(book_exchange_us=int(row["timestamp"]), book_receipt_us=int(row["local_timestamp"]),
                        book_price=str(px), book_quantity=str(depth))
            if (side == "BUY" and px > p) or (side == "SELL" and px < p):
                body["status"] = "price_outside_ioc"
                return result
            if depth < q:
                body["status"] = "insufficient_l1_for_full_size"
                return result
            before = self.qty
            sign = D(1) if side == "BUY" else D(-1)
            self.qty += sign * q
            fee = px * q * FEE
            self.fees += fee
            body.update(status="conditional_full_fill", after=str(self.qty), fee=str(fee))
            if self.campaign is None:
                self.campaign = {"start": body["utc"], "opening_side": side, "gross": D(0),
                                 "fees": D(0), "fills": []}
            self.campaign["fees"] += fee
            self.campaign["fills"].append(body)
            if before * sign >= 0:
                self.entry = (abs(before) * self.entry + q * px) / abs(self.qty)
            else:
                assert before * self.qty >= 0, "fixture crossed through flat"
                closed_q = min(abs(before), q)
                pnl = closed_q * (px - self.entry) * (D(1) if before > 0 else D(-1))
                self.realized += pnl
                self.campaign["gross"] += pnl
                body["closed_qty"] = str(closed_q)
                body["gross_realized_pnl"] = str(pnl)
                if self.qty == 0:
                    self.campaign["close"] = body["utc"]
                    self.campaign["net"] = self.campaign["gross"] - self.campaign["fees"]
                    self.closed.append(self.campaign)
                    self.campaign = None
                    self.entry = D(0)
            self.mark()
            return SimpleNamespace(wait=lambda: {"status": "DIAGNOSTIC"})

        def mark(self):
            bid, ask = map(D, (self.snapshot["ETH"]["bidPrice"], self.snapshot["ETH"]["askPrice"]))
            mark = (bid + ask) / 2
            self.wallet = SEED + self.realized - self.fees
            self.margin = self.wallet + self.qty * (mark - self.entry)
            self.peak = max(self.peak, self.margin)
            self.drawdown = max(self.drawdown, self.peak - self.margin)

    run = Replay()
    for now in range(prior.START + prior.FIVE_SEC, prior.STOP + 1, prior.FIVE_SEC):
        run.now = now
        run.time = now / 1_000_000
        run.snapshot = reader.snapshot(now)
        run.mark()
        run.call("UpdateAccount")
        run.call("UpdateTick")
        run.call("StopLoss")
        eth = run.scope["assets"]["ETH"]
        target = -config["TradeValue"] * prior.truncate(eth["btc_diff"] / .01, 3)
        run.decision_path.append(dict(utc=prior.utc(now), eth_qty=str(run.qty), target=target,
                                      bid_value=eth["bid_value"], ask_value=eth["ask_value"],
                                      bid=eth["bid_price"], ask=eth["ask_price"]))
        run.call("Process")
    return dict(delay_ms=delay, pending_score=True, window_closes=len(run.closed),
                order_outcomes=dict(Counter(row["status"] for row in run.attempts)),
                delay_adjusted_bbo_only=True, terminal_qty=run.qty,
                total_conditional_fees=run.fees, gross_realized=run.realized,
                peak_to_trough_midpoint_drawdown=run.drawdown,
                minimum_target=min(row["target"] for row in run.decision_path),
                maximum_target=max(row["target"] for row in run.decision_path),
                closed=run.closed, terminal_campaign=run.campaign, attempts=run.attempts,
                decision_path=run.decision_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    code, config = prior.read_source(SOURCE)
    reader = prior.Reader(QUOTES, config["TradeSymbols"].split(","))
    result = {
        "strategy_id": 4629,
        "source_hash": prior.SOURCE_SHA,
        "executable_hash": prior.CODE_SHA,
        "quotes_manifest_hash": prior.MANIFEST_SHA,
        "windows": {"start": prior.utc(prior.START + prior.FIVE_SEC), "stop": prior.utc(prior.STOP),
                    "basis": "Frozen complete Round 74 all-24 market Tardis relay excerpt; inherited delays."},
        "fixture": {
            "startup_usdt": str(SEED), "startup_one_way_ETH_qty": "0",
            "start_index_state": "Empty persistent store, exact UpdateIndex initialization on the first quote",
            "admission": "No real order. Diagnostics condition on FMZ host supplying json and accepting or rewriting the literal float timestamp; contemporaneous min-notional and quantity filters remain to be proven.",
            "rule_assumptions": {"ETHUSDT": {"minimum_qty_and_step": str(STEP), "tick": str(TICK),
                                            "minimum_notional": str(NOTIONAL)}},
            "fee": {"rate": str(FEE), "basis": "Author SelfFee 0.04 percent; actual fee unverified"},
            "clock": "Tardis local receipt clock, zero or fixed added delay. Full L1 quote capacity required. No actual exchange queue or admission.",
            "funding": "Flat from zero until after 00:00 UTC and window ends before next standard 08:00 UTC assessment.",
            "margin": "Other coins contribute exact index and issue inert attempts; only ETH position feeds back. No demonstrated full-portfolio equity series."
        },
        "runs": [replay(code, config, reader, delay) for delay in DELAYS],
        "results": [],
    }
    args.output.write_text(json.dumps(result, default=str, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps([{key: run[key] for key in ("delay_ms", "window_closes", "order_outcomes",
                      "terminal_qty", "minimum_target", "maximum_target")} for run in result["runs"]],
                     default=str))


if __name__ == "__main__":
    main()

