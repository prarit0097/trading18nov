from datetime import datetime
from decimal import Decimal, localcontext
from hashlib import sha256
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
BASE = "nonpine-round70-notional-arb-points-6182"
TOLERANCE = Decimal("1e-16")
WEI = 10**18


def load(path):
    return json.loads(path.read_bytes())


def units(raw):
    return Decimal(raw) / WEI


def near(actual, expected):
    assert abs(Decimal(str(actual)) - expected) < TOLERANCE, (actual, expected)


def verify_position(case, row, protocol):
    positions = case["position"]
    wallet = positions[0]["wallet"]
    assert all(pos["wallet"] == wallet for pos in positions)
    assert positions[0]["account_state"][0][:3] == [0, 0, 0]
    assert positions[-1]["account_state"][1][:3] == [0, 0, 0]
    assert all(left["account_state"][1] == right["account_state"][0]
               for left, right in zip(positions, positions[1:]))
    for pos in positions:
        receipt = pos["receipt"]
        expected_gas = int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)
        assert expected_gas == pos["gas_wei"]
        assert receipt["status"] == "0x1"
        assert pos["native_wei"][1] - pos["native_wei"][0] + expected_gas == pos["eth_wallet_before_gas_wei"]

    deposit = units(positions[0]["paths"]["actual_equity"]["value_wei"])
    before_debt = units(positions[0]["pool_amount_wei"]) - deposit
    gas = units(sum(pos["gas_wei"] for pos in positions))
    pool_change = units(sum(pos["pool_amount_wei"] for pos in positions[1:]) - positions[0]["pool_amount_wei"])
    financing = units(sum(pos["repaid_debt_wei"] for pos in positions[1:])) - before_debt
    actual = units(sum(pos["eth_wallet_before_gas_wei"] for pos in positions)) - gas
    assert actual == pool_change - financing - gas

    claim = case["reward_log"]
    assert "0x" + claim["topics"][1][-40:] == protocol["confirmed_funding_address"]
    assert "0x" + claim["topics"][2][-40:] == wallet
    credit = units(int(claim["data"], 16))
    assert credit == Decimal(case["allocated_and_credited_arb"])
    assert case["transfer_before_and_after_balances_arb_raw"][1] - case["transfer_before_and_after_balances_arb_raw"][0] == int(claim["data"], 16)
    assert case["airdrop_receiver_gas_wei"] == 0
    assert abs(Decimal(case["airdrop_batch_gross_arb"]) - Decimal(case["published_season_budget_arb"])) < Decimal("1e-8")

    points = case["points_source_row"]
    assert points["account"] == wallet and points["token"] == protocol["point_token_id"]
    assert Decimal(points[case["season"]]) >= 500
    assert sum(Decimal(points[k]) > 0 for k in ("season_one", "season_two", "season_three")) == 1

    timestamp = int(datetime.fromisoformat(case["point_settlement_utc"]).timestamp())
    for price in case["oracle_evidence"].values():
        round_data = price["round"]
        assert round_data[0] == round_data[4]
        assert 0 < timestamp - round_data[3] == price["updated_seconds_before_payment"] < 300
        assert Decimal(round_data[1]) / 10**8 == Decimal(price["price"])
    prices = case["oracle_evidence"]
    reward = credit * Decimal(prices["arb_usd"]["price"]) / Decimal(prices["eth_usd"]["price"])
    near(row["gross"], pool_change + reward)
    near(row["fees"], gas)
    near(row["funding"], -financing)
    near(row["after_fees"], pool_change + reward - gas)
    near(row["net"], actual + reward)
    near(row["realized_net"], actual)
    near(row["net_dd"], -actual)
    near(row["net_dd_pct"], -actual / deposit)
    assert row["net_wins"] == int(actual + reward > 0)
    return points


def main():
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT
    paths = [directory / f"{BASE}{part}.json" for part in ("", "-workbook")]
    assert all(b"\r\n" not in p.read_bytes() for p in paths)
    report, workbook = (load(p) for p in paths)
    assert workbook["source_report"]["sha256"] == sha256(paths[0].read_bytes()).hexdigest()
    assert workbook["coverage"] == report["coverage"]
    assert workbook["results"] == report["results"]
    assert len(report["positions"]) == len(report["results"]) == 2
    with localcontext() as ctx:
        ctx.prec = 55
        datasets = [verify_position(case, row, report["protocol"]) for case, row in zip(report["positions"], report["results"])]
    if "--online" in sys.argv[2:]:
        import requests
        base = "https://points.notional.finance/arb_account_points/"
        for data in datasets:
            response = requests.get(base + data["account"], timeout=20)
            response.raise_for_status()
            rows = response.json()
            assert len(rows) == 1 and rows[0]["token"] == data["token"]
            assert all(Decimal(str(rows[0][k])) == Decimal(data[k])
                       for k in ("season_one", "season_two", "season_three"))
    assert sum(row["net_wins"] for row in report["results"]) == 1
    print("Verified source digest, two funded cash ledgers, signed financing, ARB credits, price marks and closed drawdowns.")


if __name__ == "__main__":
    main()
