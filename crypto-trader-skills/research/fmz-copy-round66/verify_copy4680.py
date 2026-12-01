"""Independently reconcile both native copy-bot receipts from the archived books."""

import bisect
import gzip
import json
from collections import defaultdict, deque
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
D = Decimal
FACE, FEE, BALANCE = D(100), D("0.0005"), D("0.1")
BUY_TYPES = {"buy", "closesell"}
LONG_TYPES = {"buy", "closebuy"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def equivalent(expected, actual):
    assert abs(expected - D(str(actual))) < D("1e-14"), (expected, actual)


def replay_clock(run, strategy):
    orders = iter(run["orders"] + ([run["rejected"]] if run["rejected"] else []))
    draws = iter(run["draws"])
    positions = [[0, 0] for _ in range(3)]
    now = staged["start"]
    gap = 6 * 3600 * 1_000_000
    sleep = 5_000_000 if strategy == "4680" else 500_000
    advance = native["settings"]["DELAY"]
    random = run["seed"]

    def verify_order(account, direction, size):
        nonlocal now
        received = next(orders)
        assert (received["index"], received["direction"], received["qty"]) == (
            account, direction, size
        )
        assert received["submitted"] == now and received["at"] == now + advance
        now = received["at"]
        if "fee" not in received:
            return False
        idx = int(direction not in LONG_TYPES)
        modifier = 1 if direction in ("buy", "sell") else -1
        positions[account][idx] += modifier * size
        return True

    while now < run["now"]:
        change = None
        if (now // 1_000 * 1_000) % gap > 11 * gap // 12:
            now += 600_000_000
            if now >= staged["end"]:
                break
            at, x = next(draws)
            assert now == at
            random = (1664525 * random + 1013904223) & 0xFFFFFFFF
            assert x == random / 2**32
            long_size, short_size = positions[0]
            if x > .7:
                change = ("buy", max(1, int(x * 10)))
            elif x < .2:
                change = ("sell", max(1, int(x * 10)))
            elif .2 <= x <= .5 and long_size > 4:
                change = ("closebuy", long_size)
            elif short_size > 4:
                change = ("closesell", short_size // 2)
            if change and not verify_order(0, *change):
                break
        now += sleep
        if now >= staged["end"]:
            break
        if change:
            if strategy == "5463":
                assert run["status"] == "ReferenceError: followRatio is not defined"
                break
            for account in (1, 2):
                if not verify_order(account, *change):
                    break
    assert next(orders, None) is None and next(draws, None) is None
    assert run["positions"] == positions


def reconcile(run, program, timestamps, trade_times):
    # Rebuild execution capacity and FIFO inverse cost basis from the raw staged quote inputs.
    lots = defaultdict(deque)
    consumed = defaultdict(int)
    closed = []
    wallet = [BALANCE] * 3
    for order in run["orders"] + ([run["rejected"]] if run["rejected"] else []):
        account = order["index"]
        side = order["direction"]
        buying = side in BUY_TYPES
        long = side in LONG_TYPES
        tail = bisect.bisect_right(timestamps, order["at"]) - 1
        quote = program["quotes"][tail]
        assert order["quote"] == quote and quote[0] <= order["at"]
        assert quote[buying * 2 + 3] == order["price"]
        capacity = quote[buying * 2 + 4]
        key = (tail, buying)
        assert order["taken"] == consumed[key]
        size = order["qty"]
        age = max(order["at"] - quote[1], order["at"] - quote[2])
        conflicting = False
        if 250_000 < age <= run["maxAge"]:
            if not trade_times:
                raise AssertionError("Missing corroborating trade tape")
            start = bisect.bisect_left(trade_times, quote[1])
            end = bisect.bisect_right(trade_times, order["at"])
            conflicting = any(
                buy is buying and (price >= order["price"] if buying else price <= order["price"])
                for _, buy, price, _ in program["prints"][start:end]
            )
        admissible = consumed[key] + size <= capacity and age <= run["maxAge"] and not conflicting
        assert admissible == ("fee" in order)
        if not admissible:
            continue
        price = D(str(order["price"]))
        cost = FACE * FEE * size / price
        equivalent(cost, order["fee"])
        consumed[key] += size
        wallet[account] -= cost
        queue = lots[account, long]
        if side in ("buy", "sell"):
            queue.append([size, price, cost])
            continue
        left, gross, fees = size, D(0), cost
        while left > 0:
            q, basis, paid = queue.popleft()
            fill = min(q, left)
            pay = paid * fill / q
            gross += (1 if long else -1) * fill * FACE * (1 / basis - 1 / price)
            fees += pay
            if fill < q:
                queue.appendleft([q - fill, basis, paid - pay])
            left -= fill
        wallet[account] += gross
        closed.append({"index": account, "at": order["at"], "qty": size,
                       "gross": gross, "fees": fees, "net": gross - fees})
    for a, b in zip(closed, run["closed"], strict=True):
        assert all(a[x] == b[x] for x in ("index", "at", "qty"))
        for key in ("gross", "fees", "net"):
            equivalent(a[key], b[key])
    for w, b in zip(wallet, run["cash"], strict=True):
        equivalent(w, b)
    mark = program["quotes"][bisect.bisect_right(timestamps, run["now"]) - 1]
    mid = (D(str(mark[3])) + D(str(mark[5]))) / 2
    for i in range(3):
        mark_equity = wallet[i]
        for j, long in enumerate((True, False)):
            queue = lots[i, long]
            assert sum(n for n, p, f in queue) == run["positions"][i][j]
            mark_equity += sum((1 if long else -1) * n * FACE * (1 / p - 1 / mid) for n, p, f in queue)
        equivalent(mark_equity, run["marked"][i])
    return closed


def drawdown(closed, key):
    cumulative = peak = decline = D(0)
    for item in closed:
        cumulative += item[key]
        peak = max(peak, cumulative)
        decline = max(decline, peak - cumulative)
    return float(decline)


def workbook_row(run, closed):
    # One follower account per seed, so identical positions on two accounts are not counted twice.
    follower = [x for x in closed if x["index"] == 1]
    gross = sum(x["gross"] for x in follower)
    fees = sum(x["fees"] for x in follower)
    net = gross - fees
    dd = drawdown(follower, "net")
    return {
        "id": 4680, "group": f"FMZ reference seed {run['seed']} / {run['maxAge'] // 1000} ms book",
        "period": "2021-04-01 05:25–07:50 UTC", "market": "OKEx BTC-USD-210625",
        "currency": "BTC", "exit": "Follower copies reference position reductions",
        "interval": "5 s polling, 25 ms modeled execution", "archive_interval": "L2 snapshots",
        "order_family": "Market copy orders", "trades": len(follower),
        "unsettled": sum(n > 0 for n in run["positions"][1]),
        "gross_wins": sum(x["gross"] > 0 for x in follower),
        "fee_wins": sum(x["net"] > 0 for x in follower),
        "net_wins": sum(x["net"] > 0 for x in follower),
        "gross": float(gross), "fees": float(fees), "after_fees": float(net), "net": float(net),
        "execution": 0, "funding": 0, "gross_dd": drawdown(follower, "gross"),
        "fee_dd": dd, "net_dd": dd, "net_dd_pct": dd / float(BALANCE),
        "realized_gross": float(gross), "realized_after_fees": run["cash"][1] - float(BALANCE),
        "realized_net": run["cash"][1] - float(BALANCE),
    }


stage_file = ROOT / "input-copy.json.gz"
first, repeat = ROOT / "first-copy.json", ROOT / "repeat-copy.json"
assert digest(first) == digest(repeat)
staged = json.loads(gzip.decompress(stage_file.read_bytes()))
native = json.loads(first.read_bytes())
assert native["input_sha256"] == digest(stage_file)
results = []
for strategy, runs in native["cases"].items():
    program = staged["programs"][strategy]
    timestamp = [q[0] for q in program["quotes"]]
    trade_times = [t[0] for t in program["prints"]]
    for run in runs:
        replay_clock(run, strategy)
        closed = reconcile(run, program, timestamp, trade_times)
        if strategy == "4680" and run["status"] == "finished":
            results.append(workbook_row(run, closed))
        print(strategy, run["seed"], run["maxAge"], run["status"], len(closed), flush=True)
assert any(x["trades"] > 0 for x in results)
old, new = native["cases"]["4680"], native["cases"]["5463"]
assert all(all(o["index"] == 0 for o in r["orders"]) and not r["closed"] for r in new)
assert any(r["status"] == "ReferenceError: followRatio is not defined" for r in new)
doc = {
    "coverage": [
        [4680, "Tested · authored synthetic-reference BTC copy harness", (
            "The unchanged strategy's virtual mode generates seeded reference-account changes. Recorded quarterly futures books supported complete "
            "market-order scenarios and follower closes. This measures the copier and its authored test harness on BTC, with no private leader history."
        )],
        [5463, "Excluded · published follow-ratio variable undefined", (
            "The pinned JS and publisher declare followRatios, while both nonzero follower branches read the undefined singular followRatio. "
            "Publisher parameters do not supply it. Native BTC inverse swap runs stop after reference entries, before any follower order. "
            "Choosing an index or fallback would alter the published strategy."
        )],
    ],
    "results": results,
    "scope": {
        "data": "April 1, 2021 05:25–07:50 UTC inside the publisher's backtest dates. Spot and ETH were not used. The virtual mode binds the BTC/USD backtest venue and leaves the live reference-currency override disabled.",
        "model": "Three distinct paper accounts begin flat with 0.1 BTC each at 1x. Orders consume the last archived best quote visible by both timestamps. The strict cap is 250 ms. A separate post-hoc 500 ms sensitivity rejects older quotes when an intervening recorded signed trade touches or passes the relevant quote on the execution side. Identical snapshots share capacity. Each request incurs 25 ms modeled latency and 5 bp modeled taker fees on a USD 100 inverse contract. All unsettled inventory is retained at cutoff. Quarterly runs end before 08:00 UTC daily settlement. Swap diagnostics ended before the next funding clock.",
        "randomness": "Eight deterministic seeds drive the source's own virtual reference generator. The variants share the same dated quarter market and are not eight independent markets. Workbook rows score follower account 1 and a close request is one outcome. The two followers are tracked separately in the trace.",
        "limits": "Depth-incomplete scenarios have no performance rows. The source has no independent alpha rule. The historical scope tests only the copier with its authored simulated leader.",
    },
    "archive": {i: {k: p[k] for k in ("market", "source", "defaults", "market_sources")}
                for i, p in staged["programs"].items()},
    "technical_references": [
        "https://www.fmz.com/bbs-topic/6821",
        "https://www.fmz.com/syntax-guide/fun/futures/exchange.setcontracttype",
        "https://www.okx.com/en-us/help/expiry-futures-pnl-calculation-rules",
        "https://www.okx.com/en-us/help/launch-of-futures-contract-daily-settlement-and-adjustments-of-perpetual-swap-settlement-and-funding-time",
    ],
    "verification": {"first_sha256": digest(first), "repeat_sha256": digest(repeat),
                     "staging_sha256": digest(stage_file), "engine": "Node vm with offline host",
                     "accounting": "Independent Decimal FIFO ledger, causal quotes and source timer/RNG verification"},
    "cases": native["cases"],
}
(ROOT / "fmz-native-round66-copy-orders-4680-5463.json").write_text(
    json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
    encoding="utf-8", newline="\n",
)
