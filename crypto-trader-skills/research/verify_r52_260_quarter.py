"""Audit the original Dual Thrust on named BTC quarterly observations."""

import gzip
import hashlib
import json
import sys
from decimal import Decimal as D
from pathlib import Path

INPUT = "351ec109bc40a68cb62dbe6e7204b9d32733debb99b67355c07453f859afeabb"
RECEIPT = "ab356eebaacb1707fcc5462ea25a598c9c40d91a52e5596b3de2ba8ac6d9d0d1"
ENGINE = "10759660cb8d8979176908703326e8e2a83d9f25edc31e11e0b22330f7d3b483"
START, END = 1788883200000, 1789056000000
DAY, HOUR, MINUTE = 86400000, 3600000, 60000
FACE, CAPITAL, FEE = D(100), D("0.1"), D("0.0005")
TICK = D("0.1")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def close(a, b):
    assert abs(a - b) < D("0.000000000001"), (a, b)


def px(raw):
    return D(raw) / 10


def bars_at(bars, start, end):
    return [bars[t] for t in range(start, end, MINUTE)]


def audit(directory, worker):
    packed = (directory / "round52-260-input.json.gz").read_bytes()
    assert sha(packed) == INPUT
    job = json.loads(gzip.decompress(packed))
    assert job["params"] == {"NPeriod": 4, "Ks": 0.5, "Kx": 0.5, "AmountOP": 1}
    assert sha(job["script"].encode()) == job["source_sha256"]
    assert (
        job["market_input_sha256"]
        == "1acad0cd3837541c2cd45ff24353816e42f09daf6727b00544a787316e7b52e7"
    )
    bars = {r[0]: r for r in job["market"]["data"]}
    a, b = (
        (directory / f"{label}.json.gz").read_bytes() for label in ("first", "repeat")
    )
    assert a == b and sha(a) == RECEIPT
    receipt = json.loads(gzip.decompress(a), parse_float=D)
    worker_bytes = worker.read_bytes()
    assert (
        sha(worker_bytes) == receipt["worker_sha256"]
        and receipt["engine_sha256"] == ENGINE
    )
    assert receipt["cut"] == END and not receipt["resting"]
    desks = []
    for day, stamp in zip(
        receipt["chartDays"], range(START, END + 1, DAY), strict=True
    ):
        assert day["bars"][-1]["Time"] == stamp
        historical = []
        for actual, bar_start in zip(
            day["bars"][:-1], range(stamp - 4 * DAY, stamp, DAY), strict=True
        ):
            data = bars_at(bars, bar_start, bar_start + DAY)
            expected = [
                px(data[0][1]),
                px(max(r[2] for r in data)),
                px(min(r[3] for r in data)),
                px(data[-1][4]),
            ]
            assert actual["Time"] == bar_start
            assert [actual[k] for k in ("Open", "High", "Low", "Close")] == expected
            historical.append(expected)
        high, low = max(x[1] for x in historical), min(x[2] for x in historical)
        high_close = max(x[3] for x in historical)
        low_close = min(x[3] for x in historical)
        width = max(high - low_close, high_close - low)
        opening = day["bars"][-1]["Open"]
        assert opening == px(bars[stamp][1])
        assert (
            day["UpTrack"] == opening + width / 2
            and day["DownTrack"] == opening - width / 2
        )
        desks.append(
            {
                "day_ms": stamp,
                "width": str(width),
                "up": str(day["UpTrack"]),
                "down": str(day["DownTrack"]),
            }
        )
    [order] = receipt["orders"]
    assert (
        order["method"] == "Sell" and order["direction"] == "sell" and order["q"] == 1
    )
    native = order["order"]
    assert native["Status"] == 1 and native["DealAmount"] == native["Amount"] == 1
    assert (
        native["Offset"] == 0 and native["Type"] == 1 and native["Time"] == order["ts"]
    )
    fill = native["AvgPrice"]
    minute = order["ts"] // MINUTE * MINUTE
    assert (
        bars[minute][5] > 0
        and px(bars[minute][3]) - TICK <= fill <= px(bars[minute][2]) + TICK
    )
    assert abs(order["p"] / D("0.999") - fill) < D("0.0000001")
    assert order["bar"]["Close"] <= D(desks[1]["down"])
    earlier = bars_at(bars, START, START + DAY)
    assert min(px(c[3]) for c in earlier) > D(desks[0]["down"])
    assert max(px(c[2]) for c in earlier) < D(desks[0]["up"])
    later = bars_at(bars, START + DAY, minute)
    assert min(px(c[3]) for c in later) > D(desks[1]["down"])
    assert max(px(c[2]) for c in bars_at(bars, START + DAY, END)) < D(desks[1]["up"])
    fee = FACE * FEE / fill
    margin = FACE / fill / 10
    amounts = []
    for (t, [snapshot]), expected in zip(
        receipt["snapshots"], range(START, END + 1, HOUR), strict=True
    ):
        assert t == expected
        symbol = snapshot["Symbols"]["BTC_USD.quarter"]
        mark = D(symbol["Last"])
        [asset] = snapshot["Assets"]
        post = t >= order["ts"]
        paid = fee if post else D(0)
        used = margin if post else D(0)
        pnl = FACE * (1 / mark - 1 / fill) if post else D(0)
        close(asset["Commission"], paid)
        close(asset["Amount"] + used, CAPITAL - paid)
        assert abs(snapshot["PnL"] - (pnl - paid)) < FACE * TICK / (mark - TICK) ** 2
        assert (
            px(min(bars[t][3], bars[t - MINUTE][3])) - TICK
            <= mark
            <= px(max(bars[t][2], bars[t - MINUTE][2])) + TICK
        )
        amounts.append(CAPITAL + pnl - paid)
    [position] = receipt["positions"]
    assert (
        position["Amount"] == 1 and position["Type"] == 1 and position["Price"] == fill
    )
    close(position["Margin"], margin)
    account = receipt["account"]
    close(account["Stocks"] + margin, CAPITAL - fee)
    assert abs(account["UPnL"] - position["Profit"]) < D("0.0000000005")
    close(account["Equity"], CAPITAL + account["UPnL"] - fee)
    assert (
        abs(receipt["account"]["Equity"] - amounts[-1])
        < FACE * TICK / (mark - TICK) ** 2
    )
    peak, dd, dd_pct = CAPITAL, D(0), D(0)
    for value in amounts:
        peak = max(peak, value)
        dd = max(dd, peak - value)
        dd_pct = max(dd_pct, (peak - value) / peak)
    result = {
        "id": 260,
        "market": "OKX BTC-USD-260925 inverse quarter",
        "quote_currency": "BTC",
        "period": "2026-09-08 16:00 – 2026-09-10 16:00 UTC",
        "interval": "1d chart, 1m native simulation",
        "group": "Original JavaScript / dated OKCoin quarter",
        "exit": "One source short remains open",
        "gross": 0,
        "fees": 0,
        "after_fees": 0,
        "net": 0,
        "execution": 0,
        "funding": 0,
        "gross_dd": 0,
        "fee_dd": 0,
        "net_dd": 0,
        "net_dd_pct": 0,
        "gross_wins": 0,
        "fee_wins": 0,
        "net_wins": 0,
        "trades": 0,
        "unsettled": 1,
    }
    return {
        "coverage": [
            [
                260,
                "Tested · original Dual Thrust on dated BTC quarter",
                "Exact publisher parameters and an isolated native run produce one filled short and no reversal in the selected daily-chart scope. Independent tape and BTC accounting verify all 49 marks.",
            ]
        ],
        "results": [result],
        "source": {
            k: job[k]
            for k in (
                "source_url",
                "source_sha256",
                "archive_sha256",
                "publisher",
                "public_html_sha256",
                "params",
                "market_input_sha256",
            )
        },
        "proof": {
            "worker_sha256": sha(worker_bytes.replace(b"\r\n", b"\n")),
            "executed_worker_sha256": sha(worker_bytes),
            "engine_sha256": ENGINE,
            "input_sha256": INPUT,
            "repeated_receipt_sha256": RECEIPT,
            "reviewed_marks": len(amounts),
        },
        "bands": desks,
        "terminal": {
            "open_short_contracts": 1,
            "entry_usd": str(fill),
            "entry_fee_btc": str(fee),
            "net_marked_btc": str(receipt["account"]["Equity"] - CAPITAL),
            "marked_dd_btc": str(dd),
            "marked_dd_fraction": str(dd_pct),
        },
        "method": "The source description specifies daily reversals, but leaves dates and wallet unspecified. This fixed 48-hour test uses the study-selected dated quarter and a 0.1 BTC wallet with 0.02% / 0.05% modeled maker/taker fees. Chart scaffolding records PlotRecords and PlotHLine outputs externally without affecting trade decisions; PlotFlag is handled as a no-op. Native sub-minute quotes are simulated from independently reconciled official signed trades and posted minute candles. The marketable fill includes the runtime's one-tick sell quote offset. The closed-trade metrics exclude the still-open short; marks include entry fee and open exposure.",
    }


if __name__ == "__main__":
    directory, worker, output = map(Path, sys.argv[1:])
    output.write_text(
        json.dumps(audit(directory, worker), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
