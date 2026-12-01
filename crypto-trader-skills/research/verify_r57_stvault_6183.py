"""Audit the actual managed RockSolid vault cash flows in native asset units."""

import json
import sys
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from itertools import accumulate
from pathlib import Path

VAULT = "0x7a12d4b719f5aa479ecd60defed909fb2a37e428"
SAFE = "0x90f497ec9b3118498bf49b68d20ed2da9dd746f7"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
STVAULT = "0x62e0d92cf7b8752b5292b9bcbbace4cfa1633428"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x" + "0" * 40
REPORT = "nonpine-round57-stvault-6183.json"
EVIDENCE = "stvault-6183-ethereum-evidence.json"


def words(data):
    return [int(data[k : k + 64], 16) for k in range(2, len(data), 64)]


def address(topic):
    return "0x" + topic[-40:]


def gas(receipt):
    return int(receipt["effectiveGasPrice"], 16) * int(receipt["gasUsed"], 16)


def transfers(receipt, token):
    return [
        (address(log["topics"][1]), address(log["topics"][2]), words(log["data"])[0])
        for log in receipt["logs"]
        if log["address"] == token and log["topics"][0] == TRANSFER
    ]


def logged(expected, receipt):
    keys = ("address", "topics", "data", "logIndex")
    witness = tuple(expected[k] for k in keys)
    assert sum(tuple(row[k] for k in keys) == witness for row in receipt["logs"]) == 1


def exact_eth(wei):
    return Decimal(wei).scaleb(-18)


def iso(raw):
    return datetime.fromtimestamp(int(raw, 16), tz=UTC).isoformat()


def verify_case(case):
    wallet = case["wallet"]
    entry, exit_ = case["entry"], case["exit"]
    receipts, txs = case["receipts"], case["transactions"]
    first, last = (row["transactionHash"] for row in (entry, exit_))
    mint, request = case["share_transfers"]
    assert mint["transactionHash"] == first
    rtx = request["transactionHash"]
    assert len(receipts) == case["independent_receipts_matched"] == 3
    assert set(receipts) == set(txs) == {first, rtx, last}
    assert all(
        receipt["status"] == "0x1" and receipt["from"] == wallet
        for receipt in receipts.values()
    )
    assert (
        int(entry["blockNumber"], 16)
        < int(request["blockNumber"], 16)
        < int(exit_["blockNumber"], 16)
    )
    assert matches(entry, VAULT, (wallet, wallet)) and matches(
        exit_, VAULT, (wallet, wallet, wallet)
    )
    assert all(int(value, 16) == 0 for value in case["share_balance_witness"].values())
    assert len(case["exit_redeem_state"]) == 2
    assert all(
        int(x["result"], 16) == 0 and x["block"] == exit_["blockNumber"]
        for x in case["exit_redeem_state"]
    )
    for proof, r in (
        (entry, receipts[first]),
        (mint, receipts[first]),
        (request, receipts[rtx]),
        (exit_, receipts[last]),
    ):
        logged(proof, r)

    invested, shares = words(entry["data"])
    received, settled = words(exit_["data"])
    escrow = address(request["topics"][2])
    assert shares == settled > 0
    assert (ZERO, wallet, shares) in transfers(receipts[first], VAULT)
    assert (wallet, escrow, shares) in transfers(receipts[rtx], VAULT)
    requests = [
        log
        for log in receipts[rtx]["logs"]
        if log["address"] == VAULT and log["topics"][0].startswith("0x1fdc681a")
    ]
    (log,) = requests
    assert matches(log, VAULT, (wallet, wallet, log["topics"][3]))
    assert words(log["data"]) == [int(wallet, 16), shares]
    assert (VAULT, wallet, received) in transfers(receipts[last], WETH)

    spent_native = int(txs[first]["value"], 16)
    assert spent_native in (0, invested)
    entry_sender = escrow if spent_native else wallet
    assert (entry_sender, SAFE, invested) in transfers(receipts[first], WETH)
    approval_gas = 0
    if not spent_native:
        approval = case["approval"]
        assert matches(approval["log"], WETH, (wallet, VAULT))
        assert words(approval["log"]["data"]) == [invested]
        approved_ago = int(entry["blockTimestamp"], 16) - int(
            approval["log"]["blockTimestamp"], 16
        )
        assert 0 < approved_ago <= 120
        approval_receipt = approval["receipt"]
        assert (
            approval_receipt["status"] == "0x1"
            and approval_receipt["from"] == wallet
            and approval_receipt["to"] == WETH
        )
        logged(approval["log"], approval_receipt)
        approval_gas = gas(approval_receipt)
    else:
        assert case["approval"] == {}
    holder_gas = sum(gas(r) for r in receipts.values())
    return {
        "address": wallet,
        "deposit_utc": iso(entry["blockTimestamp"]),
        "redeem_utc": iso(exit_["blockTimestamp"]),
        "deposit_tx": first,
        "request_redeem_tx": rtx,
        "withdraw_tx": last,
        "approval_tx": case["approval"].get("log", {}).get("transactionHash"),
        "share_base_units": shares,
        "deposit_wei_eth_equiv": invested,
        "withdraw_wei_weth": received,
        "depositor_lifecycle_gas_wei_eth": holder_gas,
        "matched_approval_gas_wei_eth": approval_gas,
        "pnl_before_participant_gas_wei": received - invested,
        "pnl_after_participant_gas_wei": received
        - invested
        - holder_gas
        - approval_gas,
    }


def matches(log, contract, indexed):
    expected = ["0x" + t[2:].rjust(64, "0") for t in indexed]
    return log["address"] == contract and log["topics"][1:] == expected


def drawdown(components):
    high = loss = 0
    for running in accumulate(components):
        high = max(high, running)
        loss = max(loss, high - running)
    return loss


def analyze(evidence):
    cases = sorted(map(verify_case, evidence["cases"]), key=lambda c: c["redeem_utc"])
    assert len(cases) == len({c["address"] for c in cases}) == 7
    assert len([c for c in cases if c["approval_tx"]]) == 2
    first, mid, last = (
        evidence["exposure_at_ethereum_blocks"][k]
        for k in ("0x1738a36", "0x17b7a84", "0x19378b8")
    )
    for snap in (first, mid, last):
        assert snap["vault_asset"]["words"] == [int(WETH, 16)]
        assert snap["staking_vault_connected"]["words"] == [1]
        assert snap["staking_vault_total_value"]["words"][0] > 0
    assert (
        first["staking_vault_liability"]["words"][0] > 0
        and first["aave_core"]["words"][1] > 0
    )
    assert (
        mid["staking_vault_liability"]["words"][0] > 0 and mid["spark"]["words"][1] > 0
    )
    assert last["staking_vault_liability"]["words"] == [0]
    assert all(last[n]["words"][1] == 0 for n in ("aave_core", "aave_prime", "spark"))
    assert {
        k: len(v["result"]) for k, v in evidence["lending_and_funding_logs"].items()
    } == {
        "lido_stvault_funds": 1,
        "aave_core_borrow": 14,
        "aave_core_supply": 14,
        "spark_borrow": 41,
        "spark_supply": 37,
    }
    before = [c["pnl_before_participant_gas_wei"] for c in cases]
    after = [c["pnl_after_participant_gas_wei"] for c in cases]
    assert sum(v > 0 for v in before) == 6 and sum(v > 0 for v in after) == 5
    invested = sum(c["deposit_wei_eth_equiv"] for c in cases)
    row = {
        "id": 6183,
        "group": "RockSolid AutoPlus | Actual managed stVault holder lifecycles",
        "period": "2026-01-30 through 2026-11-18",
        "market": "Ethereum WETH Looped ETH Vault",
        "currency": "ETH",
        "interval": "Ethereum ERC-7540 share lifecycle and WETH receipt ordering",
        "exit": "Full ERC-7540 redeem request and settled WETH claim",
        "trades": 7,
        "unsettled": 0,
        "gross": float(exact_eth(sum(before))),
        "after_fees": float(exact_eth(sum(after))),
        "fees": float(exact_eth(sum(before) - sum(after))),
        "execution": 0.0,
        "net": float(exact_eth(sum(after))),
        "gross_wins": sum(v > 0 for v in before),
        "fee_wins": sum(v > 0 for v in after),
        "net_wins": sum(v > 0 for v in after),
        "gross_dd": float(exact_eth(drawdown(before))),
        "fee_dd": float(exact_eth(drawdown(after))),
        "net_dd": float(exact_eth(drawdown(after))),
        "net_dd_pct": float(Decimal(drawdown(after)) / Decimal(invested)),
    }
    return cases, row


def main(root):
    evidence_path = root / EVIDENCE
    evidence = json.loads(evidence_path.read_bytes())
    report = json.loads((root / REPORT).read_bytes())
    cases, row = analyze(evidence)
    assert report["observed_cases"] == cases and report["results"] == [row]
    assert sha256(evidence_path.read_bytes()).hexdigest() == report["evidence_sha256"]
    print(
        f"Verified seven settled life cycles, net {exact_eth(sum(c['pnl_after_participant_gas_wei'] for c in cases))} ETH-equivalent, 23 independent receipts."
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("."))
