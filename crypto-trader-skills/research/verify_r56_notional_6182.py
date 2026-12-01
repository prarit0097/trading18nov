"""Verify the public receipts supporting one Notional ETH cash-flow sample."""

import json
import sys
from decimal import Decimal
from pathlib import Path


def decode_words(value):
    return [int(value[i : i + 64], 16) for i in range(2, len(value), 64)]


def verify(report, evidence):
    case = report["exact_case"]
    cash = case["cashflows_wei"]
    for label, transaction in (
        ("opening", case["entry_tx"]),
        ("closing", case["exit_tx"]),
    ):
        receipt = evidence["receipts"][transaction]
        assert receipt["status"] == "0x1"
        assert (
            int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)
            == cash[f"{label}_gas"]
        )

    states = [
        decode_words(row) for row in evidence["historical_state_results"].values()
    ]
    debt = 2**256 - case["fixed_face_debt_1e8"]
    shares = case["raw_shares"]
    assert [state[0] for state in states] == [0, debt, debt, 0]
    assert [state[2] for state in states] == [0, shares, shares, 0]

    entry, exit_ = (
        {
            tuple(row["traceAddress"]): row
            for row in evidence["selected_trace_flows"][side]
        }
        for side in ("entry", "exit")
    )
    assert int(entry[()]["result"]["output"], 16) == shares
    assert int(exit_[()]["result"]["output"], 16) == cash["wallet_redemption_receipt"]
    for trace, label, amount in (
        (entry, "entry_collateral_and_borrow_proceeds", "entered_pool"),
        (entry, "entry_pool", "entered_pool"),
        (entry, "deposit", "entry_wallet_deposit"),
        (exit_, "exit_pool", "exit_pool"),
        (exit_, "exit_redeem", "wallet_redemption_receipt"),
        (exit_, "exit_repayment", "debt_repaid"),
    ):
        leg = trace[tuple(case["trace_paths"][label])]
        assert int(leg["action"]["value"], 16) == cash[amount]

    assert cash["exit_pool"] == cash["wallet_redemption_receipt"] + cash["debt_repaid"]
    assert (
        cash["entered_pool"]
        == cash["net_borrow_proceeds"] + cash["entry_wallet_deposit"]
    )
    gross = cash["wallet_redemption_receipt"] - cash["entry_wallet_deposit"]
    pnl = gross - cash["opening_gas"] - cash["closing_gas"]
    assert pnl == cash["cash_pnl_after_gas_without_points"]
    assert Decimal(pnl).scaleb(-18) == Decimal(
        case["cashflows_eth"]["cash_pnl_after_gas_without_points"]
    )
    assert not report["results"] and report["coverage"][0][0] == 6182
    print(
        f"Verified {Decimal(gross).scaleb(-18)} ETH before gas and {Decimal(pnl).scaleb(-18)} ETH after gas, prior to points"
    )


if __name__ == "__main__":
    verify(*(json.loads(Path(arg).read_bytes()) for arg in sys.argv[1:]))
