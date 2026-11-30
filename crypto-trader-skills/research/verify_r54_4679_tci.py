"""Independently reconcile the original TCI replays, dated order support and closed accounting."""

import gzip
import hashlib
import json
import math
import sys
from bisect import bisect_right
from decimal import Decimal as D
from itertools import chain
from pathlib import Path

DAY = 86_400_000
FEE = D(".0003")
CONTRACT = D(100)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def near(observed, expected, tolerance=1e-10):
    assert math.isclose(
        float(observed), float(expected), rel_tol=0, abs_tol=tolerance
    ), (observed, expected)


def ema(values, size):
    first = next(i for i, value in enumerate(values) if value is not None)
    result = [None] * (first + size - 1)
    result.append(sum(values[first : first + size]) / size)
    for value in values[first + size :]:
        result.append((value - result[-1]) * 2 / (size + 1) + result[-1])
    assert len(result) == len(values)
    return result


def signal_check(job, execution):
    ap = [(hi + lo + close) / 30 for _, _, hi, lo, close, _ in job["days"]]
    esa = ema(ap, 10)
    variation = ema(
        [
            None if base is None else abs(price - base)
            for price, base in zip(ap, esa, strict=True)
        ],
        10,
    )
    ci = [
        None if diff is None else (price - base) / (0.015 * diff)
        for price, base, diff in zip(ap, esa, variation, strict=True)
    ]
    wt1 = ema(ci, 21)
    wt2 = []
    for value in wt1:
        last = wt2[-1] if wt2 else None
        wt2.append(
            None if value is None else value if not last else (value + 3 * last) / 4
        )
    index = {row[0]: i for i, row in enumerate(job["days"])}
    cross = {}
    for timestamp, values, _, recorded in execution["decisions"]:
        i = index[timestamp]
        assert recorded == timestamp and len(values) == 2
        for value, name, expected in zip(
            values, ("wt1", "wt2"), (wt1[i - 1], wt2[i - 1]), strict=True
        ):
            assert value[:2] == [name, timestamp - DAY]
            near(value[2], expected)
        left, right = (wt1[j] - wt2[j] for j in (i - 3, i - 2))
        if (left > 0 > right) or (left < 0 < right):
            cross[timestamp] = ("up" if right > 0 else "down", left, right)
    assert len(cross) == 2 and {label for label, *_ in cross.values()} == {"up", "down"}
    states = execution["states"]
    assert [x[1] for x in states] == ["OPENSHORT", "COVERSHORT", "OPENLONG"]
    clocks = sorted(cross)
    assert cross[clocks[0]][0] == "down" and cross[clocks[1]][0] == "up"
    assert clocks[0] <= states[0][0] < clocks[0] + 2000
    assert clocks[1] <= states[1][0] < clocks[1] + 2000
    assert states[1][0] < states[2][0] < clocks[1] + 60_000
    return cross


def fills_check(job, execution):
    raw_orders = execution["orders"]
    raw_fills = {fill["id"]: fill for fill in execution["trades"]}
    cancels = {id: (when, success) for when, id, success in execution["cancels"]}
    assert len(raw_orders) == len(cancels) == 41
    assert len(raw_fills) == 3
    assert {i for i, (_, success) in cancels.items() if not success} == set(raw_fills)
    books = list(chain.from_iterable(job["books"].values()))
    assert [book[0] for book in books] == sorted(book[0] for book in books)
    book_clock = [book[0] for book in books]
    trade_clock = [tick[0] for tick in job["trades"]]
    supported = []
    for i, order in enumerate(raw_orders, 1):
        id, time, buy, limit = (order[k] for k in ("id", "posted", "buy", "limit"))
        assert id == i and order["qty"] == 1
        assert buy == (order["direction"] in ("buy", "closesell"))
        assert cancels[id][0] == time + 700
        chosen = books[bisect_right(book_clock, time) - 1]
        assert order["bookTime"] == chosen[0] and 0 <= time - chosen[0] <= 20_000
        before = job["trades"][bisect_right(trade_clock, time) - 1]
        assert order["lastTrade"] == before
        rate = before[2] // 10
        assert limit == rate + (5 if buy else -5)
        crossing = [
            [price, size]
            for price, size in chosen[2 if buy else 1]
            if (price <= limit * 10 if buy else price >= limit * 10)
        ]
        if id in raw_fills:
            witness = raw_fills[id]
            assert crossing and crossing[0][1] >= 10
            assert witness["kind"] == "taker" and witness["time"] == time
            assert witness["witness"] == [chosen[0], *crossing[0], 0]
            near(witness["price"], crossing[0][0] / 10)
            supported.append([id, time, chosen[0], *crossing[0]])
        else:
            assert not crossing
            available = sum(
                t[3]
                for t in job["trades"][
                    bisect_right(trade_clock, time) : bisect_right(
                        trade_clock, cancels[id][0]
                    )
                ]
                if (
                    t[4] == "sell" and t[2] < limit * 10
                    if buy
                    else t[4] == "buy" and t[2] > limit * 10
                )
            )
            assert available < 10
    return supported


def account(job, execution):
    fills = execution["trades"]
    assert [x["side"] for x in fills] == ["sell", "closesell", "buy"]
    short_price, cover_price, long_price = (D(str(x["price"])) for x in fills)
    fees = [CONTRACT / price * FEE for price in (short_price, cover_price, long_price)]
    for fee, trade in zip(fees, fills, strict=True):
        near(trade["fee"], fee, 1e-16)
    gross = CONTRACT * (1 / cover_price - 1 / short_price)
    near(gross, fills[1]["gross"], 1e-16)
    net = gross - fees[0] - fees[1]
    cash = D(3) + net - fees[2]
    near(cash, execution["cash"], 1e-15)
    assert execution["held"] == {
        "Type": 0,
        "ContractType": "quarter",
        "Amount": 1,
        "Price": float(long_price),
    }
    last = job["trades"][
        bisect_right([r[0] for r in job["trades"]], job["end"] - 1) - 1
    ]
    assert last == execution["terminalLast"]

    peak = balance = D(3)
    drawdown = D(0)
    protected_long = protected_short = None
    mark = (
        D(
            job["trades"][
                bisect_right([r[0] for r in job["trades"]], job["begin"]) - 1
            ][2]
        )
        / 10
    )
    first = next(i for i, tick in enumerate(job["trades"]) if tick[0] > job["begin"])
    events = [(t[0], 0, t[2]) for t in job["trades"][first:] if t[0] < job["end"]]
    events.extend((trade["time"], 1, i) for i, trade in enumerate(fills))
    for _, kind, payload in sorted(events):
        if not kind:
            mark = D(payload) / 10
        elif payload == 0:
            protected_short = short_price
            balance -= fees[0]
        elif payload == 1:
            protected_short = None
            balance += gross - fees[1]
        else:
            protected_long = long_price
            balance -= fees[2]
        current = balance
        if protected_short:
            current += CONTRACT * (1 / mark - 1 / protected_short)
        if protected_long:
            current += CONTRACT * (1 / protected_long - 1 / mark)
        assert current > D(2)
        peak = max(peak, current)
        drawdown = max(drawdown, peak - current)
    return gross, fees, net, current - D(3), drawdown


def report(root, output):
    box = root / "sandbox"
    first = (box / "first.json.gz").read_bytes()
    assert first == (box / "repeat.json.gz").read_bytes()
    receipt = read(box / "first.json.gz")
    proof, execution = receipt["proof"], receipt["result"]
    job = read(box / "4679-input.json.gz")
    assert proof["input_sha256"] == sha((box / "4679-input.json.gz").read_bytes())
    assert proof["worker_sha256"] == sha((box / "replay.cjs").read_bytes())
    assert proof["source_sha256"] == sha(job["source"].encode())
    assert job["source_document_sha256"] == sha((root / "4679.md").read_bytes())
    assert (
        'var Symbol = "quarter"' in job["source"] and "var Amount = 1" in job["source"]
    )
    assert execution["clock"] == job["end"] - 1 and execution["polling"] > 1_000_000
    assert len(execution["decisions"]) == 21
    crossed = signal_check(job, execution)
    supported = fills_check(job, execution)
    gross, fees, net, marked, mark_dd = account(job, execution)
    reference = "https://www.fmz.com/digest-topic/4622"
    image_data = {
        "config": (
            "1698052c57f1358a3ad7",
            "4cb4d997ed5b9cfb156ff6738df523260adb17da167779b303c5b185392762ae",
        ),
        "javascript": (
            "15f6249511e1f04b2516",
            "4319678dad57055305b547e3f0480403dbe03514d3a196c8a41224bd90c98656",
        ),
        "javascript2": (
            "16c3620c603e74cf09a5",
            "3f91798839f0784e2fa76bdad336244d616d15b9a4e132d66471ef6c5d7ee251",
        ),
    }
    for name, (_, image_hash) in image_data.items():
        assert sha((root / f"{name}.png").read_bytes()) == image_hash
    isolation = json.loads((box / "round3-isolation-js.json").read_bytes())
    assert isolation["privateRead"] == "ERR_ACCESS_DENIED" and isolation["network"] in (
        "EACCES",
        "EPERM",
    )
    model = {
        "id": 4679,
        "market": "OKX BTC-USD-260925 inverse quarter",
        "quote_currency": "BTC",
        "period": "2026-09-01 15:59:50–2026-09-21 16:00 UTC",
        "interval": "1d UTC+8 bars and timestamped L2/prints at execution",
        "group": "Original JavaScript / TCI delayed crossover",
        "exit": "Opposite delayed TCI crossover closes one short, then opens one long.",
        "gross": gross,
        "fees": sum(fees[:2]),
        "after_fees": net,
        "net": net,
        "execution": 0,
        "funding": 0,
        "gross_dd": -gross,
        "fee_dd": -net,
        "net_dd": -net,
        "net_dd_pct": -net / D(3),
        "gross_wins": 0,
        "fee_wins": 0,
        "net_wins": 0,
        "trades": 1,
        "unsettled": 1,
    }
    result = {
        "schema": "Original FMZ TCI on a dated BTC inverse quarterly contract",
        "coverage": [
            [
                4679,
                "Tested · original TCI on recorded BTC inverse quarter",
                "Original quarter-contract source ran on verified causal daily bars with historical L2 and signed trades supporting each modeled fill. One completed short and one long outstanding. The study is a later selected alternate to the saved 2019 span.",
            ]
        ],
        "results": [model],
        "publisher": {
            "tutorial": reference,
            "source": "https://www.fmz.com/strategy/174457",
            "archived_range": "2019-05-01 to 2019-11-12 in publisher configuration",
            "configuration": {
                "chart": "1d",
                "simulation_base": "1m",
                "collateral_btc": 3,
                "maker_rate": 0.0003,
                "taker_rate": 0.0003,
                "api_delay_ms": 200,
            },
            "images": {
                name: {"url": f"https://www.fmz.com/upload/asset/{id}.png", "sha256": h}
                for name, (id, h) in image_data.items()
            },
        },
        "scope": "Study-selected 2026 dates bracket two source crossovers on the same dated underlying and contract class. Source unchanged. Starting collateral, API latency and fees follow the author tutorial. Feed starts on July 1 local as the earliest staged complete calendar day.",
        "accounting": {
            "closed_gross_btc": gross,
            "closed_net_btc": net,
            "all_open_and_closed_fees_btc": sum(fees),
            "terminal_long_contracts": 1,
            "net_marked_btc": marked,
            "marked_drawdown_btc": mark_dd,
        },
        "order_support": {
            "submitted": 41,
            "canceled_unfilled": 38,
            "filled": supported,
            "scope_ticks": execution["polling"],
            "orders": execution["orders"],
            "executed": execution["trades"],
        },
        "signals": crossed,
        "market": {
            "documentation": "https://www.okx.com/en-us/historical-data",
            "crypto_margined_specs": "https://www.okx.com/en-us/help/expiry-futures",
            "archives": job["archive_hashes"],
            "minute_reconstructions_ticks": job["reconstructed"],
            "matching": "At 200 ms modeled delay, a marketable limit uses causally available displayed liquidity. A resting limit requires subsequent opposite signed trade volume strictly through its price before cancel. Actual counterfactual queue and network delays are unknown.",
        },
        "proof": {
            **proof,
            "stage_sha256": sha((root / "stage.py").read_bytes()),
            "source_document_sha256": job["source_document_sha256"],
            "verifier_sha256": sha(Path(__file__).read_bytes()),
            "identical_native_receipts_sha256": sha(first),
            "sandbox": isolation,
        },
    }
    output.write_bytes(
        (
            json.dumps(result, ensure_ascii=False, indent=2, default=float) + "\n"
        ).encode()
    )
    print(
        sha(output.read_bytes()),
        float(gross),
        [float(x) for x in fees],
        float(net),
        float(marked),
        float(mark_dd),
    )


if __name__ == "__main__":
    report(*map(Path, sys.argv[1:]))
