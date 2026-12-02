"""Reconcile the modeled May cycle and generate its scoped workbook row."""

import argparse
import csv
from datetime import datetime
from decimal import Decimal as D
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile


def ms(instant):
    return round(datetime.fromisoformat(instant).timestamp() * 1000)


def reconcile(row, mark_archive):
    qty, buy, sell = (D(row[name]) for name in ("size_btc", "entry_price_usdt", "take_price_usdt"))
    start, entry, armed, refreshed, exit_, cancel = (ms(row[name]) for name in (
        "activation_utc", "entry_model_fill_utc", "first_protection_utc", "held_refresh_utc",
        "exit_model_fill_utc", "sibling_cancel_utc"))
    assert start < entry < armed < refreshed < exit_ < cancel
    assert D(row["lowest_market_trade_while_stop_active"]) > D(row["stop_unrounded"])
    for side, when, price, field in (("true", entry, buy, "entry_full_trade_through"),
                                     ("false", exit_, sell, "exit_full_trade_through")):
        prints = row[field]["signed_until_size"]
        assert prints and all(p["is_buyer_maker"].lower() == side for p in prints)
        assert all(D(p["price"]) < price if side == "true" else D(p["price"]) > price for p in prints)
        assert int(prints[-1]["transact_time"]) == when
        assert sum(D(p["quantity"]) for p in prints) >= qty > sum(D(p["quantity"]) for p in prints[:-1])

    seed = D(row["start_equity_usdt"])
    commission = D(row["maker_each_side"])
    fee_buy, fee_sell = qty * buy * commission, qty * sell * commission
    # The margin convention comes from the saved FMZ venue report. It remains a model input.
    assert qty * buy / 10 + fee_buy < seed
    gross = qty * (sell - buy)
    fees = fee_buy + fee_sell
    funding = {ms(r["UTC"]): -qty * D(r["rate"]) * D(r["mark_open"]) for r in row["funding_events"]}
    assert len(funding) == 6 and all(entry < t < exit_ for t in funding)
    assert (gross, fees, sum(funding.values())) == tuple(D(row[k]) for k in (
        "gross_usdt", "total_fees_usdt", "funding_cashflow_usdt"))
    after_fees = gross - fees
    net = after_fees + sum(funding.values())
    assert net == D(row["net_usdt"]) and after_fees == D(row["after_fees_usdt"])
    assert row["closed_lots"] == 1 and D(row["end_inventory_btc"]) == 0

    with mark_archive.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == row["artifact_sha256"][mark_archive.name]
    with ZipFile(mark_archive) as archive, archive.open(archive.namelist()[0]) as stream:
        minute_marks = {int(r["open_time"]) + 59_999: D(r["close"])
                        for r in csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8"))}
    timestamps = {t for t in minute_marks if entry < t < exit_} | funding.keys() | {entry, exit_}
    total_funding, mark = D(0), buy
    peaks = [seed] * 3
    drawdowns = [D(0)] * 3
    net_dd_pct = D(0)
    for t in sorted(timestamps):
        mark = minute_marks.get(t, mark)
        total_funding += funding.get(t, D(0))
        value = gross if t == exit_ else qty * (mark - buy)
        cost = fees if t == exit_ else fee_buy
        for i, equity in enumerate((seed + value, seed + value - cost, seed + value - cost + total_funding)):
            peaks[i] = max(peaks[i], equity)
            drawdowns[i] = max(drawdowns[i], peaks[i] - equity)
            if i == 2:
                net_dd_pct = max(net_dd_pct, (peaks[i] - equity) / peaks[i])
    assert drawdowns[2] == D(row["sampled_marked_drawdown_usdt"])

    result = {"id": 4650, "period": "2023-05-01 to 2023-05-04 UTC", "group": "Pine v4 / author rule model",
              "market": "Binance USD-M BTCUSDT perpetual", "quote_currency": "USDT",
              "exit": "Full-size passive take-profit after signed trade-through", "trades": 1, "unsettled": 0,
              "gross_wins": int(gross > 0), "fee_wins": int(after_fees > 0), "net_wins": int(net > 0),
              "gross": float(gross), "fees": float(fees), "after_fees": float(after_fees),
              "execution": 0.0, "funding": float(total_funding), "net": float(net),
              "gross_dd": float(max(-gross, D(0))), "fee_dd": float(max(-after_fees, D(0))),
              "net_dd": float(max(-net, D(0))), "net_dd_pct": float(max(-net, D(0)) / seed),
              "realized_gross": float(gross), "realized_after_fees": float(after_fees),
              "realized_net": float(net), "archive_interval": "1h, 1m and signed events", "interval": "1d", "pine_source_version": 4,
              "order_family": "Resting limit and protective stop", "repairs": "Author-host zero-size exit behavior modeled"}
    sampled = dict(zip(("gross_usdt", "after_fees_usdt", "net_usdt"), map(float, drawdowns), strict=True))
    return result, len(timestamps), seed, sampled | {"net_peak_fraction": float(net_dd_pct)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cycle", type=Path)
    parser.add_argument("marks", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    cycle_bytes = args.cycle.read_bytes()
    result, samples, seed, sampled_drawdown = reconcile(json.loads(cycle_bytes), args.marks)
    evidence = {
        "coverage": [[4650, "Tested · One BTC author-rule maker cycle",
                      f"The May 2023 model verifies one BTC maker cycle with signed trade-through on both limits and modeled funding. Closed drawdown was zero. Sampled marked net drawdown was {sampled_drawdown['net_usdt']:,.2f} USDT ({sampled_drawdown['net_peak_fraction']:.2%}). The saved FMZ run and ETH remain separate scopes."]],
        "results": [result],
        "source_cycle_sha256": hashlib.sha256(cycle_bytes).hexdigest(),
        "closed_drawdown_usdt": 0,
        "sampled_marked_drawdown": sampled_drawdown,
        "marked_samples": samples,
        "modeled_margin_rate": 0.1,
        "starting_equity_usdt": float(seed),
        "scope": "Counterfactual offline fills at limit prices. Standard maker fee and minute-opening settlement marks. Original hosted FMZ execution and an ETH test were outside this scored window.",
    }
    args.output.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
