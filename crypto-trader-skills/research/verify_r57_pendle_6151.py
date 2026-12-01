"""Verify ERC-20 receipt flows and fees for exact Pendle split/merge lifecycles."""

import json
import sys
from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from itertools import accumulate
from pathlib import Path

WAD = 10**18
ZERO = "0x" + "0" * 40
SY = "0xac0047886a985071476a1186be89222659970d65"
PT = "0xc69ad9bab1dee23f4605a82b3354f8e40d1e5966"
YT = "0xfb35fd0095dd1096b1ca49ad44d8c5812a201677"
EETH = "0x35fa164735182de50811e8e2e824cfb9b6118ac2"
WEETH = "0xcd5fe23c85820f7b72d0926fc9b05b43e359b7ee"
MARKET = "0xf32e58f92e60f4b0a37a69b95d642a471365eae8"
MINT = "0xc0025304673122449dd60b9b0093874b0e2fd6fe57af1c7c2fbfee0ccf5ead58"
BURN = "0x5d624aa9c148153ab3446c1b154f660ee7701e549fe9b62dab7171b1c80e6fa2"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
INTEREST_CLAIM = "0x83a945bd12c713615b59a6e48a3467c05d1a7442350600d6f7fce6af9f7190e9"
INTEREST_FEE = "0x004e8d79e4b41c5fad7561dc7c07786ee4e52292da7a3f5dc7ab90e32cc30423"
REWARDS_CLAIM = "0x78d61a0c27b13f43911095f9f356f14daa3cd8b125eea1aa22421245e90e813d"
SWAP = "0x829000a5bc6a12d46e30cdcecd7c56b1efd88f6d7d059da6734a04f3764557c4"
REPORT = "nonpine-round57-pendle-parity-6151.json"
EVIDENCE = "pendle-6151-holder-receipt-evidence.json"


def words(data):
    return [int(data[i : i + 64], 16) for i in range(2, len(data), 64)]


def padded_address(token):
    return "0x" + token[2:].rjust(64, "0")


def contains(receipt, raw):
    keys = ("address", "topics", "data", "logIndex")
    return any(all(raw[k] == log[k] for k in keys) for log in receipt["logs"])


def edges(receipt, token):
    return [
        ("0x" + r["topics"][1][-40:], "0x" + r["topics"][2][-40:], int(r["data"], 16))
        for r in receipt["logs"]
        if r["address"] == token
        and len(r["topics"]) == 3
        and r["topics"][0] == TRANSFER
    ]


def net(receipt, token, account):
    return sum(
        ((recipient == account) - (sender == account)) * n
        for sender, recipient, n in edges(receipt, token)
    )


def wei(receipt):
    return int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)


def guard_transfer(log, sender, recipient, amount):
    assert log["topics"] == [
        TRANSFER,
        padded_address(sender),
        padded_address(recipient),
    ]
    assert words(log["data"]) == [amount]


def verify_case(item, expiry):
    owner = item["owner"]
    mint, merge = item["receipts"]
    claim = item["exact_fee_claim_receipt"]
    assert len({r["transactionHash"] for r in (mint, merge, claim)}) == 3
    assert all(
        r["from"] == owner and r["status"] == "0x1" for r in (mint, merge, claim)
    )
    assert item["receipts_compared_across_two_rpcs"] == 2
    opened, closed = item["snapshots"]["open"], item["snapshots"]["close"]
    assert opened["time"] < closed["time"] < expiry
    assert (
        int(mint["blockNumber"], 16) == opened["block"]
        and int(merge["blockNumber"], 16) == closed["block"]
    )
    assert (
        opened["block"] <= int(claim["blockNumber"], 16)
        and item["interest_before"][1] == 0
    )
    assert all(
        x["interest_fee_rate"] == 3 * 10**16 and x["sy_to_weeth_atoms"] == [WAD]
        for x in (opened, closed)
    )

    first, last = item["mint_log"], item["merge_log"]
    assert first["address"] == last["address"] == YT
    assert first["topics"][0] == MINT and last["topics"][0] == BURN
    assert first["topics"][2:] == [padded_address(owner)] * 2 and last["topics"][
        2:
    ] == [padded_address(owner)]
    assert contains(mint, first) and contains(merge, last)
    sy_in, quantity = words(first["data"])
    redeemed, sy_out = words(last["data"])
    assert quantity == redeemed == item["paired_quantity"]
    assert quantity == sy_in * opened["index"] // WAD
    assert sy_out == quantity * WAD // closed["index"]
    assert (YT, owner, sy_out) in edges(merge, SY) and net(merge, SY, owner) == sy_out
    for label, token in (("PT", PT), ("YT", YT)):
        asset = item["clean_position_witness"][label]
        assert asset["before"] == asset["after"] == 0
        start, end = sorted(
            asset["position_transfers"], key=lambda l: int(l["blockNumber"], 16)
        )
        assert start["address"] == end["address"] == token
        guard_transfer(start, ZERO, owner, quantity)
        guard_transfer(end, owner, YT, quantity)
        assert contains(mint, start) and contains(merge, end)
        assert (YT, ZERO, quantity) in edges(merge, token)
    assert not item["post_merge_position_inflows_until_claim"][YT]
    assert not any(
        r["topics"][0] == SWAP for receipt in (mint, merge) for r in receipt["logs"]
    )
    basis = item["entry_basis"]
    assert basis["token"] in (SY, EETH, WEETH) and basis[
        "prior_block_preview_sy_atoms"
    ] == [sy_in]
    assert net(mint, basis["token"], owner) == -basis["actual_token_cash_input_atoms"]
    assert basis["actual_sy_minted_input_atoms"] == sy_in

    interest_log = item["interest_claims"][0]
    assert interest_log["address"] == YT and interest_log["topics"] == [
        INTEREST_CLAIM,
        padded_address(owner),
    ]
    assert contains(claim, interest_log) and item["after_claim_accrued_interest"] == 0
    (net_interest,) = words(interest_log["data"])
    (charge,) = [
        words(log["data"])[0]
        for log in claim["logs"]
        if log["address"] == YT and log["topics"][0] == INTEREST_FEE
    ]
    assert (YT, owner, net_interest) in edges(claim, SY)
    assert any(
        sender == YT and recipient != owner and n == charge
        for sender, recipient, n in edges(claim, SY)
    )
    assert charge == (net_interest + charge) * 3 // 100
    assert all(
        words(log["data"]) == [32, 0]
        for log in claim["logs"]
        if log["address"] == YT and log["topics"][0] == REWARDS_CLAIM
    )
    closed_accrual = item["interest_after"][1]
    if int(claim["blockNumber"], 16) > closed["block"]:
        assert closed_accrual == net_interest + charge
    else:
        assert closed_accrual == 0
    assert not item["matched_separate_exact_approvals"]
    real_gas = sum(wei(r) for r in (mint, merge, claim))
    gross_sy = sy_out + net_interest + charge - sy_in
    assert -2 <= gross_sy < 0
    multiplier = Decimal(
        item["prior_block_rate_eeth_per_sy_wad"][merge["transactionHash"]]
    ).scaleb(-18)
    assert effective_index_eq(multiplier, closed["index"])
    gross, explicit_fee = (
        Decimal(gross_sy).scaleb(-18) * multiplier,
        Decimal(charge).scaleb(-18) * multiplier,
    )
    after_fee = gross - explicit_fee
    after_gas = after_fee - Decimal(real_gas).scaleb(-18)
    return {
        "holder": owner,
        "entry_tx": first["transactionHash"],
        "merge_tx": last["transactionHash"],
        "interest_tx": claim["transactionHash"],
        "entry_time_utc": datetime.fromtimestamp(opened["time"], UTC).isoformat(),
        "merge_time_utc": datetime.fromtimestamp(closed["time"], UTC).isoformat(),
        "settled_time_utc": datetime.fromtimestamp(
            item["claim_end_timestamp"], UTC
        ).isoformat(),
        "input_sy_atoms": sy_in,
        "same_minted_and_burned_pt_yt_atoms": quantity,
        "merged_sy_atoms": sy_out,
        "net_interest_sy_atoms": net_interest,
        "interest_fee_sy_atoms": charge,
        "gross_parity_residual_sy_atoms": gross_sy,
        "after_protocol_fee_sy_atoms": gross_sy - charge,
        "eth_network_gas_wei": real_gas,
        "before_costs_eth_reference": str(gross),
        "protocol_fee_eth_reference": str(explicit_fee),
        "after_protocol_fee_eth_reference": str(after_fee),
        "after_all_in_eth_reference": str(after_gas),
    }


def effective_index_eq(multiplier, index):
    return multiplier > 0 and multiplier == Decimal(index).scaleb(-18)


def drawdown(sequence):
    peak = drop = Decimal(0)
    for cumulative in accumulate(sequence):
        peak = max(peak, cumulative)
        drop = max(drop, peak - cumulative)
    return drop


def analyze(data):
    cfg = data["official_weeth_market"]
    assert [cfg[k] for k in ("market", "pt", "yt", "sy")] == [MARKET, PT, YT, SY]
    cases = sorted(
        (verify_case(c, cfg["expiry"]) for c in data["holder_lifecycles"]),
        key=lambda c: c["settled_time_utc"],
    )
    assert len(cases) == 5 and len({c["holder"] for c in cases}) == 4
    assert (
        len({c[k] for c in cases for k in ("entry_tx", "merge_tx", "interest_tx")})
        == 15
    )
    assert sum(c["gross_parity_residual_sy_atoms"] for c in cases) == -8
    assert sum(c["interest_fee_sy_atoms"] for c in cases) == 34272886634431645
    gas_wei = sum(c["eth_network_gas_wei"] for c in cases)
    assert gas_wei == 79895299787922456
    gross = [Decimal(c["before_costs_eth_reference"]) for c in cases]
    fee_only = [Decimal(c["after_protocol_fee_eth_reference"]) for c in cases]
    all_in = [Decimal(c["after_all_in_eth_reference"]) for c in cases]
    sum_fees = sum(Decimal(c["protocol_fee_eth_reference"]) for c in cases)
    principal = Decimal(
        sum(c["same_minted_and_burned_pt_yt_atoms"] for c in cases)
    ).scaleb(-18)
    row = {
        "id": 6151,
        "group": "Pendle weETH | Actual full PT/YT split and reunification",
        "period": "2024-02-19 through 2024-05-18 UTC",
        "market": "Ethereum weETH Jun 27 2024 PY + SY (ETH accounting reference)",
        "currency": "ETH",
        "interval": "Actual Ethereum Mint/Burn, PT/YT Transfers and separate YT interest claims",
        "exit": "Equal pre-expiry PT/YT burn with attributed interest settlement",
        "trades": 5,
        "unsettled": 0,
        "gross": float(sum(gross)),
        "fees": float(sum_fees),
        "after_fees": float(sum(fee_only)),
        "execution": float(Decimal(gas_wei).scaleb(-18)),
        "net": float(sum(all_in)),
        "gross_wins": sum(v > 0 for v in gross),
        "fee_wins": sum(v > 0 for v in fee_only),
        "net_wins": sum(v > 0 for v in all_in),
        "gross_dd": float(drawdown(gross)),
        "fee_dd": float(drawdown(fee_only)),
        "net_dd": float(drawdown(all_in)),
        "net_dd_pct": float(drawdown(all_in) / principal),
    }
    return cases, row


def main(root):
    raw = (root / EVIDENCE).read_bytes()
    report = json.loads((root / REPORT).read_bytes())
    cases, row = analyze(json.loads(raw))
    assert report["observed_cases"] == cases and report["results"] == [row]
    assert sha256(raw).hexdigest() == report["evidence_sha256"]
    print(
        "Verified five full equal split/merge settlements, 15 receipts and all cost arithmetic."
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("."))
