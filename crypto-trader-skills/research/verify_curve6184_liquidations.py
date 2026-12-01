import argparse
import json
from decimal import Decimal, localcontext
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PRIOR = ROOT / "curve-6184-votes-rewards-evidence.json"
EVIDENCE = "curve-gauge-6184-liquidations-evidence.json"
REPORT = "nonpine-round63-curve-gauge-6184.json"
STATUS = "Pending · actual Curve rotation receipts, original policy and total economics unresolved"
WALLET = "0x26de224cbe06fd4321ce5747a176cbbd24773beb"
VOTEMARKET = "0x0000000895cb182e6f983eb4d8b4e0aa0b31ae4c"
VECRV = "0x5f3b5dfeb7b28cdbd7faba78963ee202a494e2a2"
CRV = "0xd533a949740bb3306d119cc777fa900ba034cd52"
ZUN = "0x6b5204b0be36771253cc38e88012e02b752f0f36"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
QUBY = "0xc785698504a70be37d0e939a4c5326f8eddd5beb"
SWETH = "0xf951e335afb289353dc249e82926178eac7ded78"
COW = "0x9008d19f58aabd9ed0d60971565aa8510560ab41"
COW_RELAYER = "0xc92e8bdf79f0507f65a392b0ab4667716bfe0110"
ODOS = "0xcf5540fffcdc3d510b18bfca6d2b9987b0772559"
EXECUTOR = "0x28104d4f703ee5b5011cefe106f54efd56f33f95"
ZUN_POOL = "0x9dbcfc09e651c040ee68d6dbeb8a09f8dd0caa77"
QUBY_POOL = "0xe1ed26a9e036a6bc63faf5e7979a4f22e80e5a04"
MERGE_POOL = "0xf80758ab42c3b07da84053fd88804bcb6baa4b5c"
CRV_USDC_SOURCE = "0xdcef968d416a41cdac0ed8702fac8128a64241a2"
MERGED_USDC_SOURCE = "0xa5407eae9ba41422680e2e00537571bcc53efbfd"
PERMIT2 = "0x000000000022d473030f116ddee9f6b43ac78ba3"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
APPROVAL = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"

SOURCES = {
    "catalogue": "https://docs.curve.finance/protocol/gauge/incentives/",
    "gauge_controller": "https://docs.curve.finance/developer/gauges/gauge-controller/",
    "classic_votemarket": "https://classic.votemarket.org/whitepaper.pdf",
    "odos": "https://github.com/odos-xyz/odos-router-v2/blob/main/contracts/OdosRouterV2.sol",
    "cow": "https://github.com/cowprotocol/contracts/blob/main/src/contracts/GPv2Settlement.sol",
    "zun_token": "https://zunamilab.gitbook.io/zunami-docs/governance-and-zun-token/zun-token",
    "eth_oracle": "https://data.chain.link/feeds/ethereum/mainnet/eth-usd",
    "usdc_oracle": "https://data.chain.link/feeds/ethereum/mainnet/usdc-usd",
    "crv_oracle": "https://etherscan.io/address/0xcd627aa160a6fa45eb793d19ef54f5062f20f33f",
    "account_history": "https://eth.blockscout.com/api/v2/addresses/"
    + WALLET
    + "/token-transfers",
    "apr_crv_sale": "https://eth.blockscout.com/tx/0xf238c7d2e868dce47d8d488e09dcc52d1d56ba1973b8e7c8bad7d519296cea26",
    "sep_crv_zun_quby_sale": "https://eth.blockscout.com/tx/0x25016ef1180d59b30ca5d10cfe81a5f0fe5f25f50c20e631324b5401ecbde4ac",
    "escrow_withdrawal": "https://eth.blockscout.com/tx/0xfe3c349801b88015d37e4e776e33a35335ad1e84ac995c753924a2d1360965ca",
    "primary_rpc": "https://docs-demo.quiknode.pro/",
    "independent_rpc": "https://eth.drpc.org",
}


def read(filename):
    return json.loads((ROOT / filename).read_bytes())


def write(filename, body):
    (ROOT / filename).write_text(
        json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def gas(receipt):
    return int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)


def height(receipt):
    return int(receipt["blockNumber"], 16)


def words(data):
    return [int(data[i : i + 64], 16) for i in range(2, len(data), 64)]


def token_events(receipt, token, event=TRANSFER):
    return [
        (
            f"0x{row['topics'][1][-40:]}",
            f"0x{row['topics'][2][-40:]}",
            int(row["data"], 16),
        )
        for row in receipt["logs"]
        if row["address"] == token and row["topics"][0] == event
    ]


def matching_payout(receipt, traces):
    assert (
        receipt["status"] == "0x1"
        and receipt["to"] == COW
        and receipt["from"] != WALLET
    )
    entries = [
        row
        for row in receipt["logs"]
        if row["address"] == COW
        and row["topics"][0].startswith("0xa07a543a")
        and row["topics"][1].endswith(WALLET[2:])
    ]
    assert len(entries) == 1
    sold_token, _, sold, received, protocol_fee = words(entries[0]["data"])[:5]
    assert protocol_fee == 0
    for flows in traces.values():
        amounts = [
            int(row["action"]["value"], 16)
            for row in flows
            if row["action"]["to"] == WALLET
            and row["action"]["from"] == COW
            and not row.get("error")
        ]
        assert amounts == [received]
    return sold_token, sold, received


def consistent_receipt(history, label):
    a, b = (history[label][host] for host in ("quick", "drpc"))
    fields = (
        "transactionHash",
        "blockHash",
        "blockNumber",
        "status",
        "from",
        "to",
        "gasUsed",
        "effectiveGasPrice",
    )
    assert all(a[field] == b[field] for field in fields) and a["status"] == "0x1"
    logkeys = ("address", "topics", "data", "logIndex")
    assert [[r[key] for key in logkeys] for r in a["logs"]] == [
        [r[key] for key in logkeys] for r in b["logs"]
    ]
    return a


def selected_ledger(token):
    history = read(token + "_full_transfers.json")
    if token == "zun":
        assert history["all_pages_complete"]
    else:
        assert int(history["rows"][-1]["block_number"]) < 19418607
    fields = ("block_number", "log_index", "timestamp", "transaction_hash")
    return sorted(
        (
            {
                **{key: row[key] for key in fields},
                "from": row["from"]["hash"].lower(),
                "to": row["to"]["hash"].lower(),
                "atoms": int(row["total"]["value"]),
            }
            for row in history["rows"]
            if 19418607 <= row["block_number"] <= 20726531
        ),
        key=lambda row: (row["block_number"], row["log_index"]),
    )


def build_sidecar():
    prior_bytes = PRIOR.read_bytes()
    prior = json.loads(prior_bytes)
    prior_window = prior["original_window"]
    return {
        "r57_evidence_sha256": sha256(prior_bytes).hexdigest(),
        "prior_vote_hist": prior_window["vote_logs"],
        "prior_claim_hist": prior_window["claim_logs"],
        "prior_receipts": {
            tx: {
                key: receipt[key]
                for key in [
                    "blockNumber",
                    "status",
                    "from",
                    "gasUsed",
                    "effectiveGasPrice",
                ]
            }
            for tx, receipt in prior_window["receipts"].items()
        },
        "sweth_sale_receipts": prior["sweth_swap_receipts"],
        "sweth_cow_trace": {
            host: [
                row
                for row in source["result"]
                if row.get("action", {}).get("to") == WALLET
                and int(row["action"].get("value", "0x0"), 16) > 0
            ]
            for host, source in prior["independent_cow_trace_results"].items()
        },
        "lock_states": [
            case["eligibility_witnesses"]["vecrv_lock"]["words"]
            for case in prior["exact_usdc_eligibility"]
        ],
        "additional_receipts": {
            name: {
                host: read(f"{name}_receipt_{host}.json") for host in ("quick", "drpc")
            }
            for name in ("batch", "cow_crv", "withdraw")
        },
        "crv_cow_traces": {
            host: [
                row
                for row in read(f"cow_crv_trace_{host}.json")
                if row.get("action", {}).get("to") == WALLET
                and int(row["action"].get("value", "0x0"), 16) > 0
            ]
            for host in ("quick", "drpc")
        },
        "approvals": read("observed-approval-receipts.json"),
        "sale_balance_witnesses_atoms": {
            "crv": {
                str(h): int(read(f"crv_balance_{h}.json"), 16)
                for h in (19418606, 19706643, 19706644, 20726530, 20726531)
            },
            "zun": {
                str(h): int(read(f"zun_balance_{h}.json"), 16)
                for h in (20234581, 20726530, 20726531)
            },
        },
        "crv_ledger": selected_ledger("crv"),
        "zun_ledger": selected_ledger("zun"),
        "odos_swap_multi_fee_at_prior_block_1e18": int(
            read("odos_fee_at_execution.json"), 16
        ),
        "oracle_prior_block_rounds": read("curve_prior_block_oracles.json"),
        "sources": SOURCES,
    }


def analyze(evidence):
    batch, cow, withdraw = (
        consistent_receipt(evidence["additional_receipts"], key)
        for key in ("batch", "cow_crv", "withdraw")
    )
    assert height(batch) == 20726531 and batch["from"] == WALLET and batch["to"] == ODOS
    owner_payments = {
        tx: r for tx, r in evidence["prior_receipts"].items() if r["from"] == WALLET
    }
    assert (
        len(owner_payments) == 23
        and sum(gas(r) for r in owner_payments.values()) == 74136139713692158
    )
    assert (
        len(evidence["prior_vote_hist"]) == 7
        and len(evidence["prior_claim_hist"]) == 17
    )
    claims = []
    for row in evidence["prior_claim_hist"]:
        token, net, fee, period = words(row["data"])
        assert row["transactionHash"] in evidence["prior_receipts"]
        claims.append(
            (
                f"0x{token:040x}",
                net,
                fee,
                period,
                int(row["blockNumber"], 16),
                row["transactionHash"],
            )
        )
    crv_selected = [row for row in claims if row[0] == CRV]
    crv_total = sum(row[1] for row in crv_selected)
    usdc_direct = sum(row[1] for row in claims if row[0] == USDC)
    zun_selected = sum(row[1] for row in claims if row[0] == ZUN)
    assert (
        len(crv_selected) == 11
        and crv_total == 2208012028495997552801
        and usdc_direct == 110087980
    )
    crv_balances = evidence["sale_balance_witnesses_atoms"]["crv"]
    zun_balances = evidence["sale_balance_witnesses_atoms"]["zun"]
    crv_moves = evidence["crv_ledger"]
    assert len(crv_moves) == 13
    assert {
        (r["transaction_hash"], r["atoms"])
        for r in crv_moves
        if r["from"] == VOTEMARKET and r["to"] == WALLET
    } == {(r[-1], r[1]) for r in crv_selected}
    apr_rewards = sum(r[1] for r in crv_selected if r[-2] < height(cow))
    expected_apr = crv_balances["19418606"] + apr_rewards
    token, sold, bought_eth = matching_payout(cow, evidence["crv_cow_traces"])
    assert (
        token == int(CRV, 16)
        and sold == expected_apr == crv_balances["19706643"]
        and crv_balances["19706644"] == 0
    )
    assert (WALLET, COW, sold) in token_events(cow, CRV)
    sep_crv = crv_total - apr_rewards
    assert (WALLET, EXECUTOR, sep_crv) in token_events(batch, CRV)
    assert sep_crv == crv_balances["20726530"] and crv_balances["20726531"] == 0
    assert {r["transaction_hash"] for r in crv_moves if r["from"] == WALLET} == {
        cow["transactionHash"],
        batch["transactionHash"],
    }
    zun_moves = evidence["zun_ledger"]
    assert len(zun_moves) == 11 and all(
        row["from"] == VOTEMARKET and row["to"] == WALLET for row in zun_moves[:-1]
    )
    assert zun_moves[0]["atoms"] == zun_selected == 145374924938637394222
    zun_batch = sum(row["atoms"] for row in zun_moves[:-1])
    assert (
        zun_batch == zun_balances["20726530"]
        and zun_balances["20234581"] == zun_balances["20726531"] == 0
    )
    assert (WALLET, ZUN_POOL, zun_batch) in token_events(batch, ZUN)
    assert any(
        src == WALLET and dest == QUBY_POOL
        for src, dest, _ in token_events(batch, QUBY)
    )
    (zun_weth,) = [
        x
        for src, dest, x in token_events(batch, WETH)
        if src == ZUN_POOL and dest == MERGE_POOL
    ]
    (quby_weth,) = [
        x
        for src, dest, x in token_events(batch, WETH)
        if src == QUBY_POOL and dest == MERGE_POOL
    ]
    batch_usdc = token_events(batch, USDC)
    (crv_usdc,) = [
        x for src, dest, x in batch_usdc if src == CRV_USDC_SOURCE and dest == EXECUTOR
    ]
    (merged_usdc,) = [
        x
        for src, dest, x in batch_usdc
        if src == MERGED_USDC_SOURCE and dest == EXECUTOR
    ]
    (routed_usdc,) = [
        x for src, dest, x in batch_usdc if src == EXECUTOR and dest == ODOS
    ]
    (claimed_usdc,) = [
        x for src, dest, x in batch_usdc if src == ODOS and dest == WALLET
    ]
    fee_rate = evidence["odos_swap_multi_fee_at_prior_block_1e18"]
    assert fee_rate == 10**14 and routed_usdc == crv_usdc + merged_usdc
    assert claimed_usdc == routed_usdc * (10**18 - fee_rate) // 10**18
    router_fee = routed_usdc - claimed_usdc
    expected_approvals = {
        (CRV, COW_RELAYER),
        (CRV, ODOS),
        (ZUN, ODOS),
        (SWETH, COW_RELAYER),
        (SWETH, PERMIT2),
    }
    approval_cost = 0
    for tx, receipt, _ in evidence["approvals"]:
        assert (
            receipt["transactionHash"] == tx
            and receipt["status"] == "0x1"
            and receipt["from"] == WALLET
        )
        (owner, target, amount) = token_events(receipt, receipt["to"], APPROVAL)[0]
        assert owner == WALLET and amount > 0
        expected_approvals.remove((receipt["to"], target))
        owner_payments[tx] = receipt
        approval_cost += gas(receipt)
    assert not expected_approvals and approval_cost == 4122961711575917
    sweth_a, sweth_b = sorted(evidence["sweth_sale_receipts"].values(), key=height)
    assert sweth_a["from"] != WALLET and sweth_b["from"] == WALLET
    sweth_token, _, sweth_native = matching_payout(sweth_a, evidence["sweth_cow_trace"])
    assert sweth_token == int(SWETH, 16) and sweth_native == 40466402360899653
    (sweth_usdc,) = [x for _, dest, x in token_events(sweth_b, USDC) if dest == WALLET]
    owner_payments.update({r["transactionHash"]: r for r in (sweth_b, batch)})
    assert len(owner_payments) == 30
    amount_lock, _ = evidence["lock_states"][0]
    assert all(row[0] == amount_lock for row in evidence["lock_states"])
    assert (
        withdraw["from"] == WALLET
        and withdraw["to"] == VECRV
        and (VECRV, WALLET, amount_lock) in token_events(withdraw, CRV)
    )
    oracles = evidence["oracle_prior_block_rounds"]
    assert all("error" not in row for row in oracles.values())
    ages = {"eth_usd": 3600, "usdc_usd": 86400, "crv_usd": 86400}
    for row in oracles.values():
        assert all(
            0 <= row["timestamp"] - feed[3] <= ages[key] and feed[1] > 0
            for key, feed in row["feeds"].items()
        )

    def eth_in_usdc(receipt):
        feeds = oracles[str(height(receipt) - 1)]["feeds"]
        return Decimal(feeds["eth_usd"][1]) / Decimal(feeds["usdc_usd"][1])

    with localcontext() as context:
        context.prec = 36
        apr_asset_a = Decimal(bought_eth).scaleb(-18) * apr_rewards / sold
        native_in = Decimal(sweth_native).scaleb(-18) + apr_asset_a
        all_gas_wei = sum(gas(r) for r in owner_payments.values())
        held_cost = Decimal(all_gas_wei).scaleb(-18)
        usd_gas = sum(
            Decimal(gas(r)).scaleb(-18) * eth_in_usdc(r)
            for r in owner_payments.values()
        )
        conservative_stable = Decimal(
            usdc_direct + sweth_usdc + crv_usdc - router_fee
        ).scaleb(-6)
        net_usdc = (
            conservative_stable
            + Decimal(sweth_native).scaleb(-18) * eth_in_usdc(sweth_a)
            + apr_asset_a * eth_in_usdc(cow)
            - usd_gas
        )
        zon_pro_rata = (
            Decimal(zun_selected)
            / zun_batch
            * Decimal(zun_weth)
            / (zun_weth + quby_weth)
            * Decimal(merged_usdc).scaleb(-6)
            * (1 - Decimal(fee_rate).scaleb(-18))
        )
        crv_capital = {
            str(h): str(
                Decimal(amount_lock).scaleb(-18)
                * Decimal(oracles[str(h)]["feeds"]["crv_usd"][1]).scaleb(-8)
            )
            for h in (19418606, 20235181, 20726530, height(withdraw) - 1)
        }
        return {
            "crv_april": {
                "opening_crv": str(Decimal(crv_balances["19418606"]).scaleb(-18)),
                "selected_crv_sold": str(Decimal(apr_rewards).scaleb(-18)),
                "total_crv_sold": str(Decimal(sold).scaleb(-18)),
                "wallet_ETH_total": str(Decimal(bought_eth).scaleb(-18)),
                "share_of_single_fill_eth": str(apr_asset_a),
                "gas_payer": cow["from"],
            },
            "crv_september": {
                "selected_crv_sold": str(Decimal(sep_crv).scaleb(-18)),
                "exact_distinct_branch_usdc_before_router_fee": str(
                    Decimal(crv_usdc).scaleb(-6)
                ),
                "lower_bound_allocating_whole_router_fee_usdc": str(
                    Decimal(crv_usdc - router_fee).scaleb(-6)
                ),
            },
            "zun_september": {
                "original_zun_sold": str(Decimal(zun_selected).scaleb(-18)),
                "batch_zun_sold": str(Decimal(zun_batch).scaleb(-18)),
                "exact_zun_weth_before_merge": str(Decimal(zun_weth).scaleb(-18)),
                "unrelated_quby_weth_before_merge": str(Decimal(quby_weth).scaleb(-18)),
                "merged_usdc_before_router_fee": str(Decimal(merged_usdc).scaleb(-6)),
                "original_lot_proportional_usdc_non_identifying": str(zon_pro_rata),
            },
            "batch": {
                "wallet_usdc": str(Decimal(claimed_usdc).scaleb(-6)),
                "shared_router_fee_usdc": str(Decimal(router_fee).scaleb(-6)),
                "holder_gas_eth": str(Decimal(gas(batch)).scaleb(-18)),
            },
            "conservative_observed_incentive_subtotal": {
                "holder_gas_receipts": len(owner_payments),
                "approval_gas_eth": str(Decimal(approval_cost).scaleb(-18)),
                "all_included_gas_eth": str(held_cost),
                "dated_gas_mark_usdc": str(usd_gas),
                "native_cash_net_eth": str(native_in - held_cost),
                "stable_cash_lower_bound_usdc": str(conservative_stable),
                "dated_incremental_net_usdc_equivalent": str(net_usdc),
            },
            "locked_capital": {
                "crv": str(Decimal(amount_lock).scaleb(-18)),
                "selected_prior_block_marks_usd": crv_capital,
                "withdraw_gas_eth": str(Decimal(gas(withdraw)).scaleb(-18)),
                "withdraw_block": height(withdraw),
            },
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    if args.build:
        evidence = build_sidecar()
        output = analyze(evidence)
        write(EVIDENCE, evidence)
        report = {
            "coverage": [
                [
                    6184,
                    STATUS,
                    "Both CRV and ZUN reward tokens from the prior measured window were fully sold. The combined September Odos payment separates the CRV branch but merges the ZUN and unrelated QUBY branch. A conservative observed cash subtotal excludes ZUN credit and charges known gas and the full shared router fee. The ex-ante rotation rule and full portfolio economics remain unverified.",
                ]
            ],
            "results": [],
            "metrics": output,
            "evidence_file": EVIDENCE,
            "evidence_sha256": sha256((ROOT / EVIDENCE).read_bytes()).hexdigest(),
            "sources": SOURCES,
            "boundaries": {
                "analysis_scope": "March 12–July 4, 2024 observed vote/claim window, with its later directly observed reward conversions through September 11. Later ZUN claims and unrelated QUBY are outside the original economic subtotal.",
                "costs": "Published receipts include 23 paid vote and claim transactions, five holder approvals and two holder-paid swaps. Both CoW solvers paid their own gas. Use prior-block Chainlink ETH/USD divided by USDC/USD for native cash and gas marks. Native ETH and stable USDC amounts remain separate in cash accounting. The September shared aggregate router fee and whole transaction gas are charged to the subtotal conservatively. Unobserved offchain and capital costs remain unmeasured.",
                "allocation": "April sold the full starting CRV inventory and all first-three selected claim lots at one fill price, so the sold quantities share the single observed unit price. September sold all remaining selected CRV and all accrued ZUN at once. ZUN pre-merge WETH is directly observed. An illustrative split of the common ZUN/QUBY route uses exact WETH shares and the original ZUN lot’s token share. It is omitted entirely from the conservative subtotal.",
                "baseline": "A no-vote reference keeping the same pre-existing veCRV lock has zero new vote incentive transfer from these gauges and skips the observed incremental execution gas. This reference cancels shared CRV principal exposure. It does not compare against retaining the prior vote or another dynamic selection, and does not estimate opportunity or funding cost. The original source defines mechanisms without an ex-ante eligible gauge list, selection rule or terminal unwind rule.",
                "collateral": "The same 66,046.619131169069701408 CRV principal was withdrawn in June 2026. Sparse prior-block USD marks illustrate exposure, including 53,749.68 at the first vote and 16,915.47 near the July last claim. Locked principal was not sold in that receipt. The marks cannot support marked drawdown or strategy portfolio metrics.",
            },
        }
        write(REPORT, report)
    report = read(REPORT)
    assert report["coverage"][0][:2] == [6184, STATUS] and report["results"] == []
    assert (
        report["evidence_sha256"] == sha256((ROOT / EVIDENCE).read_bytes()).hexdigest()
    )
    assert analyze(read(EVIDENCE)) == report["metrics"]
    print(
        "Verified CRV and ZUN sales, 30 holder cost receipts, dated marks and separate escrow redemption. Strategy outcome remains pending."
    )


if __name__ == "__main__":
    main()
