from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
SLUG = "nonpine-round71-curve-gauge-6184"
WEI = 10**18
STABLE = 10**6

def load(path):
    return json.loads(path.read_bytes())

def check_close(actual, expected, tolerance=Fraction(1, 10**8)):
    assert abs(Fraction(str(actual)) - expected) < tolerance, (actual, float(expected))

def value_of_residual(fills, remaining, prefer_largest_unit_price):
    proceeds = Fraction(0)
    fills = sorted(fills, key=lambda x: Fraction(x["net_stable_atoms"], x["crv_sold_wei"]),
                   reverse=prefer_largest_unit_price)
    for fill in fills:
        taken = min(remaining, fill["crv_sold_wei"])
        proceeds += Fraction(taken * fill["net_stable_atoms"], fill["crv_sold_wei"] * STABLE)
        remaining -= taken
    assert remaining == 0
    return proceeds

def check(report, wb):
    assert wb["coverage"] == report["coverage"]
    assert wb["results"] == report["results"]
    row, = report["results"]
    bound = report["principal"]
    fills = bound["witnesses"]
    assert len(fills) == len({f["tx"] for f in fills}) == 10
    assert all(f["net_stable_atoms"] > 0 and f["crv_sold_wei"] > 0 for f in fills)
    total_raw = sum(f["crv_sold_wei"] for f in fills)
    called = bound["locked_and_redeemed_crv"] * WEI
    excess = total_raw - called
    assert 0 < excess
    usd = Fraction(sum(f["net_stable_atoms"] for f in fills), STABLE)
    maximum_excess = value_of_residual(fills, excess, True)
    minimum_excess = value_of_residual(fills, excess, False)
    cash_min, cash_max = usd - maximum_excess, usd - minimum_excess
    assert cash_max > cash_min > 0
    check_close(bound["liquidation_cash_lower_allocation_usd"], cash_min)
    check_close(bound["liquidation_cash_upper_allocation_usd"], cash_max)
    check_close(bound["liquidation_pro_rata_blend_usd"], usd * Fraction(called, total_raw))

    votes = report["vote_actions"]
    positive = [v["gauge"] for v in votes if v.get("basis_points") == 10_000]
    actual = [v["basis_points"] for v in votes if v["outcome"] == "success"]
    assert len(positive) == len(set(positive)) == 4
    assert actual == [10_000, 0, 10_000, 0, 10_000, 0, 10_000]
    assert sum(v["outcome"] == "reverted" for v in votes) == 3
    assert len(report["classic_claims"]) == 3
    for tx in report["classic_claims"]:
        assert tx["raw_credit"] > 0 and tx["raw_protocol_fee"] > 0
    rd = report["eligible_cash_reward_credits"]
    stable_cash = Fraction(rd["same_escrow_fee_redemption_usdt"]) + Fraction(rd["classic_ldo_sale_usdc"])
    weth_mark = []
    for record in rd["WETH_marks"]:
        oracle = record["mark"]
        assert 0 <= oracle["timestamp"] - oracle["round"][3] < 72_000
        chainlink_price = Fraction(oracle["round"][1], 10**8)
        assert chainlink_price == Fraction(oracle["usd"])
        weth_mark.append(Fraction(record["weth"]) * chainlink_price)
    weth_credit = sum(weth_mark)
    check_close(rd["known_marked_weth_reward_USD"], weth_credit)

    fee = report["fees"]
    fees_paid = Fraction(0)
    txs = {}
    for linked in fee["witnesses"]:
        assert linked["transaction_hash"] not in txs
        txs[linked["transaction_hash"]] = linked
        wei = linked["gas_used"] * linked["gas_price_wei"]
        assert wei == linked["gas_wei"]
        fees_paid += Fraction(wei * linked["eth_usd_round"][1], WEI * 10**8)
    assert len(txs) == fee["owner_side_execution_gas_receipts"] == 32
    assert all(v["tx"] in txs for v in votes)
    check_close(fee["owner_side_execution_gas_USD"], fees_paid)

    basis = Fraction(bound["entry_cost_usdc"] + bound["entry_cost_usdt"])
    gross_cash = cash_min - basis + stable_cash
    economic = gross_cash + weth_credit - fees_paid
    assert basis == 800_000
    for name, expected in (
        ("gross", gross_cash + weth_credit), ("fees", fees_paid),
        ("after_fees", economic), ("net", economic), ("realized_net", gross_cash - fees_paid),
        ("realized_gross", gross_cash), ("net_dd_pct", max(0, -economic) / basis),
    ):
        check_close(row[name], expected)
    assert row["trades"] == row["net_wins"] == 1 and row["funding"] == row["execution"] == 0

if __name__ == "__main__":
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    report_path, workbook_path = [directory / f"{SLUG}{tag}.json" for tag in ("", "-workbook")]
    assert all(b"\r\n" not in path.read_bytes() for path in (report_path, workbook_path))
    report, wb = load(report_path), load(workbook_path)
    assert wb["source_report"]["sha256"] == sha256(report_path.read_bytes()).hexdigest()
    check(report, wb)
    print("Verified ten receipt fills, exact liquidation bounds, four gauge allocations, actual fee costs, and separately marked WETH reward proceeds.")
