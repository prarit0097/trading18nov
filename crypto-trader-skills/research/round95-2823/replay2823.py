import argparse
import csv
import io
import json
from decimal import Decimal as D, ROUND_DOWN, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

ROOT = Path.cwd()
MIN = 60_000
HOUR = 60 * MIN
DAY = 24 * HOUR
START = 1672531200000  # January 1, 2023 at 00:00 UTC
END = 1698854400000    # November 1, 2023 at 16:00 UTC
WARM = 1654041600000   # June 1, 2022 at 00:00 UTC
INITIAL = D(50000)
FEE = D("0.00025")
LOT = D("0.001")
MARKETS = {"BTCUSDT": D("0.1"), "ETHUSDT": D("0.01")}
PIN = "61940c7b13cc82627c6f5da3063ad9c4233e6280ef0e688265b49d805ef2fee0"


def verified_source(path):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == PIN
    source = raw.decode("utf-8")
    for term in ('setHTF1b = input.timeframe', 'setHTF2b = input.timeframe', "'Fixed TF'",
                 'ta.rsi( close_, mLength)', 'ta.vwma( hlc3 , ma_length )', 'ta.atr(stLength)',
                 'close_[1]>TrendUp[1]', 'close_[1]<TrendDown[1]', 'stLine > stLine[1]',
                 'stLine < stLine[1]', 'strategy.initial_capital = 50000', 'commission_value  = 0.025',
                 'slippage          = 1', 'tppercent = input.float(1', 'q1 = input.int    (5',
                 'stoploss = input.bool(false', 'strategy.netprofit', 'riskPerc                = input.int    (30',
                 'eqty(qty) =>', 'strategy.close("Long"', 'strategy.close("Short"',
                 'qty_percent=q1', 'dateRange = true'):
        assert term in source, term


class Archives:
    def __init__(self, previous):
        self.archive = previous / "public"
        self.receipts = {}
        for file in ("archives5211.json", "minute5211.json"):
            self.receipts.update(json.loads((previous / file).read_bytes()))

    def rows(self, market, interval, kind="klines", minimum="2022-05", maximum="2023-11"):
        for month in (f"{y}-{m:02}" for y in (2022, 2023) for m in range(1, 13)):
            if not minimum <= month <= maximum:
                continue
            name = f"{kind}-{market}-{interval}-{month}.zip"
            path = self.archive / name
            assert sha256(path.read_bytes()).hexdigest() == self.receipts[name]["sha256"]
            yield from zip_rows(path)

    def ohlcv(self, market, interval, kind="klines", minimum="2022-05"):
        return {int(r[0]): tuple(D(v) for v in r[1:6])
                for r in self.rows(market, interval, kind, minimum)}


def zip_rows(path):
    with ZipFile(path) as z, z.open(z.namelist()[0]) as file:
        for row in csv.reader(io.TextIOWrapper(file, encoding="utf-8")):
            if row[0].isdigit():
                yield row


def floor_step(value, step):
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def price_step(value, step):
    return (value / step).to_integral_value(rounding=ROUND_HALF_UP) * step


def ohlcv(group):
    return (group[0][0], max(r[1] for r in group), min(r[2] for r in group),
            group[-1][3], sum(r[4] for r in group))


def rma(values, length):
    out = []
    seed = []
    prior = None
    for v in values:
        if v is not None:
            if prior is None:
                seed.append(v)
                if len(seed) == length:
                    prior = sum(seed) / length
            else:
                prior = ((length - 1) * prior + v) / length
        out.append(prior)
    return out


def higher_rows(daily, first, last, days, phase):
    step = DAY * days
    start = first + ((phase - first // DAY) % days) * DAY
    bands = []
    for t in range(start, last - step + 1, step):
        h = ohlcv([daily[d] for d in range(t, t + step, DAY)])
        bands.append((t + step, h))
    return bands


def source_gates(daily, days, phase, start):
    bands = higher_rows(daily, start, END, days, phase)
    values = [b for _, b in bands]
    atr, up, down, vwma = [], [None], [None], []
    previous = None
    for i, (_, hi, lo, close, _) in enumerate(values):
        atr.append(hi - lo if previous is None else max(hi - lo, abs(hi - previous), abs(lo - previous)))
        if previous is not None:
            up.append(max(close - previous, 0))
            down.append(max(previous - close, 0))
        previous = close
        window = values[max(0, i-20):i+1]
        vwma.append(sum((r[1] + r[2] + r[3]) / 3 * r[4] for r in window) / sum(r[4] for r in window)
                    if len(window) == 21 else None)
    atr = rma(atr, 10)
    rsi = [(100 if loss == 0 else 100 - 100 / (1 + gain / loss)) if loss is not None else None
           for gain, loss in zip(rma(up, 14), rma(down, 14), strict=True)]
    gates = {}
    trend, side = 1, 0
    i = -1
    last_close = last_up = last_down = last_line = None
    for t in range(start, END - DAY + 1, DAY):
        while i + 1 < len(bands) and bands[i + 1][0] <= t:
            i += 1
        if i < 0 or atr[i] is None:
            continue
        chosen_close = values[i][3]
        a = chosen_close - 2 * atr[i]
        b = chosen_close + 2 * atr[i]
        if last_close is not None:
            a = max(a, last_up) if last_close > last_up else a
            b = min(b, last_down) if last_close < last_down else b
            if chosen_close > last_down:
                trend = 1
            elif chosen_close < last_up:
                trend = -1
        line = a if trend == 1 else b
        c = daily[t][3]
        # Inner wrapper lags one context bar, outer wrapper is realized
        # by the last confirmed band at/before the daily open.
        momentum = rsi[i - 1] if i > 0 else None
        close_sig = open_sig = 0
        if t >= START:
            if side == 1 and c < line:
                close_sig = 1
            elif side == -1 and c > line:
                close_sig = -1
            if vwma[i] is not None and momentum is not None and last_line is not None:
                if side != 1 and c > vwma[i] and momentum > 50 and c > line > last_line:
                    open_sig = 1
                elif side != -1 and c <= vwma[i] and momentum < 50 and c < line < last_line:
                    open_sig = -1
            if open_sig or close_sig:
                assert bands[i][0] <= t and bands[i-1][0] < bands[i][0]
                gates[t + DAY] = {"enter": open_sig, "exit": close_sig, "close": c, "line": line, "rsi": momentum,
                                  "vwma": vwma[i], "indicator_closed_ms": bands[i][0],
                                  "rsi_inner_closed_ms": bands[i-1][0], "decision_at": t + DAY}
            if open_sig:
                side = open_sig
            elif close_sig:
                side = 0
        last_close, last_up, last_down, last_line = chosen_close, a, b, line
    return gates


def funding_data(archive, market, extras):
    marks = archive.ohlcv(market, "1h", "markPriceKlines", "2023-01")
    name = f"markPriceKlines-{market}-1m-2023-02-24.zip"
    source_file = ROOT / "public" / name
    assert sha256(source_file.read_bytes()).hexdigest() == extras[name]["sha256"]
    fallback = {int(r[0]): D(r[1]) for r in zip_rows(source_file)}
    out = {}
    for r in archive.rows(market, "fundingRate", "fundingRate", "2023-01"):
        timestamp = int(r[0])
        t = (timestamp + 1000) // HOUR * HOUR
        if not START <= t < END:
            continue
        assert abs(timestamp - t) <= 1000 and t not in out
        out[t] = D(r[2]), marks[t][0] if t in marks else fallback[t], timestamp, ("1h" if t in marks else "1m")
    assert set(out) == set(range(START, END, 8 * HOUR))
    return out


def drawdown(profits):
    value, peak, dd, ratio = (D(0), INITIAL, D(0), D(0))
    for result in profits:
        value += result
        equity = INITIAL + value
        peak = max(peak, equity)
        dd, ratio = max(dd, peak - equity), max(ratio, (peak - equity) / peak)
    return value, sum(x > 0 for x in profits), dd, ratio


class Portfolio:
    def __init__(self, tick, gates, funding, enable_limit=True, fee=FEE, rearm=False):
        self.tick, self.gates, self.funding, self.fee = tick, gates, funding, fee
        self.enable_limit = enable_limit
        self.rearm = rearm
        self.position = None
        self.trades = []
        self.pine_realized = D(0)
        self.funding_cash = D(0)

    def open(self, stamp, price, side, signal_close, capital):
        q = floor_step(capital * D("0.30") / signal_close, LOT)
        fill = price + side * self.tick
        assert q > 0 and fill > 0
        target = price_step(fill * (1 + side * D("0.01")), self.tick)
        self.position = {"side": side, "entry_ms": stamp, "entry_fill": fill, "entry_market_ref": price, "quantity": q,
                         "entry_fee": q * fill * self.fee, "remaining": q, "target": target,
                         "target_qty": floor_step(q * D("0.05"), LOT),
                         "target_first_active_ms": stamp + DAY, "last_target_ms": None,
                         "marked_funding": [], "exits": []}

    def exit(self, stamp, fill, qty, reason, market_ref):
        p = self.position
        assert qty > 0 and qty <= p["remaining"] and stamp >= p["entry_ms"]
        gross = p["side"] * qty * (market_ref - p["entry_market_ref"])
        execution = qty * (abs(fill - market_ref) + abs(p["entry_fill"] - p["entry_market_ref"]))
        fees = qty * (p["entry_fill"] + fill) * self.fee
        realized = gross - execution - fees
        assert realized == p["side"] * qty * (fill - p["entry_fill"]) - fees
        p["exits"].append({"ms": stamp, "fill": fill, "ref": market_ref, "size": qty, "reason": reason,
                           "gross": gross, "execution": execution, "fees": fees, "after_execution_fees": realized})
        p["remaining"] -= qty
        self.pine_realized += realized
        if not p["remaining"]:
            self.trades.append(p)
            self.position = None

    def advance(self, t, row):
        p = self.position
        if not p and t not in self.gates:
            return
        market_open = D(row[1])
        if p and t in self.funding:
            rate, mark, stamp, resolution = self.funding[t]
            cash = -p["side"] * p["remaining"] * rate * mark
            self.funding_cash += cash
            p["marked_funding"].append({"rate": rate, "mark": mark, "event_ms": stamp,
                                        "model_ms": t, "resolution": resolution, "qty": p["remaining"], "cash": cash})
        if t in self.gates:
            decision = self.gates[t]
            capital = INITIAL + self.pine_realized
            assert decision["decision_at"] == t
            if p and (decision["exit"] == p["side"] or decision["enter"] == -p["side"]):
                self.exit(t, market_open - self.tick * p["side"], p["remaining"],
                          "supertrend_reverse" if decision["enter"] else "supertrend_market", market_open)
            if not self.position and decision["enter"]:
                self.open(t, market_open, decision["enter"], decision["close"], capital)
            p = self.position
        if self.enable_limit and p and t >= p["target_first_active_ms"]:
            day_is_new = p["last_target_ms"] is None or t // DAY != p["last_target_ms"] // DAY
            if not day_is_new or (p["exits"] and not self.rearm):
                return
            quantity = floor_step(p["remaining"] * D("0.05"), LOT) if self.rearm else p["target_qty"]
            if not quantity:
                return
            high, low = D(row[2]), D(row[3])
            side, target = p["side"], p["target"]
            if (side == 1 and high >= target) or (side == -1 and low <= target):
                ref = max(market_open, target) if side == 1 else min(market_open, target)
                p["last_target_ms"] = t
                self.exit(t, ref, quantity, "5pct_limit_at_1pct", ref)

    def report(self):
        leg_groups = [p["exits"] for p in self.trades]
        gross = [sum(x["gross"] for x in legs) for legs in leg_groups]
        fees = [sum(x["fees"] for x in legs) for legs in leg_groups]
        execution = [sum(x["execution"] for x in legs) for legs in leg_groups]
        funded = [sum((f["cash"] for f in p["marked_funding"]), D(0)) for p in self.trades]
        economic = [g-f-e+u for g, f, e, u in zip(gross, fees, execution, funded, strict=True)]
        g, h, n = (drawdown(v) for v in (gross, [g - f for g, f in zip(gross, fees, strict=True)], economic))
        adjusted = self.position["exits"] if self.position else []
        adjusted_gross = sum((o["gross"] for o in adjusted), D(0))
        adjusted_fees = sum((o["fees"] for o in adjusted), D(0))
        assert sum(sum(x["after_execution_fees"] for x in p) for p in leg_groups) + sum(x["after_execution_fees"] for x in adjusted) == self.pine_realized
        return {"trades": len(self.trades), "unsettled": int(self.position is not None),
                "gross": g[0], "fees": sum(fees), "after_fees": h[0], "execution": sum(execution),
                "funding": sum(funded), "net": n[0], "gross_wins": g[1], "fee_wins": h[1], "net_wins": n[1],
                "gross_dd": g[2], "fee_dd": h[2], "net_dd": n[2], "net_dd_pct": n[3],
                "realized_gross": g[0] + adjusted_gross,
                "realized_after_fees": h[0] + adjusted_gross - adjusted_fees,
                "realized_net": self.pine_realized + self.funding_cash,
                "events": {"partial exit fill": sum(x["reason"].startswith("5pct") for legs in leg_groups for x in legs)},
                "ledger": self.trades, "open_at_end": self.position}


def replay(market, step, archive, extras):
    daily = archive.ohlcv(market, "1d")
    higher = archive.ohlcv(market, "1h")
    for t in range(WARM, END - DAY + 1, DAY):
        assert ohlcv([higher[h] for h in range(t, t + DAY, HOUR)])[:4] == daily[t][:4]
    funding = funding_data(archive, market, extras)
    lanes = {"fixed_D_warm": Portfolio(step, source_gates(daily, 1, 0, WARM), funding),
             "fixed_D_cold": Portfolio(step, source_gates(daily, 1, 0, START), funding),
             "fixed_D_no_TP_alternate": Portfolio(step, source_gates(daily, 1, 0, WARM), funding, False),
             "fixed_D_daily_target_rearm": Portfolio(step, source_gates(daily, 1, 0, WARM), funding, rearm=True)}
    for phase in range(4):
        name = f"confirmed_4D_phase_{phase}"
        lanes[name] = Portfolio(step, source_gates(daily, 4, phase, WARM), funding)
    last = START - MIN
    for row in archive.rows(market, "1m", minimum="2023-01"):
        t = int(row[0])
        if t < START or t >= END:
            continue
        assert t == last + MIN
        last = t
        if t % DAY == 0:
            assert D(row[1]) == daily[t][0]
        for runner in lanes.values():
            runner.advance(t, row)
    assert last == END - MIN
    paths = {n: b.report() for n, b in lanes.items()}
    print(market, [(n, p["trades"], p["events"], p["net"]) for n, p in paths.items()])
    return {"markets": paths, "gates": {n: b.gates for n, b in lanes.items()}, "market_hashes": archive.receipts}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("source", type=Path)
    p.add_argument("archives", type=Path)
    args = p.parse_args()
    verified_source(args.source)
    archive = Archives(args.archives)
    extras = json.loads((ROOT / "extra2823.json").read_bytes())
    results = {market: replay(market, step, archive, extras) for market, step in MARKETS.items()}
    (ROOT / "replay2823.json").write_text(json.dumps(results, default=str, indent=2)+"\n",encoding="utf-8",newline="\n")
