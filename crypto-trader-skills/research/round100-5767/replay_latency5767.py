"""Follow every unchanged source request under a deterministic receipt-clock model."""
import argparse
from collections import defaultdict
from decimal import Decimal as D, getcontext
from hashlib import sha256
import json
from pathlib import Path
import sys

DAY = "2024-09-01"
A, B = "XBTUSDM", "XBTMU24"
DELAY, STAGGER, MAX_AGE = 100_000, 25_000, 5_000_000
TRANSFER = {"buy": 1, "sell": -1}
getcontext().prec = 40

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--prior", type=Path, required=True, help="Repository research/round99-5767")
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--delay-us", type=int, choices=(0, 100000, 250000), required=True)
    args = ap.parse_args()
    sys.path.insert(0, str(args.prior))
    from replay5767 import Model, QuoteCursor, Stopped, quote_events
    from screen5767 import read_trades, PIN
    from verify_quote_trade_clock5767 import checked_zip

    document = args.source.read_bytes()
    assert sha256(document).hexdigest() == PIN
    script = document.decode().replace("\r\n","\n").split("\x60\x60\x60 python\n",1)[1].split("\n\x60\x60\x60",1)[0]
    code = compile(script,"FMZ-207009-exact-source","exec")
    reference = (args.prior/"kucoin-gtc-clock-boundary5767.json").read_bytes()
    boundary = json.loads(reference)
    baseline = (args.prior/"kucoin-gtc-close5767.json").read_bytes()
    assert sha256(baseline).hexdigest() == boundary["source_report_sha256"]
    one, = [x for x in json.loads(baseline)["cases"] if x["date"] == DAY]
    start = one["opening_source_poll_ms"]
    late_gate = int(one["opening_b_first_strict_through_signed_print"]["exchange_trade_ms"]) * 1000
    tape_inputs = [read_trades(args.data, t, DAY) for t in ("BTCUSDM",B)]
    tapes = {s:receipt[0] for s,receipt in zip((A,B), tape_inputs, strict=True)}
    assert [receipt[1] for receipt in tape_inputs] == boundary["trade_archives"]
    books = {s:quote_events(args.data,DAY,s) for s in (A,B)}
    assert {s:pair[1] for s,pair in books.items()} == one["quotes"]
    rates, rates_hash = checked_zip(args.data, f"BTCUSDM-fundingRates-{DAY}.zip")
    marks, marks_hash = checked_zip(args.data, f"BTCUSDM-1m-{DAY}.zip")
    assert rates_hash == boundary["funding_at_12_utc"]["archive_sha256"]
    assert marks_hash == boundary["funding_at_12_utc"]["mark_open_crosschecks"]["1m"]["archive_sha256"]
    mark_open = {int(row["time"]):D(row["open"]) for row in marks}
    for s in (A,B):
        raw = (args.data / f"contract-{s}.json").read_bytes()
        evidence = boundary["contract_receipts"][s]
        assert sha256(raw).hexdigest() == evidence["sha256"]
        spec = json.loads(raw, parse_float=D)["data"]
        assert spec["isInverse"] and spec["lotSize"]==1 and abs(D(spec["multiplier"]))==1

    class Exchange(Model):
        def __init__(self, cursors, gate):
            super().__init__(DAY, B, start, tapes, cursors, D("14.999"), args.delay_us)
            self.gate = gate
            self.active = {A:[], B:[]}
            self.quote = {A:None, B:None}
            self.used = defaultdict(int)
            self.flat_checks = []
            self.pair_position_on_poll = []
            self.prior_position_snapshot = None
            self.events = []

        def fill(self, order, qty, value, clock, role, quote):
            side, symbol = order["side"], order["symbol"]
            assert qty == 1 and order["remaining"] == qty
            key = (symbol, side, int(quote["local_timestamp"]))
            self.used[key] += qty
            order["remaining"] = 0
            self.active[symbol].remove(order)
            self.positions[symbol] += TRANSFER[side] * qty
            fee_rate = D(boundary["contract_receipts"][symbol][role + "FeeRate"])
            self.fills.append({"id":order["id"],"symbol":symbol,"side":side,"qty":qty,
                               "price":str(value),"fill_us":clock,"role":role,
                               "fee_btc":str(D(qty)*fee_rate/value),
                               "quote":quote,"position_lots_after":self.positions[symbol]})

        def quote_details(self, quote, side):
            field = "ask_" if side == "buy" else "bid_"
            return D(quote[field+"price"]), int(D(quote[field+"amount"]))

        def advance(self, until):
            for symbol,cursor in self.books.items():
                row = cursor.next_row
                while row is not None and int(row["local_timestamp"]) < until:
                    at = int(row["local_timestamp"])
                    if self.active[symbol]:
                        assert D(row["ask_price"]) > D(row["bid_price"]) > 0
                        for side in ("buy","sell"):
                            px, capacity = self.quote_details(row,side)
                            eligible = [o for o in self.active[symbol] if o["side"]==side and
                                        o["arrival_us"] < at and
                                        (o["rest_after_us"] is None or o["rest_after_us"] < at) and
                                        (px < D(o["limit"]) if side=="buy" else px > D(o["limit"]))]
                            eligible.sort(key=lambda o:(-D(o["limit"])*TRANSFER[side],o["arrival_us"],o["id"]))
                            consumed = self.used[(symbol,side,at)]
                            for o in eligible[:max(0,capacity-consumed)]:
                                self.fill(o,1,D(o["limit"]),at,"maker",row)
                    self.quote[symbol] = row
                    cursor.advance()
                    row=cursor.next_row

        def get_position_details(self, symbol):
            if symbol == A:
                self.advance(self.now*1000)
                current = list(self.positions.values())
                if self.prior_position_snapshot != current:
                    self.pair_position_on_poll.append({"poll_ms":self.now,"positions":dict(self.positions)})
                    self.prior_position_snapshot = current
                if len(self.orders) >= 4 and current == [0,0]:
                    outstanding = [x["id"] for rows in self.active.values() for x in rows]
                    self.flat_checks.append({"poll_ms":self.now,"unresolved_order_ids":outstanding})
                    if not outstanding:
                        raise Stopped("positions_and_orders_flat")
            return super().get_position_details(symbol)

        def create_limit_order(self,symbol,side,leverage,size,price):
            assert leverage==size==1
            limit = D(str(price))
            assert limit % D("0.1") == 0
            arr = self.now*1000+args.delay_us+STAGGER*self.count_on_poll
            self.count_on_poll += 1
            self.advance(arr)
            book = self.quote[symbol]
            at = int(book["local_timestamp"])
            assert at < arr
            ref, capacity = self.quote_details(book,side)
            marketable = ref <= limit if side=="buy" else ref >= limit
            available = capacity - self.used[(symbol,side,at)]
            gate = self.gate if symbol==B and len(self.orders)==1 else None
            dup = [x["id"] for x in self.active[symbol] if x["side"]==side]
            self.orders.append({"id":len(self.orders)+1,"symbol":symbol,"side":side,"qty":size,
                                "remaining":size,"limit":str(limit),"poll_ms":self.now,"arrived_quote":book,
                                "arrival_us":arr,"receipt_age_us":arr-at,"marketable":marketable,
                                "rest_after_us":gate,"prior_same_side_open_ids":dup,
                                "ticker_trade_ms":self.checked[symbol][0]})
            order = self.orders[-1]
            self.active[symbol].append(order)
            if marketable and available>=size and arr-at<=MAX_AGE and gate is None:
                self.fill(order,size,ref,arr,"taker",book)
            return {"orderId":str(order["id"])}

        def sleep(self, seconds):
            if self.now+seconds*1000>=self.end:
                self.advance(self.end*1000)
            super().sleep(seconds)

    def pnl(run):
        fills = run["fills"]
        if run["stop"] != "positions_and_orders_flat" or len(fills) != 4 or len(run["orders"]) != 4:
            return None
        if any(o["remaining"] or o["prior_same_side_open_ids"] for o in run["orders"]):
            return None
        gross, funding_cash = D(0), D(0)
        fund_events = []
        for s in (A,B):
            entry,close = [f for f in fills if f["symbol"]==s]
            assert entry["qty"]==close["qty"]==1 and entry["side"]!=close["side"]
            sign = TRANSFER[entry["side"]]
            gross += sign*(D(1)/D(entry["price"])-D(1)/D(close["price"]))
            if s==A:
                for row in rates:
                    event = int(row["time"])
                    if entry["fill_us"] < event*1000 < close["fill_us"]:
                        assert event in mark_open
                        signed=-sign*D(row["fundingRate"])/mark_open[event]
                        funding_cash+=signed
                        fund_events.append({"epoch_ms":event,"rate":row["fundingRate"],
                                            "public_mark_open":str(mark_open[event]),"btc":str(signed)})
        fees = sum((D(f["fee_btc"]) for f in fills),D(0))
        return {"gross_btc":str(gross),"fee_btc":str(fees),"funding_btc":str(funding_cash),
                "net_btc":str(gross-fees+funding_cash),"funding_events":fund_events}

    def audit(name, gate):
        cursors = {s:QuoteCursor(v[0],s) for s,v in books.items()}
        instance = Exchange(cursors,gate)
        try:
            result = instance.run(code)
        finally:
            for cur in cursors.values():
                cur.stream.close()
        report = {"path":name,"opening_b_rest_after_us":gate,"stop":result["stop"],
                  "orders":instance.orders,"fills":sorted(instance.fills,key=lambda x:(x["fill_us"],x["id"])),
                  "remaining_lots":instance.positions,"flat_checks":instance.flat_checks,
                  "poll_position_changes":instance.pair_position_on_poll,
                  "unresolved_order_ids":[o["id"] for o in instance.orders if o["remaining"]]}
        report["conditional_pnl"] = pnl(report)
        return report

    early,late = audit("first_quote_visibility",None),audit("later_opening_evidence_boundary",late_gate)
    assert early["fills"][1]["quote"] == boundary["earlier_crossing_quotes"][0]["first"]
    for variant in (early,late):
        assert variant["orders"][0]["poll_ms"] == start
        assert any(mark["positions"]=={A:1,B:-1} for mark in variant["poll_position_changes"])
        print(variant["path"],variant["stop"],variant["remaining_lots"],variant["unresolved_order_ids"])
        print("orders",[(o["id"],o["poll_ms"],o["symbol"],o["side"],o["limit"],o["remaining"],o["prior_same_side_open_ids"]) for o in variant["orders"]])
        print("fills",[(f["id"],f["fill_us"],f["price"],f["role"]) for f in variant["fills"]])
        print("conditional ledger",variant["conditional_pnl"])
    report = {
        "strategy_id":5767, "source_sha256":PIN, "parent_quote_clock_report_sha256":sha256(reference).hexdigest(),
        "protocol_sha256":sha256(Path(__file__).with_name("preregistration.md").read_bytes()).hexdigest(),
        "results":[], "order_arrival_delay_us":args.delay_us, "conditional_paths":[early,late],
        "funding_source_archive":{"sha256":rates_hash,"mark_1m_sha256":marks_hash,"event_count":len(rates)},
        "scope":[
            "Unmodified source runs against acknowledged hypothetical orders. The two fill schedules use the same quote selection and order accounting. The late path ignores earlier crossing observations for only the first quarterly opening order until the previous independent trade-through boundary. Later execution uses quotes in both paths.",
            "The quote archive has locally received top of book. Strict outside-price observations and visible capacity are model inputs, with no order-level acknowledgement or attributed fill. A funding debit uses the exchange one-minute mark open at settlement time.",
            "Net figures are conditional replay arithmetic for paths reaching flat positions and zero active orders with exactly four accepted and accounted legs. The published operator settings and actual queue and account history remain unresolved. No catalogued results are scored."
        ],
        "sources":{"original":"https://www.fmz.com/strategy/207009",
                   "fee_and_delivery_funding":"https://www.kucoin.com/announcement/kucoin-futures-fee-structure",
                   "perpetual_funding":"https://www.kucoin.com/support/26686295987353"}
    }
    raw=(json.dumps(report,indent=2,sort_keys=True)+"\n").encode()
    args.output.write_bytes(raw)
    print(sha256(raw).hexdigest())

if __name__=="__main__":
    main()
