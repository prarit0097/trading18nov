import csv
import io
import json
from collections import deque
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

ROOT = Path.cwd()
PUBLIC = ROOT / "public"
SECOND = 1000
MINUTE = SECOND * 60
HOUR = MINUTE * 60
DAY = HOUR * 24
START = 1671062400000  # 2022-12-15 UTC
END = 1703116800000    # 2023-12-21 UTC
WARM = 1654041600000   # 2022-06-01 UTC
ID = 5211
FEE = D("0.0007")
TICKS = {"BTCUSDT": D("0.1"), "ETHUSDT": D("0.01")}
LOT = D("0.001")
INITIAL = D(50000)
PINNED_SOURCE = "11ce7384dc8200d56c6ab45ce507e7c8a53c9775665e4096c5e50ccbe512d93e"


def table(market, interval, kind="klines"):
    for path in sorted(PUBLIC.glob(f"{kind}-{market}-{interval}-*.zip")):
        with ZipFile(path) as z, z.open(z.namelist()[0]) as file:
            for row in csv.reader(io.TextIOWrapper(file, encoding="utf-8")):
                if row[0].isdigit():
                    yield row


def validate_inputs(source_path, manifests):
    body = source_path.read_bytes()
    assert sha256(body).hexdigest() == PINNED_SOURCE
    text = body.decode("utf-8")
    for x in (
        'period: 1d', 'basePeriod: 1h', 'commission_value=0.07',
        'default_qty_type = strategy.percent_of_equity, default_qty_value = 100',
        'pyramiding=0', 'defval="5"', "ribbon_period = input(39",
        'TrendLength  = input(3', 'RSILength  = input(34',
        'belowRSIFilter  = input(50', 'defval=7', 'defval=23', 'defval = 10',
        'length = input(15', 'lower = input(12', 'rsi(upper_s, lower_s)',
        'long_trailing = input(1.3', 'strategy.position_avg_price * (1 + long_tp1_inp)',
        'long_tp1_inp = input(1', 'long_tp1_qty = input(20', 'ATR_period=input(40',
        'multiplier = input(2', 'valuewhen(entry_long,close,0)',
        'SL_floating_long = entry_price_long - multiplier*Atr(ATR_period,res)',
        'strategy.exit("TP1","long", qty_percent=long_tp1_qty, limit=long_take_level_1)',
        'strategy.exit("Trail stop","long"', 'strategy.close("long", exit_long == true',
    ):
        assert x in text, x
    assert text.count("barstate.isrealtime ? 1 : 0") == 7
    for manifest in manifests:
        for name, receipt in manifest.items():
            expected = receipt["sha256"]
            assert sha256((PUBLIC / name).read_bytes()).hexdigest() == expected, name


def bars(market, interval, kind="klines"):
    return {int(row[0]): tuple(D(c) for c in row[1:6]) for row in table(market, interval, kind)}


def as_bar(rows):
    return rows[0][0], max(r[1] for r in rows), min(r[2] for r in rows), rows[-1][3]


def threshold(previous, x, line):
    return previous is not None and x is not None and previous <= line < x


def ema(prior, value, length):
    return value if prior is None else prior + D(2) * (value - prior) / (length + 1)


def signals(days, five, warm, finish, offset=0):
    history, diffs, up_flows, down_flows = (deque(maxlen=n) for n in (39, 34, 15, 15))
    ribbon, fast, slow, sig, macd_edge, mf_before = (None,) * 6
    previous_c, previous_typ, atr, up_rma, down_rma, anchor = (None,) * 6
    output = {}
    for t in range(warm - offset, finish - offset, DAY):
        day = days[t]
        # The historical Pine v4 merge returns only the last complete 5m bar.
        vis = t + DAY
        open_, high, low, close, volume = five[vis - 5 * MINUTE]
        assert day[3] == close and vis - 5 * MINUTE >= t
        typ = (high + low + close) / 3
        if previous_typ is not None:
            up_flows.append(volume * typ if typ > previous_typ else D(0))
            down_flows.append(volume * typ if typ < previous_typ else D(0))
        flow = None
        if len(up_flows) == 15 and sum(up_flows) + sum(down_flows) > 0:
            flow = D(100) * sum(up_flows) / (sum(up_flows) + sum(down_flows))
        previous_typ = typ
        if previous_c is not None:
            diff = close - previous_c
            diffs.append(diff)
            up, down = max(diff, 0), max(-diff, 0)
            if up_rma is not None:
                up_rma += (up - up_rma) / 34
                down_rma += (down - down_rma) / 34
            elif len(diffs) == 34:
                up_rma = sum(max(x, 0) for x in diffs) / D(34)
                down_rma = sum(max(-x, 0) for x in diffs) / D(34)
        tr = max(high - low, abs(high - previous_c), abs(low - previous_c)) if previous_c is not None else None
        if tr is not None:
            atr = tr if atr is None else atr + (tr - atr) / 40
        previous_c = close
        rsi = (D(100) * up_rma / (up_rma + down_rma)
               if up_rma is not None and up_rma + down_rma > 0 else None)
        history.append(close)
        ribbon, fast, slow = ema(ribbon, close, 39), ema(fast, close, 7), ema(slow, close, 23)
        m = fast - slow
        sig = ema(sig, m, 10)
        trend = len(history) == 39 and ribbon > sum(history) / 39
        macd_cross = threshold(macd_edge, m - sig, 0)
        mfi_cross = threshold(mf_before, flow, 12)
        macd_edge, mf_before = m - sig, flow
        raw = (macd_cross or (mfi_cross and trend)) and rsi is not None and rsi < 50 and close > sum(list(history)[-3:]) / 3
        if raw:
            anchor = close
        sl = anchor - 2 * atr if anchor is not None else None
        if t >= START - offset:
            output[vis] = {"raw": raw, "enter": raw and trend, "exit": sl is not None and day[3] < sl,
                           "anchor": anchor, "atr": atr, "stop": sl, "rsi": rsi, "flow": flow,
                           "ribbon": ribbon, "macd": m, "signal": sig, "observation": vis - 5 * MINUTE}
    assert len(output) == (END - START) // DAY
    assert all(r["observation"] < t for t, r in output.items())
    return output


def chart_inputs(market):
    daily, hourly, five = (bars(market, name) for name in ("1d", "1h", "5m"))
    for t in range(WARM - 15 * DAY, END, DAY):
        assert daily[t][:4] == as_bar([hourly[h] for h in range(t, t + DAY, HOUR)])
    disputed = {
        t: (hourly[t][:4], as_bar([five[b] for b in range(t, t + HOUR, 5 * MINUTE)]))
        for t in range(WARM - 15 * DAY, END, HOUR)
        if hourly[t][:4] != as_bar([five[b] for b in range(t, t + HOUR, 5 * MINUTE)])
    }
    return daily, hourly, five, disputed


def funding_rates(market):
    mark = bars(market, "1h", "markPriceKlines")
    values = {}
    for row in table(market, "fundingRate", "fundingRate"):
        stamp = int(row[0])
        if START - 8 * HOUR <= stamp < END:
            hour = (stamp + SECOND) // HOUR * HOUR
            assert abs(stamp - hour) <= SECOND
            assert hour not in values
            values[hour] = D(row[2]), mark[hour][0] if hour in mark else None, stamp
    assert len(values) == (END - START) // (8 * HOUR) + 1
    return values


if __name__ == "__main__":
    for market in TICKS:
        daily, _, five, _ = chart_inputs(market)
        rows = signals(daily, five, WARM, END)
        print(market, [(t, r["stop"]) for t, r in rows.items() if r["enter"]])
        f = funding_rates(market)
        print("funding events", len(f), min(f), max(f))
