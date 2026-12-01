"""Independent public print and closed cash audit for the R99 #5962 fixture."""

from argparse import ArgumentParser
import csv
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parent
ROUND_95 = ROOT.parents[1] / "round95/ai5962"
MAIN = "nonpine-round99-hummingbot-ai-livestream-5962-signed.json"
TAPE = "BTCUSDT-aggTrades-2025-03-07.zip"
FUNDING = "BTCUSDT-fundingRate-2025-03.zip"
D = Decimal
TIMES = (1741346871000, 1741349912000)
SIZE = D("0.002")


def archive_rows(path, expected_hash):
    with path.open("rb") as raw:
        assert hashlib.file_digest(raw, "sha256").hexdigest() == expected_hash
    assert path.with_suffix(".zip.CHECKSUM").read_text().split()[0] == expected_hash
    with zipfile.ZipFile(path) as archive:
        with archive.open(archive.namelist()[0]) as raw:
            yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8"))


def compare(receipt, row):
    assert receipt["agg_trade_id"] == row["agg_trade_id"]
    assert receipt["time_ms"] == int(row["transact_time"])
    assert D(receipt["price"]) == D(row["price"])
    assert D(receipt["recorded_size_btc"]) == D(row["quantity"])
    assert receipt["is_buyer_maker"] == (row["is_buyer_maker"] == "true")


def worst_drawdown(path):
    return max(max(path[:index + 1]) - balance for index, balance in enumerate(path))


def audit(report, tape_path, funding_path):
    clocks = report["issuer_source_receipts"]
    funding = [int(row["calc_time"]) for row in archive_rows(funding_path, clocks["funding_archive_sha256"])]
    windows = {
        callback: [] for callback in TIMES
    }
    for print_row in archive_rows(tape_path, clocks["signed_aggregate_sha256"]):
        printed = int(print_row["transact_time"])
        if printed > max(TIMES) + 10_000:
            break
        for callback in TIMES:
            if callback - 20_000 <= printed <= callback + 10_000:
                windows[callback].append(print_row)

    def replay(row, callback, fee, latency):
        prints = windows[callback]
        ordered = sorted(prints, key=lambda p: (int(p["transact_time"]), int(p["agg_trade_id"])))
        assert prints == ordered
        submit = callback + latency
        assert all(D(item["quantity"]) % D("0.001") == 0 for item in prints)
        assert {D("0.001"), D("0.002")} <= {D(item["quantity"]) for item in prints}
        sells = [item for item in prints if item["is_buyer_maker"] == "true"]
        buys = [item for item in prints if item["is_buyer_maker"] == "false"]
        prior_sell = [item for item in sells if int(item["transact_time"]) < submit][-1]
        prior_buy = [item for item in buys if int(item["transact_time"]) < submit][-1]
        mid = (D(prior_sell["price"]) + D(prior_buy["price"])) / 2
        inferred = D(200) / mid
        assert inferred // D("0.001") * D("0.001") == SIZE
        assert D(50) / mid < D("0.001")
        opened = next(item for item in sells if int(item["transact_time"]) > submit and D(item["quantity"]) >= SIZE)
        assert D(opened["price"]) * SIZE >= 100
        opened_at = int(opened["transact_time"])
        decision = (opened_at // 1000 + 1) * 1000
        trigger = [item for item in buys if int(item["transact_time"]) < decision][-1]
        mark = D(trigger["price"])
        gross_at_mark = (D(opened["price"]) - mark) * SIZE
        open_fee = D(opened["price"]) * SIZE * fee
        stop_pct = (gross_at_mark - open_fee) / (D(opened["price"]) * SIZE)
        assert stop_pct < -(D("0.03") * D(str(row["native_target_pct_input"])))
        closed = next(item for item in buys if int(item["transact_time"]) > decision and D(item["quantity"]) >= SIZE)
        assert D(closed["price"]) * SIZE >= 100
        closed_at = int(closed["transact_time"])
        assert not any(opened_at <= tick <= closed_at for tick in funding)
        gross = (D(opened["price"]) - D(closed["price"])) * SIZE
        close_fee = D(closed["price"]) * SIZE * fee
        net = gross - open_fee - close_fee
        if fee == D("0.0005") and latency == 1000:
            assert row["submit_clock_ms"] == submit
            assert row["executor_stop_decision_ms"] == decision
            assert row["observed_open_duration_ms"] == closed_at - opened_at
            assert row["close_reason"] == "STOP_LOSS"
            assert D(row["model_entry_midpoint"]) == mid
            assert D(row["source_unrounded_quantity"]) == inferred
            assert D(row["base_size"]) == SIZE
            assert D(row["model_unsettled_amount_btc"]) == 0
            assert row["actual_funding_boundary_between_modelled_fills"] is False
            for name, receipt in [
                ("sizing_preceding_sell", prior_sell),
                ("sizing_preceding_buy", prior_buy),
                ("market_entry", opened),
                ("prior_ask_proxy", trigger),
                ("market_exit", closed),
            ]:
                compare(row[name], receipt)
            assert abs(D(row["pre_exit_net_pnl_percent_fraction"]) - stop_pct) < D("1e-25")
            for key, amount in [("model_gross", gross), ("model_open_fee", open_fee), ("model_close_fee", close_fee), ("model_net", net)]:
                assert D(row[key]) == amount
        return gross, open_fee + close_fee, net, [opened["agg_trade_id"], closed["agg_trade_id"]]

    ledger = report["execution_ledger"]
    assert tuple(row["callback_ms"] for row in ledger) == TIMES
    receipts = [replay(row, row["callback_ms"], D("0.0005"), 1000) for row in ledger]
    gross = [D(400), 400 + receipts[0][0], 400 + receipts[0][0] + receipts[1][0]]
    net = [D(400), 400 + receipts[0][2], 400 + receipts[0][2] + receipts[1][2]]
    assert list(map(D, report["gross_closed_equity"])) == gross
    assert list(map(D, report["net_closed_equity"])) == net
    assert gross[-1] == D("400.0046")
    assert net[-1] == D("399.64814730")
    stats, = report["results"]
    expected = {
        "gross": gross[-1] - 400,
        "after_fees": net[-1] - 400,
        "fees": sum(record[1] for record in receipts),
        "funding": 0,
        "net": net[-1] - 400,
        "gross_dd": worst_drawdown(gross),
        "fee_dd": worst_drawdown(net),
        "net_dd": worst_drawdown(net),
        "net_dd_pct": worst_drawdown(net) / 400,
        "gross_wins": sum(record[0] > 0 for record in receipts),
        "fee_wins": sum(record[2] > 0 for record in receipts),
        "net_wins": sum(record[2] > 0 for record in receipts),
        "trades": len(receipts),
        "unsettled": 0,
    }
    assert all(stats[key] == value for key, value in expected.items())
    for key, fee, latency in (
        ("native_fee_fallback_4bp", D("0.0004"), 1000),
        ("zero_second_submit_control", D("0.0005"), 0),
        ("two_second_submit_control", D("0.0005"), 2000),
    ):
        control = [replay(row, row["callback_ms"], fee, latency) for row in ledger]
        ref = report["independent_sensitivities"][key]
        assert ref["model_entry_exit_aggregate_ids"] == [record[3] for record in control]
        assert ref["closed_positions"] == len(control)
        for index, field in enumerate(("summed_model_gross", "model_fee_sum", "summed_model_net")):
            assert D(ref[field]) == sum(record[index] for record in control)
    print("PASS two completed shorts, ten raw receipt links, funding, three sensitivities and all closed P&L metrics.")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--report", type=Path, default=ROOT / MAIN)
    parser.add_argument("--tape", type=Path, default=ROUND_95 / TAPE)
    parser.add_argument("--funding", type=Path, default=ROOT / FUNDING)
    paths = parser.parse_args()
    audit(json.loads(paths.report.read_bytes(), parse_float=D), paths.tape, paths.funding)
