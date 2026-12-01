from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import UTC, datetime
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path


US = 1_000_000
MILLI = 1_000
MILLI_COIN = D("0.001")
TICK = D("0.10")
EPOCH_DAY = {"sep":"2026-09-01","oct":"2026-10-01","nov":"2026-11-01"}


def usd(raw):
    return D(str(raw))


def current_rows(path):
    with gzip.open(path, "rt", encoding="ascii") as f:
        yield from csv.DictReader(f)


class Reader:
    def __init__(self, path):
        self.events = current_rows(path)
        self.next = next(self.events, None)
        self.current = None

    def at(self, timestamp):
        while self.next and int(self.next["local_timestamp"]) <= timestamp:
            self.current = self.next
            self.next = next(self.events, None)
        assert self.current is not None
        return self.current


def usd_mid(book):
    return (usd(book["bid_price"]) + usd(book["ask_price"])) / 2


def verify_one(folder, round66, key):
    report = json.loads((folder / f"{key}-source-settlement.json").read_bytes())
    t0 = int(datetime.fromisoformat(EPOCH_DAY[key]).replace(tzinfo=UTC).timestamp())
    feeds = {}
    for k, info in report["archive_files"].items():
        name = info["filename"]
        path = round66 / name.removeprefix("nov-") if key == "nov" else folder / name
        assert sha256(path.read_bytes()).hexdigest() == info["sha256"]
        feeds[k] = Reader(path)
    fundpath = folder / f"{key}-funding-BTCUSDT.json"
    assert sha256(fundpath.read_bytes()).hexdigest() == report["funding_source"]["sha256"]
    rates = sorted(json.loads(fundpath.read_bytes()), key=lambda r: r["fundingTime"])
    actual_fills = iter(report["observed_modelled_hedge_fills"])
    actual_funding = iter(report["funding_payments"])
    idx, failures, liquid = 0, 0, D("-1")
    anchor = None
    sold, fees, rates_net, peak, drawdown = D(0), D(0), D(0), D(0), D(0)
    scope_tick = 0
    margin_remaining = D(100000)
    weighted_basis = D(95)
    assert report["mode"] == "value"

    def funding(at):
        nonlocal idx, rates_net, margin_remaining
        while idx < len(rates) and rates[idx]["fundingTime"]*MILLI <= at:
            data = rates[idx]
            idx += 1
            stamp = data["fundingTime"]
            if stamp < (t0+60)*MILLI:
                continue
            assert stamp < (t0+86400)*MILLI
            r = usd(data["fundingRate"])
            m = usd(data["markPrice"])
            credit = (-1-liquid) * m * r
            margin_remaining -= liquid * m * r
            record = next(actual_funding)
            assert usd(record["increment_since_seed_credit_quote"]) == credit
            assert usd(record["full_fixture_credit_quote"]) == -liquid * m * r
            rates_net += credit

    for tick in range(t0+60, t0+86400, 60):
        scope_tick += 1
        ts = tick*US
        books = {x:r.at(ts) for x,r in feeds.items()}
        funding(ts)
        mark_book = books["binance_perpetual"]
        future = usd_mid(mark_book)
        net_mids = usd_mid(books["kucoin"]) + usd_mid(books["binance"])/2 + liquid * future
        lots = int(abs(net_mids) / future / MILLI_COIN)
        if lots:
            q = lots*MILLI_COIN
            buy = net_mids < 0
            lim = int(future*(D("1.02") if buy else D(".98")) / TICK)*TICK
            ts += 100_000
            funding(ts)
            offer = usd(mark_book["ask_price"])
            allowed_margin = margin_remaining + liquid*(offer-weighted_basis) - abs(liquid)*offer/25
            mark_book = feeds["binance_perpetual"].at(ts)
            p = usd(mark_book["ask_price"] if buy else mark_book["bid_price"])
            ample = usd(mark_book["ask_amount"] if buy else mark_book["bid_amount"])
            fee = q * p * D(".0005")
            required = q*p/25+fee
            if ample < q or (lim < p if buy else lim > p) or q*lim < 50 or allowed_margin < required:
                assert report["failed_acceptance"] is not None
                failures += 1
                break
            shape = next(actual_fills)
            assert shape["fill_time_us"] == ts
            assert shape["side"] == ("BUY" if buy else "SELL")
            assert usd(shape["quantity"]) == q
            assert usd(shape["limit"]) == lim
            assert usd(shape["execution_bbo"]) == p and usd(shape["visible_capacity"]) == ample
            assert usd(shape["pre_fill_quantity"]) == liquid
            assert int(mark_book["timestamp"]) <= int(mark_book["local_timestamp"]) <= ts
            assert usd(shape["fee_quote"]) == fee
            sold += (-1 if buy else 1)*q*p
            fees += fee
            margin_remaining -= fee
            if buy:
                margin_remaining += (weighted_basis-p)*q
                liquid += q
            else:
                weighted_basis = (abs(liquid)*weighted_basis+q*p) / (abs(liquid)+q)
                liquid -= q
            assert usd(shape["post_fill_quantity"]) == liquid
            if anchor is None:
                anchor = liquid
            elif liquid == anchor:
                assert report["stop_reason"] == "first_source_generated_return_to_anchor"
                break
        net_at_offer = sold + (liquid+1)*usd(mark_book["ask_price"]) - fees + rates_net
        peak = max(peak, net_at_offer)
        drawdown = max(drawdown, peak-net_at_offer)
    assert next(actual_fills, None) is None and next(actual_funding, None) is None
    assert scope_tick == report["processed_minute_ticks"]
    assert liquid == usd(report["terminal_signed_qty"])
    assert bool(failures) is bool(report["failed_acceptance"])
    listed = report["unscored_increment_since_seed"]
    gross = sold + (liquid+1)*usd(mark_book["ask_price"])
    assert usd(listed["gross_marked_usdt"]) == gross
    assert usd(listed["trade_fees_main_regular_usdt"]) == fees
    assert usd(listed["signed_funding_usdt"]) == rates_net
    assert usd(listed["net_marked_usdt"]) == gross - fees + rates_net
    if report["stop_reason"] != "first_source_generated_return_to_anchor":
        assert usd(listed["max_1min_ask_mark_drawdown_usdt"]) == drawdown
    return scope_tick


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    a.add_argument("--round66", type=Path, required=True)
    a.add_argument("--scenario", choices=list(EPOCH_DAY))
    cli = a.parse_args()
    total = 0
    for k in [cli.scenario] if cli.scenario else list(EPOCH_DAY):
        count = verify_one(cli.folder, cli.round66, k)
        print(k, "independent chronological Decimal comparison verified", count, "minutes", flush=True)
        total += count
    print("Independently verified", total, "decision minutes, every admitted BBO fill and settled funding payment.", flush=True)
