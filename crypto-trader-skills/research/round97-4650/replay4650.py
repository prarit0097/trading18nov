import argparse
import json
import sys
from collections import Counter
from decimal import Decimal as D, ROUND_DOWN, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path

ROOT = Path.cwd()
MARKETS = {"BTCUSDT": D("0.1"), "ETHUSDT": D("0.01")}
PIN = "f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c"
M = 60_000
H = 60 * M
DAY = 24 * H
START = 1672502400000  # 2022-12-31 16:00 UTC
END = 1699459200000    # 2023-11-08 16:00 UTC
INITIAL = D(50000)
FEE = D("0.0001")
LOT = D(".001")


def patch_scope(path):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == PIN
    text = raw.decode("utf-8")
    for exact in ('ma = sma(ohlc4, 3)', 'input(-5.0', 'input(5.0', 'input(2.0',
                  'default_qty_value = 100, pyramiding = 0',
                  'strategy.entry("Long", strategy.long, limit = long)',
                  'strategy.entry("Take", strategy.short, 0, limit =',
                  'strategy.entry("Stop", strategy.short, 0, stop =',
                  'if strategy.position_size == 0',
                  'strategy.cancel("Take")', 'strategy.cancel("Stop")'):
        assert exact in text, exact


def pin_tick(value, step, mode=ROUND_HALF_UP):
    return (value / step).to_integral_value(rounding=mode) * step


def snapshot_bars(broker, daily, session):
    for open_, bar in daily.items():
        if open_ < START - 4*DAY or open_ >= END:
            continue
        assert (open_ - session) % DAY == 0
    events = {}
    start = START + ((session - START) % DAY)
    for t in range(start, END, DAY):
        parts = [daily[t - a*DAY] for a in (3, 2, 1)]
        ma = sum(sum(r[:4]) for r in parts) / 12
        events[t] = {"entry": pin_tick(ma * D(".95"), broker),
                     "first_observation": t - 3*DAY, "last_observation": t - DAY}
    return events


def aggregate(records):
    return (records[0][0], max(x[1] for x in records), min(x[2] for x in records),
            records[-1][3], sum(x[4] for x in records))


def build_days(hourly, session):
    left = START - 5*DAY
    left += (session - left) % DAY
    return {t: aggregate([hourly[q] for q in range(t, t + DAY, H)])
            for t in range(left, END, DAY) if t+DAY-H in hourly}


class Book:
    def __init__(self, tick, day_prices, rates, *, zero, stop_first):
        self.tick, self.day_prices, self.rates = tick, day_prices, rates
        self.zero, self.stop_first = zero, stop_first
        self.wallet = INITIAL
        self.lot = None
        self.working = None
        self.closed = []
        self.opens = []
        self.ambiguous = []
        self.marks = []
        self.unsettled_fee = D(0)

    def exit(self, t, px, market_ref, boundary):
        p = self.lot
        assert p is not None and px > 0
        turnover = p["size"] * (p["fill"] + px)
        pnl = p["side"] * p["size"] * (px - p["fill"])
        gross = p["side"] * p["size"] * (market_ref - p["ref"])
        execution = gross - pnl
        fees = FEE * turnover
        self.wallet += pnl - FEE * p["size"] * px
        self.closed.append(dict(p, exit_ms=t, exit_fill=px, exit_ref=market_ref, exit_rule=boundary,
                                total_fees=fees, pnl=gross, execution=execution,
                                after_fees=gross-fees, net=gross-fees-execution+p["funding"]))
        self.lot = None
        self.unsettled_fee = D(0)

    def enter(self, t, px, ref, side, size, trigger):
        p = {"entry_ms": t, "fill": px, "ref": ref, "side": side, "size": size,
             "funding": D(0), "funding_legs": [], "entry_rule": trigger}
        self.lot = p
        self.unsettled_fee = FEE * size * px
        self.wallet -= self.unsettled_fee
        self.opens.append((t, px, side, size, trigger))

    def at_boundary(self, t):
        if t in self.day_prices:
            stamp = self.day_prices[t]
            if self.lot and self.lot["side"] == 1 and self.zero != "reject":
                # FMZ documents fee-inclusive position basis. Daily order decision
                # uses existing position only, so a long cannot submit another Long.
                basis = self.lot["fill"] * (1 + FEE)
                self.working = {"stop": pin_tick(basis * D(".98"), self.tick),
                                "take": pin_tick(basis * D("1.05"), self.tick), "submitted_ms": t}
            elif not self.lot or self.lot["side"] == -1:
                self.working = {"buy": stamp["entry"], "submitted_ms": t}
            else:
                self.working = None

    def tick_minute(self, t, quote):
        if self.lot and t in self.rates:
            rate, mark, source_t, interval = self.rates[t]
            delta = -self.lot["side"] * self.lot["size"] * rate * mark
            self.lot["funding"] += delta
            self.wallet += delta
            self.lot["funding_legs"].append({"ms": t, "rate_ms": source_t, "mark": mark, "resolution": interval,
                                             "rate": rate, "credit": delta})
        self.at_boundary(t)
        if not self.working:
            return
        o,h,l = quote
        order = self.working
        decision = None
        if "buy" in order:
            limit = order["buy"]
            # A price strictly through the limit by one quote increment clears the modeled order.
            if o <= limit - self.tick or l <= limit - self.tick:
                ref = min(o, limit)
                decision = ("Long",ref,ref,1)
        else:
            sl, tp = order["stop"], order["take"]
            if o <= sl:
                decision = ("Stop",o - self.tick,o,-1)
            elif o >= tp + self.tick:
                decision = ("Take",o,o,-1)
            else:
                adverse, favorable = l <= sl, h >= tp + self.tick
                if adverse and favorable:
                    self.ambiguous.append((t, o,h,l,sl,tp))
                if adverse and (self.stop_first or not favorable):
                    decision = ("Stop",sl-self.tick,sl,-1)
                elif favorable:
                    decision = ("Take",tp,tp,-1)
        if decision is None:
            return
        trigger, fill, ref, side = decision
        if self.lot is not None:
            self.exit(t, fill, ref, trigger)
            self.closed[-1]["exit_posted_ms"] = order["submitted_ms"]
            self.closed[-1]["exit_trigger_prices"] = order
        if side==1:
            qty = pin_tick(self.wallet / fill, LOT, ROUND_DOWN)
        elif self.zero=="one":
            qty = D(1)
        else:
            qty = D(0)
        if qty >= 1:
            self.enter(t, fill, ref, side, qty, trigger)
            self.lot["entry_posted_ms"] = order["submitted_ms"]
            self.lot["entry_trigger_prices"] = order
        self.working = None

    def metrics(self):
        g, c, n = [], [], []
        for p in self.closed:
            g.append(p["pnl"])
            c.append(p["after_fees"])
            n.append(p["net"])
        dr = [dd(xs) for xs in (g,c,n)]
        gross, after, net = (sum(xs,D(0)) for xs in (g,c,n))
        open_funding = self.lot["funding"] if self.lot else D(0)
        assert abs(self.wallet - INITIAL - net - open_funding + self.unsettled_fee) < D("1e-19")
        return {"trades":len(n), "unsettled":int(self.lot is not None), "gross_wins":sum(x>0 for x in g),
                "fee_wins":sum(x>0 for x in c), "net_wins":sum(x>0 for x in n), "gross": gross,
                "fees":sum((r["total_fees"] for r in self.closed),D(0)), "after_fees":after,
                "execution":sum((r["execution"] for r in self.closed),D(0)),
                "funding":sum((r["funding"] for r in self.closed),D(0)), "net":net,
                "gross_dd":dr[0][0], "fee_dd":dr[1][0], "net_dd":dr[2][0], "net_dd_pct":dr[2][1],
                "realized_gross":gross, "realized_after_fees":after, "realized_net":net,
                "ledger": self.closed, "ambiguous_one_minute":self.ambiguous, "terminal":self.lot,
                "entry_events":len(self.opens), "terminal_fee":self.unsettled_fee,
                "exit_reasons":dict(Counter(p["exit_rule"] for p in self.closed))}


def dd(pnls):
    equity = peak = INITIAL
    maximum = ratio = D(0)
    for change in pnls:
        equity += change
        peak = max(peak,equity)
        maximum = max(maximum,peak-equity)
        ratio = max(ratio,(peak-equity)/peak)
    return maximum, ratio


def funding_map(archive, market, path):
    from replay2823 import zip_rows
    mark = archive.ohlcv(market,"1h","markPriceKlines","2022-12")
    name = f"markPriceKlines-{market}-1m-2023-02-24.zip"
    manifest = json.loads((path / "extra2823.json").read_bytes())
    extra = path/"public"/name
    assert sha256(extra.read_bytes()).hexdigest() == manifest[name]["sha256"]
    alternate = {int(r[0]):D(r[1]) for r in zip_rows(extra)}
    rates = {}
    for r in archive.rows(market,"fundingRate","fundingRate","2022-12"):
        f = int(r[0])
        t=(f+1000)//H*H
        if START <= t < END:
            assert abs(f-t)<=1000
            z, iv = (mark[t][0],"1h") if t in mark else (alternate[t],"1m")
            rates[t] = (D(r[2]),z,f,iv)
    assert set(rates)==set(range(START,END,8*H))
    return rates


def run(market, pair, archive, extra):
    hourly = archive.ohlcv(market,"1h")
    true_daily = archive.ohlcv(market,"1d")
    utc, local = (build_days(hourly,o) for o in (0,16*H))
    assert all(utc[t][:4] == true_daily[t][:4] for t in utc if START <= t < END-DAY)
    rates = funding_map(archive,market,extra)
    lanes={}
    for clock, day_rows, offset in (("utc",utc,0),("utc_plus8",local,16*H)):
        signal = snapshot_bars(pair,day_rows,offset)
        for zero, priority in (("one",True),("one",False),("flatten",True),("reject",True)):
            lanes[(clock,zero,priority)] = Book(pair,signal,rates,zero=zero,stop_first=priority)
    before=START-M
    for row in archive.rows(market,"1m",minimum="2022-12"):
        t=int(row[0])
        if START <= t < END:
            assert before+M==t
            before=t
            q=tuple(D(x) for x in row[1:4])
            for broker in lanes.values():
                broker.tick_minute(t,q)
    assert before==END-M
    outcome={"|".join(map(str,k)):b.metrics() for k,b in lanes.items()}
    print(market, [(n,x["trades"],x["net"],len(x["ambiguous_one_minute"]),x["exit_reasons"]) for n,x in outcome.items()])
    return outcome


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("source",type=Path)
    p.add_argument("minute_archive",type=Path)
    p.add_argument("r95_scratch",type=Path)
    p.add_argument("r95_code",type=Path)
    args=p.parse_args()
    patch_scope(args.source)
    sys.path.insert(0,str(args.r95_code.resolve()))
    from replay2823 import Archives
    archive=Archives(args.minute_archive)
    evidence={m:run(m,tick,archive,args.r95_scratch) for m,tick in MARKETS.items()}
    (ROOT/"replay4650.json").write_text(json.dumps(evidence,default=str,indent=2)+"\n",encoding="utf8",newline="\n")
