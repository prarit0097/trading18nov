"""Audit an observed Curve vote-allocation and incentive cash-flow sample."""

import json
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

WALLET = "0x26de224cbe06fd4321ce5747a176cbbd24773beb"
CONTROLLER = "0x2f50d538606fa9edd2b11e2446beb18c9d5846bb"
PLATFORM = "0x0000000895cb182e6f983eb4d8b4e0aa0b31ae4c"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
SWETH = "0xf951e335afb289353dc249e82926178eac7ded78"
CRV = "0xd533a949740bb3306d119cc777fa900ba034cd52"
ZUN = "0x6b5204b0be36771253cc38e88012e02b752f0f36"
COW = "0x9008d19f58aabd9ed0d60971565aa8510560ab41"
ROUTER = "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad"
NATIVE = "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
REPORT = "nonpine-round57-curve-gauge-6184.json"
EVIDENCE = "curve-6184-votes-rewards-evidence.json"


def words(data):
    return [int(data[i : i + 64], 16) for i in range(2, len(data), 64)]


def address(n):
    return f"0x{n:040x}"


def indexed(log, i):
    return address(int(log["topics"][i], 16))


def gas(r):
    return int(r["gasUsed"], 16) * int(r["effectiveGasPrice"], 16)


def contains(r, log):
    keys = "address", "topics", "data", "logIndex"
    return any(all(x[k] == log[k] for k in keys) for x in r["logs"])


def token_edges(r, token):
    return [
        (indexed(l, 1), indexed(l, 2), words(l["data"])[0])
        for l in r["logs"]
        if l["address"] == token
        and len(l["topics"]) == 3
        and l["topics"][0] == TRANSFER
    ]


def scale(value, places):
    return str(Decimal(value).scaleb(-places))


def check_claim_snapshots(cases):
    assert len(cases) == 2
    computed = []
    for case in cases:
        period, gauge, token, paid, fee, tx, bounty, block = case["case"]
        states = case["eligibility_witnesses"]
        vote_slope, power, lock_end = states["active_vote"]["words"]
        assert power == 10000 and lock_end > period > states["last_vote"]["words"][0]
        assert states["other_vote"]["words"][:2] == [0, 0]
        assert states["vecrv_lock"]["words"] == [66046619131169069701408, lock_end]
        assert states["controller"]["words"] == [int(CONTROLLER, 16)]
        assert (
            states["eligible_pre"]["words"] == [0] == states["claimable_post"]["words"]
        )
        assert states["claimed_period"]["words"] == [period]
        assert abs(states["claimable_pre"]["words"][0] - paid) <= 1
        terms = states["bounty_terms"]["words"]
        assert (
            terms[1] == int(gauge, 16)
            and terms[3] == int(USDC, 16)
            and period < terms[5]
        )
        assert int(WALLET, 16) not in terms[10:]
        effective_price = min(terms[6], states["price_per_vote"]["words"][0])
        gross = vote_slope * (lock_end - period) * effective_price // 10**18
        fee_rate = states["contract_fee"]["words"][0]
        assert fee_rate == 4 * 10**16
        assert gross == paid + fee and fee == gross * fee_rate // 10**18
        assert token == USDC and (PLATFORM, WALLET, paid) in token_edges(
            case["receipt"], token
        )
        assert (
            case["receipt"]["transactionHash"] == tx
            and int(case["receipt"]["blockNumber"], 16) == block
        )
        computed.append(
            {
                "bounty": bounty,
                "gauge": gauge,
                "epoch_utc_seconds": period,
                "claim_tx": tx,
                "gross_usdc": scale(gross, 6),
                "protocol_fee_usdc": scale(fee, 6),
                "exact_usdc_transfer": scale(paid, 6),
            }
        )
    return computed


def check_lots(sweth_total, inventory, sales, traces):
    assert (
        inventory["pre_first_claim_balance"]["words"]
        == inventory["post_end_balance"]["words"]
        == [0]
    )
    out = inventory["outgoing"]
    assert len(out) == len(sales) == 2
    assert sweth_total == sum(words(l["data"])[0] for l in out)
    transfers = {l["transactionHash"]: words(l["data"])[0] for l in out}
    (a,) = [r for r in sales.values() if r["to"] == COW]
    (b,) = [r for r in sales.values() if r["to"] == ROUTER]
    assert (
        a["from"] != WALLET
        and b["from"] == WALLET
        and all(r["status"] == "0x1" for r in (a, b))
    )
    sell_a = transfers[a["transactionHash"]]
    (trade,) = [
        l
        for l in a["logs"]
        if l["address"] == COW
        and l["topics"][0].startswith("0xa07a543a")
        and indexed(l, 1) == WALLET
        and words(l["data"])[0] == int(SWETH, 16)
    ]
    sold, bought, explicit_fee = words(trade["data"])[2:5]
    assert (
        sold == sell_a
        and explicit_fee == 0
        and address(words(trade["data"])[1]) == NATIVE
    )
    assert (WALLET, COW, sold) in token_edges(a, SWETH)
    assert len(traces) == 2
    for observation in traces.values():
        payouts = [
            (x["traceAddress"], int(x["action"]["value"], 16))
            for x in observation["result"]
            if x.get("action", {}).get("to") == WALLET
            and int(x["action"]["value"], 16) > 0
        ]
        assert ([5], bought) in payouts
    sell_b = transfers[b["transactionHash"]]
    (actual_usdc,) = [q for _, dst, q in token_edges(b, USDC) if dst == WALLET]
    assert any(
        source == WALLET and q == sell_b for source, _, q in token_edges(b, SWETH)
    )
    assert sold == 43944944076579744 and bought == 40466402360899653
    assert sell_b == 84667842684432037 and actual_usdc == 320664319
    return {
        "cowswap_tx": a["transactionHash"],
        "sold_sweth_first": scale(sold, 18),
        "received_eth": scale(bought, 18),
        "cowswap_holder_gas_eth": "0",
        "cowswap_payer": a["from"],
        "uniswap_tx": b["transactionHash"],
        "sold_sweth_second": scale(sell_b, 18),
        "received_usdc": scale(actual_usdc, 6),
        "uniswap_holder_gas_eth": scale(gas(b), 18),
    }


def marked_gas(witnesses, receipts):
    total = Decimal(0)
    for tx, obs in witnesses.items():
        r = receipts[tx]
        assert obs["mark_block"] + 1 == int(r["blockNumber"], 16)
        ethusd, usdcusd = (
            Decimal(obs["feeds"][k]["round"]["words"][1]).scaleb(
                -obs["feeds"][k]["decimals"]["words"][0]
            )
            for k in ("eth_usd", "usdc_usd")
        )
        assert ethusd > 0 and usdcusd > 0 and r["from"] == WALLET
        total += Decimal(gas(r)).scaleb(-18) * ethusd / usdcusd
    return str(total)


def analyze(data):
    whole = data["original_window"]
    votes, claims, r = (whole[k] for k in ("vote_logs", "claim_logs", "receipts"))
    assert len(votes) == 7 and len(claims) == 17 and len(r) == 23
    assert whole["anchor_blocks"] == [19418607, 20235182]
    assert all(receipt["status"] == "0x1" for receipt in r.values())
    history = []
    for l in votes:
        time, voter, gauge, bps = words(l["data"])
        receipt = r[l["transactionHash"]]
        assert address(voter) == receipt["from"] == WALLET
        assert l["address"] == receipt["to"] == CONTROLLER and contains(receipt, l)
        history.append(
            {
                "time_utc_seconds": time,
                "gauge": address(gauge),
                "bps": bps,
                "tx": l["transactionHash"],
            }
        )
    assert [v["bps"] for v in history] == [10000, 0, 10000, 0, 10000, 0, 10000]
    assert len({v["gauge"] for v in history}) == 4
    assert all(history[i - 1]["gauge"] == history[i]["gauge"] for i in (1, 3, 5))
    totals = defaultdict(Counter)
    users = {tx for tx, receipt in r.items() if receipt["from"] == WALLET}
    for l in claims:
        tx = l["transactionHash"]
        assert (
            l["address"] == PLATFORM and indexed(l, 1) == WALLET and contains(r[tx], l)
        )
        asset, paid, fee, _ = words(l["data"])
        asset = address(asset)
        assert (PLATFORM, WALLET, paid) in token_edges(r[tx], asset)
        totals[asset].update(claims=1, atoms_paid=paid, fee_atoms=fee)
    assert {token: row["claims"] for token, row in totals.items()} == {
        USDC: 2,
        SWETH: 3,
        CRV: 11,
        ZUN: 1,
    }
    assert (
        totals[USDC]["atoms_paid"] == 110087980 and totals[USDC]["fee_atoms"] == 4586999
    )
    cases = check_claim_snapshots(data["exact_usdc_eligibility"])
    conversions = check_lots(
        totals[SWETH]["atoms_paid"],
        whole["token_outgoing_probe"][SWETH],
        data["sweth_swap_receipts"],
        data["independent_cow_trace_results"],
    )
    gas_data = {
        "native_eth_exact_all_claim_votes": scale(sum(gas(r[tx]) for tx in users), 18),
        "payer_receipts_all_claim_votes": len(users),
        "two_claims_and_three_selected_votes_mark_usdc": marked_gas(
            data["smaller_subset_prior_block_oracles"], r
        ),
    }
    assert gas_data["native_eth_exact_all_claim_votes"] == "0.074136139713692158"
    return {
        "vote_history": history,
        "exact_usdc_cases": cases,
        "all_reward_tokens": dict(totals),
        "sweth_conversions": conversions,
        "gas": gas_data,
    }


def main(root):
    raw = (root / EVIDENCE).read_bytes()
    report = json.loads((root / REPORT).read_bytes())
    assert not report["results"]
    assert sha256(raw).hexdigest() == report["evidence_sha256"]
    assert analyze(json.loads(raw)) == report["measured_window"]
    print(
        "Verified 17 claims, seven allocation actions, two attributable reward swaps, and exact base-chain holder gas."
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("."))
