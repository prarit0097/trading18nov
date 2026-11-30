"""Independently verify native replay decisions, fills, fee ledger and depth provenance."""

import gzip
import json
import sys
from bisect import bisect_left, bisect_right
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from math import trunc
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
import verify_r45_5094_spot as spot

FEE = D(".001")
LOT = 1000
BTC = spot.BTC
DENOM = spot.DENOM
SEED = 104_000_000
MASK = (1 << 32) - 1


def sha(data):
    return sha256(data).hexdigest()


def replay_read_state(run):
    orders = {}
    pending = {}
    cash = D(10_000)
    holdings = SEED
    locked_cash = D(0)
    locked_base = 0
    actions = [
        *run["trace"],
        *(x for x in run["reads"] if x[0] in ("orders", "wallet")),
    ]
    actions.sort(key=lambda a: a[1])
    counts = Counter()
    for event, t, *fields in actions:
        counts[event] += 1
        if event == "order":
            oid, buy, price, qty, _, _ = fields
            assert oid not in orders and qty > 0
            required = D(price * qty) / DENOM * (1 + FEE)
            assert cash + D(".0000001") >= required if buy else holdings >= qty
            if buy:
                cash -= required
                locked_cash += required
            else:
                holdings -= qty
                locked_base += qty
            pending[oid] = [buy, price, qty]
            orders[oid] = fields
        elif event in ("fill", "cancel"):
            oid = fields[0]
            buy, price, qty = pending[oid]
            filled = fields[2] if event == "fill" else qty
            if event == "fill":
                assert fields[1] == buy and 0 < filled <= qty
            release = D(price * filled) / DENOM * (1 + FEE)
            if buy:
                cash += release
                locked_cash -= release
            else:
                holdings += filled
                locked_base -= filled
            if event == "fill":
                notional = D(fields[3] * filled) / DENOM
                fee = notional * FEE
                spot.close(fee, fields[-1])
                if buy:
                    cash -= notional + fee
                    holdings += filled
                else:
                    cash += notional - fee
                    holdings -= filled
            if filled == qty:
                del pending[oid]
            else:
                pending[oid][2] -= filled
        elif event == "reject":
            buy, price, qty, _, _ = fields
            value = D(price * qty) / DENOM
            assert (
                qty <= 0
                or value < 5
                or (
                    cash + D(".000000001") < value * (1 + FEE)
                    if buy
                    else holdings < qty
                )
            )
        elif event == "orders":
            assert fields == [list(pending)], (t, fields, list(pending))
        elif event == "wallet":
            spot.close(fields[0], cash)
            assert fields[1] == holdings, (t, fields[1], holdings)
        assert (
            holdings >= 0
            and locked_base >= 0
            and cash >= D("-.0000001")
            and locked_cash >= D("-.0000001")
        )
    assert (
        list(pending) == run["pending"]
        and holdings == run["inventory"]
        and locked_base == run["lockedBTC"]
    )
    spot.close(cash, run["cash"])
    spot.close(locked_cash, run["lockedCash"])
    return orders, dict(counts)


def book_context(run, books):
    reads = run["reads"]
    ticks = [i for i, x in enumerate(reads) if x[0] == "tick"]
    times = [q[1] for q in books]
    actions = [x for x in run["trace"] if x[0] in {"order", "reject"}]
    action_times = [x[1] for x in actions]
    for i, pos in enumerate(ticks):
        nxt = ticks[i + 1] if i + 1 < len(ticks) else len(reads)
        start, eof = reads[pos][1], reads[nxt][1] if nxt < len(reads) else run["end"]
        events = reads[pos + 1 : nxt]
        window = actions[
            bisect_right(action_times, start) : bisect_left(action_times, eof)
        ]
        if not events:
            assert nxt == len(reads) and not window
            continue
        kind, observed, received, ask, bid = events[0]
        assert kind == "depth" and observed - start == 200_000
        quote = books[bisect_right(times, observed) - 1]
        assert received == quote[1] and (ask, bid) == (quote[4][0], quote[4][2])
        wallet = next((e for e in events if e[0] == "wallet"), None)
        open_ids = next((e[2] for e in reversed(events) if e[0] == "orders"), [])
        assert all((x[0] in ("orders", "wallet")) for x in events[1:])
        sides = [
            [
                (p / 100, q / BTC)
                for p, q in zip(quote[4][side::4], quote[4][side + 1 :: 4])
                if p and q
            ]
            for side in (0, 2)
        ]
        yield reads[pos], sides, wallet, open_ids, window, nxt == len(reads)


def rounded(value, p=4):
    factor = 10**p
    return trunc(value * factor + (1e-8 if value >= 0 else -1e-8)) / factor


def check_actions(expected, events, final):
    if final:
        assert len(events) <= len(expected)
    else:
        assert len(events) == len(expected), (
            len(events),
            len(expected),
            events[:2],
            expected[:2],
        )
    for (side, price, qty), event in zip(expected, events):
        kind, _, *rest = event
        if kind == "order":
            rest = rest[1:]
        actual_side, _, _, p, q = rest
        assert actual_side == side
        spot.close(p, price)
        assert abs(q - qty) <= 0.000001, (expected, events, q, qty)


def decision_15(run, books):
    n = 0
    for (_, _, pos, draws, buy, sell), (
        asks,
        bids,
    ), wallet, _, events, final in book_context(run, books):
        assert pos is None and draws == 0 and buy is None and sell is None

        def pegged(side, offset, fallback):
            size = 0
            assert len(side) >= 20 or sum(q for _, q in side) > 8
            for price, amount in side[:20]:
                size += amount
                if size > 8:
                    return price + offset
            return fallback

        buy = pegged(bids, 0.01, asks[0][0])
        sell = pegged(asks, -0.01, asks[0][0])
        if sell - buy <= 1.5:
            buy -= 10
            sell += 10
        if wallet is None:
            assert final and not events
            continue
        _, _, cash, held = wallet
        amount_sell = rounded(held / BTC, 2)
        amount_buy = rounded(cash / buy - 0.1, 2)
        plan = ([(0, sell, amount_sell)] if amount_sell > 0.02 else []) + (
            [(1, buy, amount_buy)] if amount_buy > 0.02 else []
        )
        try:
            check_actions(plan, events, final)
        except AssertionError as error:
            raise AssertionError(
                (wallet, buy, sell, amount_sell, amount_buy)
            ) from error
        n += 1
    return {"independently_reconstructed_decisions": n, "source_random_draws": 0}


def decision_5763(run, books, orders):
    random = run["style"]["seed"]
    draws = 0
    n = 0

    def jitter():
        nonlocal random, draws
        random ^= (random << 13) & MASK
        random ^= random >> 17
        random ^= (random << 5) & MASK
        draws += 1
        return 0.03 * random / (1 << 32)

    amounts = run["options"][0]["amounts"]
    ticker = next(x for x in run["reads"] if x[0] == "ticker")
    ratio = (10_000 + SEED / BTC * ticker[4] / 100) / 2 / (ticker[4] / 100) / 5.8
    assert amounts == [rounded(v * ratio, 3) for v in [0.6, 1.5, 1.8, 1.9]]
    buy_offset = run["options"][0]["buy"]
    sell_offset = run["options"][0]["sell"]
    assert buy_offset == [1.5, 2.5, 4.5, 8] and sell_offset == [1, 1.8, 2.5, 4]

    def ladder(entries, size, own, fallback):
        accumulation = 0
        for i, (price, quantity) in enumerate(entries):
            if i > len(entries) - 3:
                return entries[1][0] * fallback, False
            if price == own:
                continue
            accumulation += quantity
            if accumulation > size:
                return price, True
        raise AssertionError("full recorded depth unavailable")

    for (_, _, pos, native_draws, buys, sells), (
        asks,
        bids,
    ), wallet, open_ids, events, final in book_context(run, books):
        assert pos == n and native_draws == draws
        buy_levels = []
        sell_levels = []
        for i, size in enumerate(amounts):
            prior_buy = orders[buys[i]][4] if buys[i] else 0
            prior_sell = orders[sells[i]][4] if sells[i] else 0
            buy = ladder(bids, size, prior_buy, 0.99)[0] + jitter()
            sell = ladder(asks, size, prior_sell, 1.01)[0] - jitter()
            buy_final = buy
            sell_final = sell
            step = [9, 12, 17, 25][i]
            qty = size
            while sell_final - buy <= sell_offset[i]:
                px, usable = ladder(asks, qty, prior_sell, 1.01)
                if not usable:
                    break
                sell_final = px - jitter()
                qty += step
            qty = size
            while sell - buy_final <= buy_offset[i]:
                px, usable = ladder(bids, qty, prior_buy, 0.99)
                if not usable:
                    break
                buy_final = px + jitter()
                qty += step
            buy_levels.append(rounded(buy_final, 2))
            sell_levels.append(rounded(sell_final, 2))
        if wallet is None:
            assert final and not events
            break
        _, _, cash, held = wallet
        free = held / BTC
        expected = []
        for i, size in enumerate(amounts):
            if buys[i] not in open_ids:
                qty = min(rounded(cash / buy_levels[i]), size)
                if qty >= 0.01:
                    expected.append((1, buy_levels[i], qty))
                cash -= (buy_levels[i] + 1) * qty
            if sells[i] not in open_ids and free >= 0.01:
                qty = min(free, size)
                expected.append((0, sell_levels[i], qty))
                free -= qty
        check_actions(expected, events, final)
        n += 1
    assert draws == run["draws"]
    return {
        "independently_reconstructed_decisions": n,
        "source_random_draws": draws,
        "source_position_quantities_BTC": amounts,
        "periodic_chart_updates": len(run["chart"]) // 2,
    }


def main(root, id_, output):
    id_ = int(id_)
    first = (root / f"r54-{id_}-first.json.gz").read_bytes()
    repeat = (root / f"r54-{id_}-repeat.json.gz").read_bytes()
    assert first == repeat
    receipt = json.loads(gzip.decompress(first))
    raw = (root / "round45-5094-input.json.gz").read_bytes()
    feed = json.loads(gzip.decompress(raw))
    staged = (root / "r54-native-depth-input.json").read_bytes()
    payload = json.loads(staged)
    doc = payload["strategies"][str(id_)]
    assert receipt["recorded_sha256"] == payload["tape_sha256"] == sha(raw)
    assert receipt["input_sha256"] == sha(staged) and receipt["id"] == id_
    assert receipt["worker_sha256"] == sha(
        (root / "replay_r54_native_depth.cjs").read_bytes()
    )
    assert receipt["engine_sha256"] == sha((root / "fmz-wasm-engine.cjs").read_bytes())
    assert doc["source_sha256"] == sha(doc["source"].encode())
    ids = {
        x[0]
        for run in receipt["results"]
        for r in run["trace"]
        if r[0] == "fill" and r[6] == "maker"
        for x in r[7]
    }
    selected = {t[3]: t for t in feed["tape"] if t[3] in ids}
    assert set(selected) == ids
    rows = []
    lifecycles = []
    names = {
        15: "Simple Bitcoin high-frequency trading bot (2014)",
        5763: "High-frequency harvester No. 1",
    }
    spot.INITIAL_BTC = SEED
    for run in receipt["results"]:
        assert run["style"]["base"] == SEED / BTC and run["style"]["fee"] == float(FEE)
        assert run["start"] == 1567299600000000 and run["end"] == 1567375200000000
        all_orders, counts = replay_read_state(run)
        decisions = (
            decision_15(run, feed["book"])
            if id_ == 15
            else decision_5763(run, feed["book"], all_orders)
        )
        start = bisect_right([p[1] for p in feed["book"]], run["start"]) - 1
        clipped = feed["book"][start:]
        case = {**run, "first_book_us": clipped[0][1]}
        metric, audit = spot.audit(
            case, {"book": clipped, "source_url": doc["publisher_url"]}, selected
        )
        metric.update(
            id=id_,
            name=names[id_],
            source=doc["publisher_url"],
            period="2019-09-01 01:00–22:00 UTC",
            group=f"Exact FMZ source / {run['style']['name']}"
            if id_ == 5763
            else "Exact FMZ source / seeded market-making wallet",
            interval="Recorded depth and signed prints; original cadence; 200ms modeled exchange round trip",
        )
        rows.append(metric)
        lifecycles.append({**audit, **decisions, "independent_event_checks": counts})
    official = spot.check_official(selected)
    iso = json.loads((root / "round3-isolation-js.json").read_bytes())
    assert iso["privateRead"] == "ERR_ACCESS_DENIED" and iso["network"] in (
        "EACCES",
        "EPERM",
    )
    note = (
        "2014 publication describes an earlier zero-fee CNY-era strategy and cautions that its original settings no longer apply. "
        "This alternative BTCUSDT replay measures the original code on a separate historical market only."
        if id_ == 15
        else "Original BTC-specific websocket caller, unchanged parameter vectors. No operator commands, recorded websocket-origin snapshots and two fixed host random seeds."
    )
    report = {
        "schema": "Native FMZ source and recorded alternate BTC spot market",
        "coverage": [[id_, "Tested · recorded alternate Binance BTC spot", note]],
        "results": rows,
        "source": {k: v for k, v in doc.items() if k != "source"},
        "scope": {
            "market": "Alternate 2019 Binance BTCUSDT order-book day. Source has no saved date or executable exchange lock.",
            "source_context": note,
            "wallet": "Each independent run starts with 10,000 USDT and 1.04 BTC at initial observed bid.",
            "fills": "Marketable volume consumes recorded causal depth; simulated maker requires full remaining size supported by strictly through-limit signed aggressor trades. Exact queue rank is unknown. Quote-denominated per-side modeled fee 0.10%.",
            "measurement": "FIFO sell reductions as closed rows include sales of seeded BTC against opening bid. Portfolio accounting marks residual BTC at observed bid.",
        },
        "input_downloads": feed["data"],
        "audit": lifecycles,
        "official_trade_witness": official,
        "proof": {
            **{k: v for k, v in receipt.items() if k != "results"},
            "first_and_repeat_sha256": sha(first),
            "stage_sha256": sha((root / "stage_r54_native_depth.py").read_bytes()),
            "verifier_sha256": sha(Path(__file__).read_bytes()),
            "sandbox": iso,
        },
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, default=float) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        sha(output.read_bytes()),
        [(r["trades"], r["gross"], r["net"], r["fees"], r["net_dd"]) for r in rows],
        flush=True,
    )


if __name__ == "__main__":
    main(Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]))
