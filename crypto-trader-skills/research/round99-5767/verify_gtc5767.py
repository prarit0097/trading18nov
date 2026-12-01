"""Audit source close polls after a conditional quarterly GTC first witness."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

CASES = {"2024-09-01": 1725189549340, "2025-06-01": 1748793313232}
DELAY_US = 100_000
STAGGER_US = 25_000
MAX_QUOTE_AGE_US = 5_000_000

def first_trade_through(rows, arrival, order_side, limit):
    for clock, price, taker, lots in rows:
        if clock * 1000 <= arrival:
            continue
        crosses = (order_side == "buy" and taker == "sell" and price < limit or
                   order_side == "sell" and taker == "buy" and price > limit)
        if crosses:
            return {"exchange_trade_ms": clock, "aggressor": taker, "price": str(price), "lots": lots}
    return None

def quote_at(cursor, arrival, limit, side, lots, decimal):
    row = cursor.observed(arrival)
    assert row is not None
    age = arrival - int(row["local_timestamp"])
    assert age > 0 and decimal(row["ask_price"]) > decimal(row["bid_price"]) > 0
    side_prefix = "ask" if side == "buy" else "bid"
    price, capacity = decimal(row[side_prefix + "_price"]), decimal(row[side_prefix + "_amount"])
    crosses = limit >= price if side == "buy" else limit <= price
    return {"receipt": row, "receipt_age_us": age, "limit_marketable": crosses,
            "visible_capacity_lots": str(capacity), "visible_capacity_meets_size": capacity >= lots,
            "immediate_model_eligible": crosses and age <= MAX_QUOTE_AGE_US and capacity >= lots}

def run_case(replay, screen, code, data, prior, positive):
    D = replay.D
    day, quarter = prior["date"], prior["quarter"]
    assert positive in CASES.values()
    old = next(row for row in prior["runs"] if row["threshold_usd"] == "14.999" and
               row["order_initial_delay_us"] == DELAY_US)
    assert old["stop"] == "stale_order_book" and len(old["modeled_fills"]) == 1
    assert list(old["positions_lots"].values()) == [1, 0]
    begin = old["orders"][0]["poll_ms"]
    a = replay.MARKET_A
    market_specs = {a:"BTCUSDM", quarter:quarter}
    archives = {s:screen.read_trades(data, name, day) for s, name in market_specs.items()}
    tapes = {s:entry[0] for s, entry in archives.items()}
    paths = {s:replay.quote_events(data, day, s) for s in market_specs}
    assert all(meta == prior["quote_receipts"][s] for s, (_, meta) in paths.items())
    old_b = old["orders"][1]
    b_open = first_trade_through(tapes[quarter], old_b["arrival_us"], "sell", D(old_b["limit"]))
    assert b_open is not None and b_open["exchange_trade_ms"] == positive

    def run_path(policy):
        class GtcModel(replay.Model):
            def __init__(self, cursors):
                super().__init__(day, quarter, begin, tapes, cursors, D("14.999"), DELAY_US)
                self.close_order_counts = 0
                self.close_polls = []
                self.scheduled = {}
                self.visibility_events = []
                self.b_visible = False

            def get_position_details(self, symbol):
                if not self.b_visible and self.now > positive:
                    self.positions[quarter] = -1
                    self.b_visible = True
                    self.visibility_events.append({"symbol": quarter, "lots": -1, "first_poll_ms": self.now})
                if symbol in self.scheduled and self.now * 1000 > self.scheduled[symbol]:
                    self.positions[symbol] = 0
                    del self.scheduled[symbol]
                    self.visibility_events.append({"symbol": symbol, "lots": 0, "first_poll_ms": self.now})
                if self.b_visible and list(self.positions.values()) == [0, 0]:
                    raise replay.Stopped("both_conditionally_flat")
                return super().get_position_details(symbol)

            def create_limit_order(self, symbol, side, leverage, size, price):
                if self.now == begin:
                    assert leverage == size == 1
                    self.count_on_poll += 1
                    index = self.count_on_poll - 1
                    opening = old["orders"][index]
                    assert (symbol, side, D(str(price))) == (opening["symbol"], opening["side"], D(opening["limit"]))
                    if index == 0:
                        self.positions[a] = 1
                    return {"orderId": "hypothetical opening acknowledgement"}
                assert self.b_visible and list(self.positions.values()) == [1, -1]
                assert side == ("sell" if symbol == a else "buy")
                assert leverage == size == 1
                limit = D(str(price))
                ticker_clock, ticker_px = self.checked[symbol]
                assert limit == D(ticker_px) + (1 if side == "sell" else -1)
                arrival = self.now * 1000 + DELAY_US + self.count_on_poll * STAGGER_US
                self.count_on_poll += 1
                if self.count_on_poll == 1:
                    self.close_polls.append({"poll_ms": self.now, "spread": str(D(self.checked[a][1]) -
                                             D(self.checked[quarter][1])), "orders": []})
                order = {"symbol":symbol, "side":side, "size":size, "limit":str(limit),
                         "ticker_print_ms":ticker_clock, "ticker_price":ticker_px, "arrival_us":arrival}
                order["book"] = quote_at(self.books[symbol], arrival, limit, side, size, D)
                order["first_strict_through_print"] = first_trade_through(tapes[symbol], arrival, side, limit)
                self.close_polls[-1]["orders"].append(order)
                self.close_order_counts += 1
                if self.close_order_counts <= 2:
                    if order["book"]["immediate_model_eligible"]:
                        self.scheduled[symbol] = arrival
                    elif policy == "print_can_fill" and order["first_strict_through_print"]:
                        self.scheduled[symbol] = order["first_strict_through_print"]["exchange_trade_ms"] * 1000
                if self.close_order_counts == 4:
                    raise replay.Stopped("two_more_close_requests_with_first_pair_still_unverified")
                return {"orderId": "hypothetical close acknowledgement"}

        cursors = {s:replay.QuoteCursor(paths[s][0],s) for s in paths}
        model = GtcModel(cursors)
        try:
            run = model.run(code)
        finally:
            for cursor in cursors.values():
                cursor.stream.close()
        return {"resting_close_policy":policy, "stop":run["stop"], "end_lots":run["positions_lots"],
                "visibility_events":model.visibility_events, "close_polls":model.close_polls,
                "duplicate_before_flat":len(model.close_polls) == 2}

    diag = [run_path("print_can_fill"), run_path("unverified_resting")]
    assert diag[0]["close_polls"][0] == diag[1]["close_polls"][0]
    return {"date":day, "opening_source_poll_ms":begin, "opening_a_bbo_model":old["modeled_fills"][0],
            "opening_b_hypothetical_limit":old_b,
            "opening_b_first_strict_through_signed_print":b_open,
            "quotes":prior["quote_receipts"], "trades":{s:entry[1] for s,entry in archives.items()},
            "conditional_paths":diag}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    sys.path.insert(0,str(args.data))
    import replay5767 as replay
    import screen5767 as screen
    raw = args.source.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == screen.PIN
    source = raw.decode().replace("\r\n","\n").split("\x60\x60\x60 python\n",1)[1].split("\n\x60\x60\x60",1)[0]
    code = compile(source,"FMZ-207009-source","exec")
    baseline = (args.data / "quote-replay.json").read_bytes()
    opening = json.loads(baseline)
    assert opening["source_sha256"] == screen.PIN
    cases = [run_case(replay,screen,code,args.data,prior,CASES[prior["date"]])
             for prior in opening["cases"] if prior["date"] in CASES]
    assert len(cases) == 2
    report = {
        "strategy_id":5767, "source_sha256":screen.PIN,
        "opening_report_sha256":hashlib.sha256(baseline).hexdigest(), "results":[],
        "cases":cases,
        "scope":[
            "Exact pinned source, same 60-second poll, spread center 35, offset 14.999, one lot, 100 ms first arrival and additional 25 ms for the second. B accepts a GTC order and its opening fills are hypothetical on the first strictly through signed print.",
            "Quote probabilities are not used. Last locally received bid or ask must precede arrival and be no more than five seconds old. A through print is market-side evidence in exchange event time and does not identify the hypothetical order.",
            "Two resting-close paths expose ambiguity: assign a hypothetical fill when visible crossing capacity or a strictly through signed print exists, and separately do not assign resting fills absent execution identity. Positions are updated on the first poll strictly after the evidence.",
            "The source passes neither reduceOnly nor a close-order flag in either paired close call and has no open-order lookup or cancellation before a repeated close. Account acceptance and historical queue evidence remain unknown.",
        ],
        "references":{
            "original":"https://www.fmz.com/strategy/207009",
            "kucoin_order_methods":"https://www.kucoin.com/docs-new/rest/futures-trading/orders/add-order",
            "kucoin_gtc":"https://www.kucoin.com/support/26686562304793",
        },
    }
    raw = (json.dumps(report,sort_keys=True,indent=2)+"\n").encode()
    args.output.write_bytes(raw)
    print(hashlib.sha256(raw).hexdigest())
    for case in cases:
        for variant in case["conditional_paths"]:
            print(case["date"],variant["resting_close_policy"],variant["stop"],variant["end_lots"])
            for poll in variant["close_polls"]:
                print(poll["poll_ms"],poll["spread"],
                      [(r["symbol"],r["limit"],r["book"]["receipt_age_us"],r["book"]["limit_marketable"],
                        r["book"]["visible_capacity_lots"],r["first_strict_through_print"]) for r in poll["orders"]])

if __name__ == "__main__":
    main()
