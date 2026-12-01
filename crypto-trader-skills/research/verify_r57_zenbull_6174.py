"""Verify eight pre-March Zen Bull share lifecycles in exact Ethereum wei."""

import hashlib
import json
import sys
from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

ZEN = "0xb46fb07b0c80dbc3f97cae3bfe168acad46df507"
ROUTER = "0x11a56a3a7a6eb768a9125798b1eabe9ebd9ece02"
ZERO = "0x" + "0" * 40
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
APPROVAL = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"


def addr(topic):
    return "0x" + topic[-40:]


def quote(wei):
    return Decimal(wei).scaleb(-18)


def gas(receipt):
    assert receipt["status"] == "0x1"
    return int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)


def check_leg(leg, wallet, shares, opening):
    receipt = leg["receipt"]
    assert (
        receipt["transactionHash"] == leg["tx"]
        and int(receipt["blockNumber"], 16) == leg["block"]
    )
    assert receipt["from"] == wallet and receipt["to"] == ROUTER
    assert leg["shares"] == ([0, shares] if opening else [shares, 0])
    expected = (
        {(ZERO, ROUTER), (ROUTER, wallet)}
        if opening
        else {(wallet, ROUTER), (ROUTER, ZERO)}
    )
    transfer = [
        (addr(log["topics"][1]), addr(log["topics"][2]), int(log["data"], 16))
        for log in receipt["logs"]
        if log["address"] == ZEN and log["topics"][0] == TRANSFER
    ]
    assert set(transfer) == {(a, b, shares) for a, b in expected} and len(transfer) == 2
    assert all(
        wallet not in map(addr, log["topics"][1:]) or log["address"] == ZEN
        for log in receipt["logs"]
        if len(log["topics"]) == 3 and log["topics"][0] == TRANSFER
    )
    flows = leg["wallet_trace_flows"]
    assert all(
        {row["from"], row["to"]} == {wallet, ROUTER} and row["wei"] > 0 for row in flows
    )
    val = sum(r["wei"] * (1 if r["to"] == wallet else -1) for r in flows)
    before, after = leg["native_balance_wei"]
    paid = gas(receipt)
    assert (
        val == leg["native_flow_wei"]
        and paid == leg["gas_wei"]
        and after - before == val - paid
    )
    return val, paid


def check_approval(approval, wallet, shares, opened, closed):
    receipt = approval["receipt"]
    assert approval["wallet"] == wallet == receipt["from"]
    assert receipt["to"] == ZEN and approval["spender"] == ROUTER
    assert opened <= int(receipt["blockNumber"], 16) < closed
    assert approval["allowance_before_exit"] >= shares and approval["amount"] >= shares
    call = approval["transaction_input"]
    assert call[:10] == "0x095ea7b3" and addr(call[10:74]) == ROUTER
    assert int(call[74:], 16) == approval["amount"]
    [log] = [
        l for l in receipt["logs"] if l["address"] == ZEN and l["topics"][0] == APPROVAL
    ]
    assert (
        list(map(addr, log["topics"][1:])) == [wallet, ROUTER]
        and int(log["data"], 16) == approval["amount"]
    )
    paid = gas(receipt)
    assert paid == approval["gas_wei"]
    return paid


def drawdown(outcomes):
    equity = peak = result = 0
    for outcome in outcomes:
        equity += outcome
        peak = max(peak, equity)
        result = max(result, peak - equity)
    return result


def verify(receipts, approvals):
    cases = receipts["cases"]
    by_wallet = defaultdict(list)
    for approval in approvals:
        by_wallet[approval["wallet"]].append(approval)
    assert len(cases) == len(by_wallet) == 8 and receipts["candidates"] == 153
    assert sorted(len(a) for a in by_wallet.values()) == [1, 1, 1, 1, 1, 1, 1, 2]
    assert [c["open"]["block"] for c in cases] == sorted(
        c["open"]["block"] for c in cases
    )
    outcomes = []
    ids = set()
    for case in cases:
        wallet, entry, exit_ = case["wallet"], case["open"], case["close"]
        shares = entry["shares"][1]
        assert (
            shares > 0
            and entry["block"] < exit_["block"]
            and entry["time"] < exit_["time"]
        )
        invested, entry_gas = check_leg(entry, wallet, shares, opening=True)
        received, exit_gas = check_leg(exit_, wallet, shares, opening=False)
        approval_gas = sum(
            check_approval(approval, wallet, shares, entry["block"], exit_["block"])
            for approval in by_wallet[wallet]
        )
        assert invested < 0 < received
        ids.update((entry["tx"], exit_["tx"]))
        ids.update(
            approval["receipt"]["transactionHash"] for approval in by_wallet[wallet]
        )
        paid = entry_gas + exit_gas + approval_gas
        pnl = received + invested
        outcomes.append(
            {
                "wallet": wallet,
                "start": entry["time"],
                "end": exit_["time"],
                "shares": shares,
                "invested_wei": -invested,
                "received_wei": received,
                "gross_wei": pnl,
                "entry_gas_wei": entry_gas,
                "exit_gas_wei": exit_gas,
                "approval_gas_wei": approval_gas,
                "total_holder_gas_wei": paid,
                "net_wei": pnl - paid,
            }
        )
    assert len(ids) == 25
    return sorted(outcomes, key=lambda item: (item["end"], item["wallet"]))


def main(receipts, approvals, output):
    raw, costs = receipts.read_bytes(), approvals.read_bytes()
    source = json.loads(raw)
    closed = verify(source, json.loads(costs))
    gross, paid, net, basis = (
        sum(c[f] for c in closed)
        for f in ("gross_wei", "total_holder_gas_wei", "net_wei", "invested_wei")
    )
    gross_dd = drawdown(c["gross_wei"] for c in closed)
    net_dd = drawdown(c["net_wei"] for c in closed)
    first = datetime.fromtimestamp(min(c["start"] for c in closed), UTC).date()
    last = datetime.fromtimestamp(max(c["end"] for c in closed), UTC).date()
    gross_wins = sum(c["gross_wei"] > 0 for c in closed)
    net_wins = sum(c["net_wei"] > 0 for c in closed)
    row = {
        "id": 6174,
        "group": "Opyn Zen Bull | Actual pre-March holder lifecycles",
        "period": f"{first} through {last} UTC",
        "market": "Ethereum Zen Bull and FlashZen (ETH)",
        "currency": "ETH",
        "interval": "Ethereum transaction traces, receipts and pre/post block wallet balances",
        "exit": "Full Zen Bull share burn and exact native ETH payout",
        "trades": len(closed),
        "unsettled": 0,
        "gross": float(quote(gross)),
        "after_fees": float(quote(net)),
        "fees": float(quote(paid)),
        "execution": 0.0,
        "net": float(quote(net)),
        "gross_wins": gross_wins,
        "fee_wins": net_wins,
        "net_wins": net_wins,
        "gross_dd": float(quote(gross_dd)),
        "fee_dd": float(quote(net_dd)),
        "net_dd": float(quote(net_dd)),
        "net_dd_pct": net_dd / basis,
    }
    report = {
        "coverage": [
            [
                6174,
                "Tested · actual Zen Bull entry, approval and full native exits",
                "Eight earliest verified completed holder lifecycles within the scanned Ethereum pre-March sample. Matched exact mint/burn, actual native cash flows and all identified entry, exit and prerequisite approval gas. Outcomes cover the original operating product before the documented Euler incident and retirement.",
            ]
        ],
        "results": [row],
        "cases": closed,
        "inputs": {
            "zenbull": ZEN,
            "flashzen": ROUTER,
            "scanned_blocks": source["scan_bounds"],
            "matching_candidates": source["candidates"],
            "selection": "First eight chronological entries among complete cases with one mint and one equal burn lifecycle in the pinned scan.",
            "receipt_sha256": hashlib.sha256(raw).hexdigest(),
            "approval_sha256": hashlib.sha256(costs).hexdigest(),
            "verifier_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        },
        "cost_basis": "Deposits net their same-transaction ETH refunds. On-chain exit ETH incorporates all realized vault-level economics, including financing and flash route execution. The before-gas column reflects actual participant ETH cash flows. Participant costs include deposits, withdrawals and nine successful direct approvals. The sample includes one redundant approval observed between entry and exit. Drawdown follows holder settlements in exit-time order and uses aggregate sample principal for its percentage.",
        "sources": {
            "original_strategy": "https://medium.com/opyn/stack-eth-opyns-zen-bull-strategy-is-now-live-%EF%B8%8F-f15936f7ecce",
            "zenbull_contract": "https://etherscan.io/address/0xb46fb07b0c80dbc3f97cae3bfe168acad46df507#code",
            "flashzen_source": "https://github.com/opynfinance/squeeth-monorepo/blob/10e70837705a1fffbb543ecc825e337c373dc498/packages/zen-bull-vault/src/FlashZen.sol",
            "retirement": "https://medium.com/opyn/squeeth-has-shutdown-a8a3c2869eaa",
        },
    }
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(
        "cases",
        len(closed),
        "gross",
        quote(gross),
        "gas",
        quote(paid),
        "net",
        quote(net),
        "wins",
        net_wins,
        "drawdown",
        quote(net_dd),
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
