from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from decimal import Decimal as D
from datetime import UTC, datetime
import gzip
from hashlib import sha256
import json
import logging
from pathlib import Path

import verify_hedge5994 as native


REPORT = "nonpine-round83-hummingbot-hedge-5994-funded-witness.json"
DAYS = {"sep": "2026-09-01", "oct": "2026-10-01", "nov": "2026-11-01"}
MARKETS = {
    "kucoin": ("kucoin", "kucoin", "BTC-USDT"),
    "binance": ("binance-spot", "binance", "BTCUSDT"),
    "binance_perpetual": ("binance-futures", "binance-futures", "BTCUSDT"),
}
US = 1_000_000
QTY = D(".001")
TICK = D(".10")
NOTIONAL = D("50")
PRIMARY_FEE = D(".0005")
SOURCE_FEE = D(".0004")
FIAT = D("100000")
LEVERAGE = D("25")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def utc(micros):
    seconds, micros = divmod(micros, US)
    return datetime.fromtimestamp(seconds, UTC).replace(microsecond=micros).isoformat()


@dataclass
class Quote:
    exchange_time: int
    local: int
    bid: D
    ask: D
    bid_size: D
    ask_size: D

    @property
    def mid(self):
        return (self.bid + self.ask) / 2


def stream(path, venue, symbol):
    last = 0
    with gzip.open(path, "rt", encoding="ascii", newline="") as data:
        for r in csv.DictReader(data):
            assert r["exchange"] == venue and r["symbol"] == symbol
            at, known = int(r["timestamp"]), int(r["local_timestamp"])
            assert at <= known and last <= known
            last = known
            b, a, bz, az = [D(r[k]) for k in ("bid_price", "ask_price", "bid_amount", "ask_amount")]
            assert 0 < b <= a and min(bz, az) > 0
            yield Quote(at, known, b, a, bz, az)


def query_fee_and_funding(folder, key, time):
    p = folder / f"{key}-funding-BTCUSDT.json"
    raw = json.loads(p.read_bytes())
    assert all(row["symbol"] == "BTCUSDT" for row in raw)
    selected = [r for r in raw if time <= r["fundingTime"] * 1000 < time + 86400 * US]
    assert {r["fundingTime"] // 1000 for r in selected} == {time // US,
        time // US + 8 * 3600, time // US + 16 * 3600}
    start = time // 1000
    return sorted(selected, key=lambda r: r["fundingTime"]), {
        "sha256": digest(p),
        "url": f"https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&startTime={start}&endTime={start+86400000}&limit=10"
    }


def replay(folder, root66, selector, mode):
    env, _, _ = native.runtime(folder)
    base = native.test_fixture(env)
    runtime = native.from_fixture(env, base, mode == "value", real_names=True)
    market = base.markets["binance_perpetual"]
    market.tick, market.step = TICK, QTY
    pair = native.PAIR
    assert runtime._hedge_ratio == D(1) and runtime._slippage == D(".02")
    assert runtime._hedge_interval == 60 and runtime._position_mode.name == "ONEWAY"
    previous = market.account_positions[pair]
    assert previous.amount == D("-1") and previous.entry_price == D("95")
    assert market.get_balance("USDT") == FIAT
    assert base.markets["kucoin"].get_balance("BTC") == D(1)
    assert base.markets["binance"].get_balance("BTC") == D(".5")
    name = DAYS[selector]
    start = int(datetime.fromisoformat(name).replace(tzinfo=UTC).timestamp())
    start_us = start * US
    funded, funding_source = query_fee_and_funding(folder, selector, start_us)
    market_manifest = {}
    feeds = {}
    for m, (stem, venue, symbol) in MARKETS.items():
        basename = f"{stem}-quotes.csv.gz"
        path = (root66 / basename) if selector == "nov" else folder / f"{selector}-{basename}"
        path_sha = digest(path)
        if selector == "nov":
            assert path_sha == native.MARKET[m][3]
        market_manifest[m] = {
            "filename": f"{selector}-{basename}", "sha256": path_sha,
            "url": f"https://datasets.tardis.dev/v1/{venue}/quotes/{name.replace('-','/')}/{symbol}.csv.gz"
        }
        feeds[m] = stream(path, venue, symbol)
    ahead = {m: next(feed) for m, feed in feeds.items()}
    observed, ages = {}, {}
    funding_index = 0
    d_balance, whole_balance = D(0), FIAT
    transfer, gross_fees, venue4fees, delta_funding = D(0), D(0), D(0), D(0)
    fills, funding_cash = [], []
    signed = D(-1)
    avg = D(95)
    minimum_margin_excess = None
    peak, drawdown = D(0), D(0)
    anchor = None
    blocked = None
    stop_reason = "end_of_market_day_open_seed_or_increment"
    runtime.start(None, start)
    terminal = None
    ticks = 0

    def refresh(m, ts):
        while ahead[m] and ahead[m].local <= ts:
            observed[m] = ahead[m]
            ahead[m] = next(feeds[m], None)
        at = observed[m]
        ages[m] = max(ages.get(m, 0), ts-at.local)
        assert 0 <= ts-at.local < 30 * US
        return at

    def settle(ts):
        nonlocal funding_index, d_balance, whole_balance, delta_funding
        while funding_index < len(funded) and funded[funding_index]["fundingTime"] * 1_000 <= ts:
            f = funded[funding_index]
            t = f["fundingTime"] * 1000
            rate, mark = D(f["fundingRate"]), D(f["markPrice"])
            funding_index += 1
            if t < start_us + 60 * US or t >= start_us + 86400 * US:
                continue
            if fills:
                assert t - fills[-1]["fill_time_us"] > 15 * US
            amount = -signed * rate * mark
            increment = -(signed + 1) * rate * mark
            d_balance += increment
            whole_balance += amount
            delta_funding += increment
            funding_cash.append({"utc": utc(t), "signed_base_qty": str(signed), "mark": str(mark),
               "rate": str(rate), "full_fixture_credit_quote": str(amount), "increment_since_seed_credit_quote": str(increment)})

    for t in range(start + 60, start + 86_400, 60):
        ticks += 1
        t_us = t * US
        settle(t_us)
        q = {m: refresh(m, t_us) for m in MARKETS}
        for m in MARKETS:
            base.markets[m].mid = q[m].mid
        strategy_ts = t
        runtime.current_timestamp = strategy_ts
        runtime.intent.clear()
        runtime.tick(strategy_ts)
        assert len(runtime.intent) <= 1
        terminal = q["binance_perpetual"]
        mark = terminal.ask
        margin = abs(signed) * mark / LEVERAGE
        free = whole_balance + signed * (mark-avg) - margin
        minimum_margin_excess = free if minimum_margin_excess is None else min(free, minimum_margin_excess)
        assert free > 0
        cut = t_us
        if runtime.intent:
            [(buy, chosen_pair, amount, kw)] = runtime.intent
            assert chosen_pair.market is market and chosen_pair.trading_pair == pair
            assert kw["order_type"].name == "LIMIT" and kw["position_action"].name == "OPEN"
            lmt = market.quantize_order_price(pair, kw["price"])
            amount = market.quantize_order_amount(pair, amount)
            cut = t_us + 100_000
            settle(cut)
            terminal = refresh("binance_perpetual", cut)
            price = terminal.ask if buy else terminal.bid
            size_at_quote = terminal.ask_size if buy else terminal.bid_size
            marketable = price <= lmt if buy else price >= lmt
            principal = amount * price
            cost = principal * PRIMARY_FEE
            if (size_at_quote < amount or not marketable or amount < QTY or lmt * amount < NOTIONAL
                    or free < principal / LEVERAGE + cost):
                blocked = {"time": utc(cut), "amount": str(amount), "price": str(price),
                           "limit": str(lmt), "capacity": str(size_at_quote), "free": str(free)}
                stop_reason = "unsupported_acceptance_capacity_or_required_margin"
                break
            assert not funded or all(abs(cut - r["fundingTime"] * 1000) > 15 * US for r in funded)
            new_position = signed + amount if buy else signed - amount
            assert new_position < 0
            if buy:
                whole_balance += (avg - price) * amount
            else:
                avg = (abs(signed) * avg + principal) / abs(new_position)
            whole_balance -= cost
            d_balance += -principal if buy else principal
            d_balance -= cost
            transfer += -principal if buy else principal
            gross_fees += cost
            venue4fees += principal * SOURCE_FEE
            fills.append({
                "decision": utc(t_us), "fill_time_us": cut, "arrival": utc(cut),
                "quote_receipt": utc(terminal.local), "quote_origin": utc(terminal.exchange_time),
                "side": "BUY" if buy else "SELL", "quantity": str(amount), "limit": str(lmt),
                "execution_bbo": str(price), "visible_capacity": str(size_at_quote),
                "fee_quote": str(cost), "pre_fill_quantity": str(signed), "post_fill_quantity": str(new_position),
                "reference_mids": {m: str(h.mid) for m, h in q.items()}, "mode": mode,
            })
            signed = new_position
            market._account_positions[pair] = env["Position"](
                pair, env["PositionSide"].BOTH, D(0), avg, signed, LEVERAGE,
            )
            if anchor is None:
                anchor = signed
            elif signed == anchor:
                stop_reason = "first_source_generated_return_to_anchor"
        mark_net = d_balance + (signed+1) * terminal.ask
        peak = max(peak, mark_net)
        drawdown = max(drawdown, peak-mark_net)
        if stop_reason == "first_source_generated_return_to_anchor":
            break

    assert terminal is not None
    bid_ask_mark = terminal.ask
    gross = transfer + (signed+1) * bid_ask_mark
    assert d_balance == transfer - gross_fees + delta_funding
    assert not any(row["arrival"] < row["quote_receipt"] for row in fills)
    return {
        "mode": mode, "date": name, "stop_reason": stop_reason, "processed_minute_ticks": ticks,
        "age_bounds_us": ages, "archive_files": market_manifest, "funding_source": funding_source,
        "funding_payments": funding_cash, "observed_modelled_hedge_fills": fills, "failed_acceptance": blocked,
        "starting_fixture_signed_qty": "-1", "first_admitted_anchor_qty": str(anchor) if anchor is not None else None,
        "terminal_signed_qty": str(signed), "terminal_mark_ask": str(bid_ask_mark),
        "minimum_model_margin_excess_quote": str(minimum_margin_excess),
        "unscored_increment_since_seed": {"scope": "Incremental futures wallet against the already held -1 BTC; spot inventory remains external.",
            "gross_marked_usdt": str(gross), "trade_fees_main_regular_usdt": str(gross_fees),
            "trade_fees_hummingbot_estimator_usdt": str(venue4fees),
            "signed_funding_usdt": str(delta_funding), "net_marked_usdt": str(gross-gross_fees+delta_funding),
            "estimated_net_marked_at_old_fee_usdt": str(gross-venue4fees+delta_funding),
            "max_1min_ask_mark_drawdown_usdt": str(drawdown)},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    ap.add_argument("--round66", type=Path, required=True)
    ap.add_argument("--scenario", choices=list(DAYS))
    args = ap.parse_args()
    logging.disable(logging.CRITICAL)
    for k in [args.scenario] if args.scenario else list(DAYS):
        r = replay(args.folder, args.round66, k, "value")
        outfile = args.folder / f"{k}-source-settlement.json"
        outfile.write_text(json.dumps(r, sort_keys=True, indent=2)+"\n", encoding="utf8", newline="\n")
        print(k, r["stop_reason"], [(x["arrival"], x["side"],x["quantity"]) for x in r["observed_modelled_hedge_fills"]],
              r["unscored_increment_since_seed"], flush=True)


if __name__ == "__main__":
    main()
