"""Verify and publish only the fully closed, explicitly modeled KuCoin basket."""

import argparse
from collections import defaultdict
import csv
from decimal import Decimal as D, getcontext
import gzip
from hashlib import md5, sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

getcontext().prec = 50
DAY = "2024-09-01"
A, B = "XBTUSDM", "XBTMU24"
PRIMARY_HASH = "82db008d07017ab7dce0ee0291f1edd69bb373fd863d8df66f7ca8141e345322"
VENUE_NAME = {A: "BTCUSDM", B: B}
SIDE_SIGN = {"buy": D(1), "sell": D(-1)}
STARTING_BTC = D("0.001")
MINUTE_US = 60_000_000


def official_rows(directory, name):
    raw = (directory / name).read_bytes()
    known, expected_name = (directory / (name + ".CHECKSUM")).read_text("ascii").split()
    assert name == expected_name and md5(raw).hexdigest() == known
    with ZipFile(BytesIO(raw)) as archive:
        assert archive.testzip() is None
        content, = archive.namelist()
        rows = list(csv.DictReader(archive.read(content).decode("utf-8-sig").splitlines()))
    return rows, {"sha256": sha256(raw).hexdigest(), "published_md5": known}


def verify_archived_quotes(data, symbol, all_paths):
    paths = []
    for variant in all_paths:
        order_by_id = {n["id"]: n for n in variant["orders"]}
        paths.extend((order_by_id[f["id"]], f, variant["path"]) for f in variant["fills"] if f["symbol"] == symbol)
    final_fill_us = max(fill["fill_us"] for _, fill, _ in paths)
    quotes_path = data / f"{DAY}-{symbol}-quotes.csv.gz"
    with gzip.open(quotes_path, "rt", encoding="ascii", newline="") as stream:
        before_arrival = {}
        first_crossing = {}
        previous_received = -1
        records = csv.DictReader(stream)
        for row in records:
            received = int(row["local_timestamp"])
            assert row["symbol"] == symbol and row["exchange"] == "kucoin-futures"
            assert int(row["timestamp"]) <= received and previous_received <= received
            previous_received = received
            for order, fill, variant in paths:
                key = (variant, order["id"])
                side = "ask" if order["side"] == "buy" else "bid"
                if received < order["arrival_us"]:
                    before_arrival[key] = row
                rest_after = max(order["arrival_us"], order["rest_after_us"] or 0)
                if fill["role"] == "maker" and rest_after < received <= fill["fill_us"] and key not in first_crossing:
                    price = D(row[f"{side}_price"])
                    limit = D(order["limit"])
                    if (price < limit if side == "ask" else price > limit) and D(row[f"{side}_amount"]) >= 1:
                        first_crossing[key] = row
            if received > final_fill_us:
                break
    for order, fill, variant in paths:
        key = (variant, order["id"])
        assert before_arrival[key] == order["arrived_quote"]
        if fill["role"] == "maker":
            assert first_crossing[key] == fill["quote"]
        else:
            assert before_arrival[key] == fill["quote"]
    return {"quote_archive": quotes_path.name, "sha256": sha256(quotes_path.read_bytes()).hexdigest(),
            "fill_quote_receipts_independently_matched": len(paths)}


def equity(path, marks, funding_rows):
    fills, orders = path["fills"], path["orders"]
    assert path["stop"] == "positions_and_orders_flat"
    assert path["unresolved_order_ids"] == [] and path["remaining_lots"] == {A: 0, B: 0}
    assert len(fills) == len(orders) == 4 and [o["id"] for o in orders] == [1, 2, 3, 4]
    assert [f["id"] for f in fills] == [1, 2, 3, 4]
    assert all(o["remaining"] == 0 and not o["prior_same_side_open_ids"] for o in orders)
    fees = defaultdict(D)
    gross = defaultdict(D)
    positions = {A: None, B: None}
    funding = D(0)
    funding_times = {int(r["time"]) * 1000: D(r["fundingRate"]) for r in funding_rows}
    assert len(funding_times) == 3
    fill_by_time = {f["fill_us"]: (order, f) for order, f in zip(orders, fills, strict=True)}
    assert len(fill_by_time) == 4
    start_us = fills[0]["fill_us"] // MINUTE_US * MINUTE_US
    end_us = path["flat_checks"][-1]["poll_ms"] * 1000
    assert start_us < end_us and not path["flat_checks"][-1]["unresolved_order_ids"]
    samples = []
    events = []
    minute_grid = set(range(start_us, end_us + 1, MINUTE_US))
    for time in sorted(minute_grid | fill_by_time.keys() | (funding_times.keys() & minute_grid)):
        if time in fill_by_time:
            order, f = fill_by_time[time]
            assert (order["symbol"], order["side"], order["qty"]) == (f["symbol"], f["side"], f["qty"])
            assert time >= order["arrival_us"] and f["qty"] == 1
            quote = f["quote"]
            assert time >= int(quote["local_timestamp"]) >= int(quote["timestamp"])
            symbol, side, price = f["symbol"], f["side"], D(f["price"])
            assert price % D("0.1") == 0 and D(order["limit"]) % D("0.1") == 0
            contra = "ask" if side == "buy" else "bid"
            caption = D(quote[f"{contra}_price"])
            assert D(quote[f"{contra}_amount"]) >= f["qty"]
            rate = D("0.0002") if f["role"] == "maker" else D("0.0006")
            if f["role"] == "maker":
                assert price == D(order["limit"]) and time == int(quote["local_timestamp"]) > order["arrival_us"]
                assert caption < price if side == "buy" else caption > price
            else:
                assert price == caption and 0 < time - int(quote["local_timestamp"]) <= 5_000_000
                assert price <= D(order["limit"]) if side == "buy" else price >= D(order["limit"])
            cost = rate / price
            assert abs(cost - D(f["fee_btc"])) < D("1e-42")
            fees[symbol] += cost
            own = positions[symbol]
            if own is None:
                positions[symbol] = (SIDE_SIGN[side], price)
            else:
                sign, basis = own
                assert sign != SIDE_SIGN[side]
                gross[symbol] += sign * (price - basis) / (basis * price)
                positions[symbol] = None
            assert f["position_lots_after"] == (positions[symbol][0] if positions[symbol] else 0)
            events.append({"time_us": time, "symbol": symbol, "realized_gross_btc": str(gross[symbol]),
                           "cumulative_fees_btc": str(fees[symbol])})
        if time in funding_times and positions[A] is not None:
            sign, _ = positions[A]
            funding -= sign * funding_times[time] / marks[A][time]
        if time in minute_grid:
            unrealized = D(0)
            notional = D(0)
            for symbol, position in positions.items():
                if position is not None:
                    sign, basis = position
                    tick = marks[symbol][time]
                    notional += 1 / tick
                    unrealized += sign * (tick - basis) / (basis * tick)
            marked_equity = STARTING_BTC + sum(gross.values()) - sum(fees.values()) + funding + unrealized
            samples.append((time, marked_equity, notional))
    assert positions == {A: None, B: None}
    gross_total, fee_total = sum(gross.values()), sum(fees.values())
    net = gross_total - fee_total + funding
    primary = path["conditional_pnl"]
    for computed, reported in ((gross_total, "gross_btc"), (fee_total, "fee_btc"), (funding, "funding_btc"), (net, "net_btc")):
        assert abs(computed - D(primary[reported])) < D("1e-42"), (computed, reported, primary[reported])
    assert min(eq - notional for _, eq, notional in samples) > 0
    high = STARTING_BTC
    marked_dd = D(0)
    for _, marked, _ in samples:
        high = max(high, marked)
        marked_dd = max(marked_dd, high - marked)
    assert abs(samples[-1][1] - STARTING_BTC - net) < D("1e-48")
    return {"gross_btc": gross_total, "fee_btc": fee_total, "funding_btc": funding, "net_btc": net,
            "closed_trade_drawdown_btc": max(-net, D(0)),
            "marked_sample_drawdown_btc": marked_dd, "marked_samples": len(samples),
            "minimum_marked_equity_btc": min(eq for _, eq, _ in samples),
            "minimum_equity_less_1x_marked_notional_btc": min(eq - n for _, eq, n in samples),
            "cash_events": events}


def result(name, numbers):
    g, f, d, n = (numbers[k] for k in ("gross_btc", "fee_btc", "funding_btc", "net_btc"))
    after = g-f
    dd = numbers["closed_trade_drawdown_btc"]
    return {"id": 5767, "group": "FMZ / KuCoin inverse BTC calendar",
            "period": "2024-09-01 UTC / one normalized basket", "market": "KuCoin XBTUSDM + XBTMU24 (BTC)",
            "exit": name, "interval": "60s poll / 100 ms + 25 ms order delivery",
            "archive_interval": "Signed prints, book quotes and 1m marks",
            "order_family": "Two-leg GTC limits", "currency": "BTC",
            "trades": 1, "unsettled": 0, "gross_wins": int(g>0), "fee_wins": int(after>0), "net_wins": int(n>0),
            "gross": float(g), "fees": float(f), "after_fees": float(after), "execution": 0.0,
            "net": float(n), "funding": float(d), "gross_dd": float(max(-g,D(0))),
            "fee_dd": float(max(-after,D(0))), "net_dd": float(dd), "net_dd_pct": float(dd/STARTING_BTC),
            "realized_gross": float(g), "realized_after_fees": float(after), "realized_net": float(n),
            "repairs": "Published mean with one lot and explicit GTC quote-cross assumption"}


def main(args):
    raw = args.packet.read_bytes()
    assert sha256(raw).hexdigest() == PRIMARY_HASH
    packet = json.loads(raw)
    assert packet["strategy_id"] == 5767 and packet["results"] == []
    primary, sensitivity = packet["conditional_paths"]
    assert primary["path"] == "first_quote_visibility" and sensitivity["path"] == "later_opening_evidence_boundary"
    quote_proofs = {symbol: verify_archived_quotes(args.data, symbol, (primary,sensitivity)) for symbol in (A,B)}
    marks, mark_proofs = {}, {}
    for symbol in (A,B):
        name = f"{VENUE_NAME[symbol]}-1m-{DAY}.zip"
        rows, mark_proofs[symbol] = official_rows(args.data, name)
        marks[symbol] = {int(r["time"]) * 1000:D(r["open"]) for r in rows}
        assert len(marks[symbol]) == 1440 and all(p > 0 for p in marks[symbol].values())
        mark_proofs[symbol]["market_archive"] = name
    funding_name = f"BTCUSDM-fundingRates-{DAY}.zip"
    rates, funding_proof = official_rows(args.data, funding_name)
    assert funding_proof["sha256"] == packet["funding_source_archive"]["sha256"]
    assert mark_proofs[A]["sha256"] == packet["funding_source_archive"]["mark_1m_sha256"]
    raw_values = [equity(x, marks, rates) for x in (primary,sensitivity)]
    assert raw_values[0]["funding_btc"] == 0 and raw_values[1]["funding_btc"] < 0
    r = {
        "id":5767,
        "coverage":[[5767,"Tested · one normalized BTC basket in an explicit KuCoin GTC model",
                     "Unchanged source closes a one-lot inverse BTC basket on dated quotes with every order accounted for. One primary modeled observation enters the workbook. The alternate path is a sensitivity. The original operator account, actual fills, collateral and settlement are unverified."]],
        "results":[result("First crossing quote model", raw_values[0])],
        "scope": "Offline event-based backtest on one fixed historical BTC calendar basket under an explicitly acknowledged paper GTC model. The second path is a timing sensitivity on the same data and stays in the evidence only. Venue spread is included in modeled fill prices. No extra slippage surcharge. Monetary results use unrounded inverse-contract arithmetic and the documented maker and taker fee rates. Drawdown in the workbook compounds closed baskets; there is only one per path.",
        "cohort_context": "Round 99 fixed ten dates, seven with apparent open/close signals. Its 28 immediate-fill replays did not close. This follow-up conditions on a resting GTC model and applies only to the documented September 1 paths. It provides no performance claim for the other dates, the short-spread branch, ETH or the author's 2020 deployment.",
        "supplementary_marked_equity": {"starting_btc": str(STARTING_BTC),
            "scope":"Illustrative funding and unrealized P&L at official one-minute mark opens. Drawdown between these observations and the original margin ledger remain unknown.",
            "primary": raw_values[0], "sensitivity": raw_values[1]},
        "evidence": {"replay_sha256": PRIMARY_HASH, "quotes": quote_proofs, "marks": mark_proofs,
                     "funding_archive": funding_proof | {"name": funding_name}},
        "sources": packet["sources"],
    }
    args.output.write_text(json.dumps(r,ensure_ascii=False,default=str,indent=2)+"\n",encoding="utf-8",newline="\n")
    print("Verified two paths, four orders each, exact quote receipts, native lot/tick, funding, fees and sampled equity.")
    print(raw_values)


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("packet",type=Path)
    p.add_argument("data",type=Path)
    p.add_argument("output",type=Path)
    main(p.parse_args())
