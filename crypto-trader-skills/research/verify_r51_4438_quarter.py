import gzip
import hashlib
import json
import statistics
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path

ZERO = D(0)
TICK = D(".1")
CAPITAL = D(".1")
FEE = D(".0005")
FACE = 100
ROOT = Path(sys.argv[1])
MARKET = Path(sys.argv[2])
OUT = Path(sys.argv[3])
SRC = "https://www.fmz.com/strategy/52801"
sha = lambda b: hashlib.sha256(b).hexdigest()
raw = (ROOT / "r51-4438-quarter-input.json.gz").read_bytes()
digest = sha(raw)
x = json.loads(gzip.decompress(raw))
data = {r[0]: r for r in x["data"]}
raw_a, raw_b = [
    (ROOT / f"r51-4438-quarter-{v}.json").read_bytes() for v in ("first", "repeat")
]
a, b = [json.loads(r, parse_float=D) for r in (raw_a, raw_b)]
assert {k: v for k, v in a.items() if k != "requests"} == {
    k: v for k, v in b.items() if k != "requests"
}
assert (
    a["raw_input_sha256"] == digest
    and a["begin_ms"] == x["begin"]
    and a["scope_cutoff"] == a["target_end_ms"] == x["end"]
    and not a["source_errors"]
)
assert a["binding"] == [
    {
        "InstrumentID": "BTC-USD-260925",
        "LotTick": TICK,
        "PriceTick": TICK,
        "VolumeMultiple": 100,
    }
]
assert not a["positions"] and not a["resting"] and len(a["bars"]) == 83
zone = timezone(timedelta(hours=8))
closes = [ZERO] * 40
highs = [ZERO] * 40
thresholds = [ZERO] * 40
ledger = []
submitted = list(zip(a["attempts"], a["orders"], strict=True))
total_fee = ZERO
stop = None
internal_position = 0
entry = None
peak = ZERO
crossed = 0
armed = 0
current_bar_at = None
for when, kind, item in sorted(
    [(v[0], 0, v) for v in a["bars"]] + [(v[0][0], 1, v) for v in submitted],
    key=lambda r: r[:2],
):
    if kind == 0:
        stamp, bar_start, op, hi, lo, cl, index, pos, upper, stop_count = item
        local = datetime.fromisoformat(bar_start).replace(tzinfo=zone)
        start = int(local.timestamp() * 1000)
        assert (
            x["begin"] <= start < stamp < x["end"]
            and stamp % 3600000 == 0
            and start % 3600000 == 0
        )
        assert index <= 83 and lo <= min(op, cl) <= max(op, cl) <= hi
        if current_bar_at:
            assert stamp - current_bar_at == 21600000
        current_bar_at = stamp
        closes = closes[1:] + [cl]
        highs = highs[1:] + [hi]
        window = closes[-20:]
        recomputed = statistics.mean(window) + D("1.3") * statistics.pstdev(window)
        assert abs(recomputed - upper) < D(".000001"), (index, recomputed, upper)
        thresholds = thresholds[1:] + [recomputed]
        assert pos == internal_position
        stop = None
        if index >= 40:
            if not pos and any(h > u for h, u in zip(highs[-10:], thresholds[-10:])):
                peak = hi
                stop = ("buy", max(highs[-10:]))
                armed += 1
            elif pos:
                peak = max(peak, hi)
                stop = ("closebuy", peak * D(".98"))
                armed += 1
        assert stop_count == armed
    else:
        intent, filled = item
        stamp, side, limit, qty, oid, tick = intent
        assert (
            stop
            and stop[0] == side
            and qty == 1
            and oid == filled["Id"]
            and filled["Status"] == 1
            and filled["DealAmount"] == 1
        )
        sign = 1 if side == "buy" else -1
        price = filled["AvgPrice"]
        assert filled["Type"] == int(sign < 0) and filled["Offset"] == int(
            side != "buy"
        )
        assert stamp <= filled["Time"] <= stamp + 200 and sign * (price - limit) <= TICK
        shown = D(tick["Last"])
        guard = D(tick["High"]) * D("1.03") if sign > 0 else D(tick["Low"]) * D(".97")
        assert abs(guard - limit) < D(".0000001") and sign * (shown - stop[1]) >= 0
        bar = data[filled["Time"] // 60000 * 60000]
        assert bar[5] >= 10 and D(bar[3]) / 10 - TICK <= price <= D(bar[2]) / 10 + TICK
        fee = FACE * FEE / price
        total_fee += fee
        crossed += 1
        if sign > 0:
            assert not internal_position and entry is None
            internal_position = 1
            entry = (stamp, price, fee)
        else:
            assert internal_position and entry is not None
            gross = FACE * (1 / entry[1] - 1 / price)
            fees = entry[2] + fee
            ledger.append(
                {
                    "entry_ms": entry[0],
                    "exit_ms": stamp,
                    "entry": str(entry[1]),
                    "exit": str(price),
                    "gross": gross,
                    "fees": fees,
                    "net": gross - fees,
                }
            )
            entry = None
            internal_position = 0
        stop = None
assert armed == 40 and crossed == 6 and len(ledger) == 3 and internal_position == 0
assert abs(a["account"]["Stocks"] - CAPITAL - sum(v["net"] for v in ledger)) < D(
    "1e-12"
)
assert total_fee == sum(v["fees"] for v in ledger)


def stats(k):
    e = top = CAPITAL
    draw = pct = ZERO
    for v in ledger:
        e += v[k]
        top = max(top, e)
        draw = max(draw, top - e)
        pct = max(pct, (top - e) / top)
    return sum(v[k] for v in ledger), draw, pct, sum(v[k] > 0 for v in ledger)


gross, gdraw, _, gw = stats("gross")
net, ndraw, npct, nw = stats("net")
fee = sum(v["fees"] for v in ledger)
result = {
    "id": 4438,
    "group": "Authored Bollinger breaker / dated quarterly BTC",
    "market": "OKX BTC-USD-260925 inverse futures",
    "period": "2026-09-02 16:00 to 2026-09-23 16:00 UTC",
    "exit": "Source breakout stop entry and six-hour trailing exit",
    "interval": "1m simulated ticks, authored six-hour aggregation",
    "source": SRC,
    "trades": len(ledger),
    "unsettled": 0,
    "gross_wins": gw,
    "fee_wins": nw,
    "net_wins": nw,
    "gross": float(gross),
    "fees": float(fee),
    "after_fees": float(net),
    "execution": 0,
    "net": float(net),
    "funding": 0,
    "gross_dd": float(gdraw),
    "fee_dd": float(ndraw),
    "net_dd": float(ndraw),
    "net_dd_pct": float(npct),
    "currency": "BTC",
    "starting_equity": float(CAPITAL),
}
proof = {}
for module in ("1", "2"):
    index = MARKET / f"index-{module}.json"
    data_index = json.loads(index.read_bytes())["data"][0]["details"][0][
        "groupDetails"
    ][0]
    kind = "trades" if module == "1" else "candlesticks"
    proof[kind] = {
        "url": data_index["url"],
        "catalog_response_sha256": sha(index.read_bytes()),
        "archive_sha256": x["proof"]["archive_hashes"][kind],
    }
output = {
    "coverage": [
        [
            4438,
            "Tested · migrated original BTC Bollinger breakout",
            "Three native round trips on a named OKX inverse quarterly contract after the full 40-bar warm-up. The original BTC settings and local stops are preserved through documented compatibility and settlement checks.",
        ]
    ],
    "results": [result],
    "replay": {
        "input_sha256": digest,
        "first_sha256": sha(raw_a),
        "repeat_sha256": sha(raw_b),
        "raw_source_sha256": x["raw_source_sha256"],
        "worker_source_sha256": sha(
            (ROOT / "r51_4438_quarter.py").read_bytes().replace(b"\r\n", b"\n")
        ),
        "native_sha256": a["native_engine"],
        "independent_execution_vars_equal_except_feed_cache": True,
        "libraries": a["libraries"],
        "bar_count": len(a["bars"]),
        "stop_armed": armed,
        "filled_orders": crossed,
        "native_polls": a["counters"]["polls"],
        "completed_wallet_BTC": str(a["account"]["Stocks"]),
    },
    "market_proof": x["proof"] | {"sources": proof},
    "order_round_trips": ledger,
    "scope": {
        "original": "Author published original BTC Bollinger breaker and lets users select quarter. The original source takes 40 completed strategy aggregates to warm and uses six-hour BTC settings independent of the form minute_use value. No author dates or funding balance are recorded.",
        "selected": "Research selected the September 25 BTC/USD quarter, 0.1 BTC initial wallet, 10x, 21 UTC days before expiry, 1m matching base, local UTC+8 aggregation, 0.02%/0.05% modeled maker/taker fee. No expiry settlement or funding is reached.",
        "compatibility": "Python 2 exception/print syntax and snapshot dictionary iteration migrated to Python 3. Native BTC_USD pair is presented as BTC for the legacy per-symbol settings lookup. Isolated FMZ simulated bid and ask quotes determine the fills, and every fill is checked against the positive-volume actual minute with one venue tick tolerance. Historical exchange queue was not replayed.",
    },
    "references": [
        SRC,
        "https://www.okx.com/en-us/help/expiry-futures",
        "https://www.okx.com/en-us/help/okx-to-adjust-the-minimum-order-quantities-of-perpetuals-and-expiries",
        "https://www.okx.com/docs-v5/en/#public-data-rest-api-get-historical-market-data",
    ],
}
OUT.write_text(
    json.dumps(output, ensure_ascii=False, indent=2, default=str) + "\n",
    encoding="utf-8",
    newline="\n",
)
print(result)
