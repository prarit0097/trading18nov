import argparse
import hashlib
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPORT = "nonpine-round62-notional-points-6182.json"
SIDECAR = "notional-points-6182-evidence.json"
STATUS = "Protocol history and rules needed"
WALLET = "0x41e02fd871638cb63a640acbfecdce3f26833f03"
PRIOR_WALLET = "0x84fb91bf7c2934d6dc76d94a920f91518803ec04"
VAULT = "0x914255c0c289aea36e378ebb5e28293b5ed278ca"
PROXY = "0x6e7058c91f85e0f6db4fc9da2ca41241f5e4263f"
BALANCER = "0xba12222222228d8ba445958a75a0704d566bf2c8"
REZ = "0x3b50805453023a91a8bf641e279401a0b23fa6f9"
EIGEN = "0xec53bf9167f50cdeb3ae105f56099aaab9061f83"
USDC = "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"
UNISWAP = "0x3fc91a3afd70395cd496c647d5a6cc9d4b2b7fad"
REZ_DISTRIBUTOR = "0x2e1a7ef12d0adeebf6009f0aa964cf686364b01f"
EIGEN_DISTRIBUTOR = "0xc1994a7efddd1a424ff8e7abd0763659119f4fca"
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
APPROVAL = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"

TRANSACTIONS = {
    "entry": (
        "0x93ecd3e602e3a93d4e33b92255bd68e932c41fd734585981d7bfbaa0ca34a005",
        19799538,
        "2024-05-04T21:51:11Z",
        PROXY,
    ),
    "exit": (
        "0x672d0d8625945d38814aa3c685e93a861d523dba6058f093c597489bffd0b230",
        19962182,
        "2024-05-27T15:44:35Z",
        PROXY,
    ),
    "claim": (
        "0xa958748a3c61cf6d761a1536c32c38858d8d4ce74c1050f5fb49556054828d06",
        20555841,
        "2024-08-18T13:34:11Z",
        REZ_DISTRIBUTOR,
    ),
    "approval": (
        "0x9b63813fab9a833d309778263c0f991e1a9a4d1ef8dd9e7bdb5df689e2b8f100",
        20555879,
        "2024-08-18T13:41:47Z",
        REZ,
    ),
    "sale": (
        "0xf455a185d1030c42748efc27bf9ced25a980e37c8f77f51a2d82f1f1a0c8b432",
        20555903,
        "2024-08-18T13:46:35Z",
        UNISWAP,
    ),
}

SOURCES = {
    "catalogue": "https://docs.notional.finance/notional-v3/product-guides/leveraged-points-farming",
    "historical_vault": "https://forum.notional.finance/t/nip-73-increase-max-capacity-on-eth-ezeth-leveraged-vault-mainnet/181",
    "pinned_actions": "https://github.com/notional-finance/contracts-v3/blob/ae20d99ebfb0b14cf7b08421722b85849fb11edf/contracts/external/actions/VaultAccountAction.sol",
    "historical_points_worker": "https://github.com/notional-finance/notional-monorepo/blob/48cbbefde806a90328a316b9715cbcf3e0b32cb6/apps/points/src/calculate-points.ts",
    "renzo_season2": "https://docs.renzoprotocol.com/docs/status-campaigns/renzo-ezpoints-closed/season-2",
    "renzo_referrals": "https://blog.renzoprotocol.com/2024/01/03/introducing-ezpoints/",
    "renzo_claim_archive": "https://web.archive.org/web/20240813222845/https://claim.renzoprotocol.com/",
    "renzo_eigen_terms": "https://docs.renzoprotocol.com/docs/legal/terms-of-service-eigen-claim",
    "eigen_season1": "https://blog.eigenfoundation.org/announcement/",
    "eigen_season2": "https://blog.eigenfoundation.org/claims-s2/",
    "ethereum_token_addresses": "https://docs.renzoprotocol.com/docs/contracts/ethereum-mainnet",
    "blockscout": "https://eth.blockscout.com/api",
    "trace_and_archive": "https://docs-demo.quiknode.pro/",
    "independent_receipts": "https://eth.drpc.org",
}
for tx_name, (tx_hash, *_details) in TRANSACTIONS.items():
    SOURCES[tx_name] = "https://etherscan.io/tx/" + tx_hash

PATHS = {
    "entry": {
        (): "deposit",
        (0, 0, 7): "entered_pool",
        (0, 0, 9, 0, 1): "actual_pool_in",
    },
    "exit": {
        (0, 0, 3, 0, 2, 3): "exit_pool",
        (0, 0, 3, 0, 4): "wallet_redemption",
        (0, 0, 3, 0, 5): "debt_repaid",
    },
}
HEIGHTS = (19799537, 19799538, 19962181, 19962182)


def read(filename):
    return json.loads((ROOT / filename).read_bytes())


def write(filename, body):
    (ROOT / filename).write_text(
        json.dumps(body, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def hash_file(filename):
    return hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()


def address(topic):
    return "0x" + topic[-40:].lower()


def gas_wei(receipt):
    return int(receipt["gasUsed"], 16) * int(receipt["effectiveGasPrice"], 16)


def eth(value):
    return format(Decimal(value).scaleb(-18), ".18f")


def token_movements(receipt, operator, topic0):
    for log in receipt["logs"]:
        if (
            log["address"].lower() == operator
            and len(log["topics"]) == 3
            and log["topics"][0].lower() == topic0
        ):
            yield (
                address(log["topics"][1]),
                address(log["topics"][2]),
                int(log["data"], 16),
            )


def receipt_summary(receipt):
    return {
        key: receipt[key]
        for key in (
            "transactionHash",
            "blockNumber",
            "blockHash",
            "from",
            "to",
            "status",
            "gasUsed",
            "effectiveGasPrice",
            "logs",
        )
    }


def make_evidence():
    tx_sources = {
        "entry": "entry_19799538.source",
        "exit": "exit_19962182.source",
        "claim": "rez_1.source",
        "sale": "rez_0.source",
        "approval": "approval.source",
    }
    probes = read("vault-holder-claim-transfer-probes.json")
    payout_windows = {
        "REZ": {"sender": REZ_DISTRIBUTOR, "prefix": "2024-08-"},
        "EIGEN": {"sender": EIGEN_DISTRIBUTOR, "prefix": "2024-09-"},
    }
    campaign_candidates = {}
    for wallet, token, response in probes:
        assert response.get("next") is None and "error" not in response
        if token in payout_windows:
            window = payout_windows[token]
            relevant = [
                entry
                for entry in response["rows"]
                if entry["sender"] == window["sender"]
                and entry["recipient"] == wallet
                and entry["timestamp"].startswith(window["prefix"])
            ]
            campaign_candidates.setdefault(wallet, {})[token] = relevant
    return {
        "strategy_id": 6182,
        "chain_id": 1,
        "address": WALLET,
        "vault": VAULT,
        "notional_proxy": PROXY,
        "sources": SOURCES,
        "receipt_proof": {
            label: {
                host: receipt_summary(read(f"receipt_{label}_{host}.json"))
                for host in ("quick", "drpc")
            }
            for label in TRANSACTIONS
        },
        "indexed_transactions": {
            label: {
                key: read(filename)[key]
                for key in (
                    "hash",
                    "timestamp",
                    "raw_input",
                    "value",
                    "gas_used",
                    "gas_price",
                )
            }
            for label, filename in tx_sources.items()
        },
        "verified_native_trace_flows": {
            leg: {
                "0"
                if not tuple(row["traceAddress"])
                else "/".join(str(index) for index in row["traceAddress"]): row
                for row in read(f"trace_{leg}.json")
                if tuple(row["traceAddress"]) in PATHS[leg]
            }
            for leg in PATHS
        },
        "historical_position_abi_results": {
            str(height): read(f"position_{height}.json") for height in HEIGHTS
        },
        "native_balance_wei": {
            str(height): int(read(f"wallet_balance_{height}.json"), 16)
            for height in HEIGHTS
        },
        "starting_wallet_public_token_index": {
            "wallet": PRIOR_WALLET,
            "tokens": {
                tok: read(f"{tok}_transfers.source")
                for tok in ("rez", "eigen", "ezeth")
            },
        },
        "common_vault_operators_campaign_season": campaign_candidates,
        "wallet_l2_latest_nonce": {
            chain: int(read(f"nonce_{chain}.json"), 16)
            for chain in ("arb", "base", "linea", "mode", "bnb")
        },
        "context": {
            "eth_mainnet_scope": "Public sender/account transactions and ERC-20 transfers in Ethereum blocks 19,600,000 to 20,400,000 show only this eligible ezETH vault exposure. Other visible vault actions were a separate USDC vault. Incoming, prior holdings or offchain routes can affect wallet-level attribution.",
            "blast_scope": "The archive RPC and index probes did not establish the Blast account history. Zero latest nonces for five other chain accounts rule out signed transactions from this address there, while incoming transfers or sponsored actions may still exist.",
            "campaign_timing": "May position falls in Renzo REZ Season 2. Eigen Season 1 preceded it. EIGEN Season 2 delegated LRT reward payouts to Renzo. The original and alternate wallets have zero indexed direct EIGEN transfers; the selected alternates include other verified positive comparator receipts.",
            "historical_claim": "An August 13 archived public landing page identifies the original claim interface. It did not render position allocation data. No sign-in, wallet connection, eligibility bypass or signing was attempted.",
        },
        "source_hashes": {
            filename: hash_file(filename)
            for filename in (
                "vault-transfer-batch-entry.source",
                "vault-transfer-batch-exit.source",
                "vault-holder-claim-transfer-probes.json",
                "historical_worker.source",
                "eth_txlist.source",
                "eth_tokentx.source",
                "claim-renzo-season2.archived.html",
            )
        },
    }


def calculate(evidence):
    assert (
        evidence["address"] == WALLET
        and evidence["vault"] == VAULT
        and evidence["notional_proxy"] == PROXY
    )
    receipts = {}
    for label, (tx_hash, block, timestamp, recipient) in TRANSACTIONS.items():
        original, independent = (
            evidence["receipt_proof"][label][src] for src in ("quick", "drpc")
        )
        assert original["transactionHash"].lower() == tx_hash
        assert (
            original["from"].lower() == WALLET and original["to"].lower() == recipient
        )
        assert original["status"] == "0x1" and int(original["blockNumber"], 16) == block
        for field in original:
            if field != "logs":
                assert original[field].lower() == independent[field].lower(), (
                    label,
                    field,
                )
        log_identity = lambda row: (
            row["address"].lower(),
            tuple(row["topics"]),
            row["data"],
            int(row["logIndex"], 16),
        )
        assert list(map(log_identity, original["logs"])) == list(
            map(log_identity, independent["logs"])
        ), label
        indexed = evidence["indexed_transactions"][label]
        assert (
            indexed["hash"] == tx_hash
            and indexed["timestamp"].replace(".000000", "") == timestamp
        )
        assert int(indexed["gas_used"]) * int(indexed["gas_price"]) == gas_wei(original)
        receipts[label] = original
    for height, has_position in zip(HEIGHTS, (False, True, True, False), strict=True):
        payload = evidence["historical_position_abi_results"][str(height)]
        words = [int(payload[i : i + 64], 16) for i in range(2, len(payload), 64)]
        assert words[:3] == (
            [2**256 - 3_853_511_833, 1718496000, 4_887_916_888]
            if has_position
            else [0, 0, 0]
        ), (height, words)
        assert words[3] == int(WALLET, 16)
    funds = {}
    recipient_by_leg = {
        "deposit": PROXY,
        "entered_pool": VAULT,
        "actual_pool_in": BALANCER,
        "exit_pool": VAULT,
        "wallet_redemption": WALLET,
        "debt_repaid": PROXY,
    }
    for group, labels in PATHS.items():
        for trace, name in labels.items():
            path = "0" if not trace else "/".join(str(index) for index in trace)
            result = evidence["verified_native_trace_flows"][group][path]
            assert tuple(result["traceAddress"]) == trace and not result.get("error")
            assert result["action"]["to"].lower() == recipient_by_leg[name]
            funds[name] = int(result["action"]["value"], 16)
    assert funds["entered_pool"] == funds.pop("actual_pool_in")
    assert funds["exit_pool"] == funds["wallet_redemption"] + funds["debt_repaid"]
    funds["net_borrow_proceeds"] = funds["entered_pool"] - funds["deposit"]
    funds["financing_cost"] = funds["debt_repaid"] - funds["net_borrow_proceeds"]
    funds["pool_net_change"] = funds["exit_pool"] - funds["entered_pool"]
    funds["pre_gas_cash_pnl"] = funds["wallet_redemption"] - funds["deposit"]
    assert (
        funds["pre_gas_cash_pnl"] == funds["pool_net_change"] - funds["financing_cost"]
    )
    funds["opening_gas"] = gas_wei(receipts["entry"])
    funds["closing_gas"] = gas_wei(receipts["exit"])
    funds["pre_rewards_net_cash_pnl"] = (
        funds["pre_gas_cash_pnl"] - funds["opening_gas"] - funds["closing_gas"]
    )
    native = evidence["native_balance_wei"]
    assert (
        native["19799538"] - native["19799537"]
        == -funds["deposit"] - funds["opening_gas"]
    )
    assert (
        native["19962182"] - native["19962181"]
        == funds["wallet_redemption"] - funds["closing_gas"]
    )
    rez_credits = list(token_movements(receipts["claim"], REZ, TRANSFER))
    assert rez_credits == [(REZ_DISTRIBUTOR, WALLET, 9783270000000000000000)]
    assert list(token_movements(receipts["approval"], REZ, APPROVAL)) == [
        (WALLET, "0x000000000022d473030f116ddee9f6b43ac78ba3", 2**256 - 1)
    ]
    direct_rez_debits = [
        amount
        for sender, receiver, amount in token_movements(receipts["sale"], REZ, TRANSFER)
        if sender == WALLET
    ]
    assert direct_rez_debits == [rez_credits[0][2]]
    usdc = list(token_movements(receipts["sale"], USDC, TRANSFER))
    wallet_usdc_raw = sum(value for _sender, dest, value in usdc if dest == WALLET)
    routed_usdc_raw = sum(value for _sender, dest, value in usdc if dest == UNISWAP)
    assert wallet_usdc_raw == 444876876 and routed_usdc_raw == 445991855
    assert all(
        data == {"items": [], "next_page_params": None}
        for data in evidence["starting_wallet_public_token_index"]["tokens"].values()
    )
    candidates = evidence["common_vault_operators_campaign_season"]
    assert len(candidates) == 7 and all(
        value == 0 for value in evidence["wallet_l2_latest_nonce"].values()
    )
    assert sum(bool(group["REZ"]) for group in candidates.values()) == 4
    assert sum(bool(group["EIGEN"]) for group in candidates.values()) == 3
    assert (
        not candidates[WALLET]["EIGEN"]
        and int(candidates[WALLET]["REZ"][0]["raw"]) == rez_credits[0][2]
    )
    cashflow = {label: eth(amount) for label, amount in funds.items()}
    wallet_reward = {
        "REZ_claimed_and_sold": format(Decimal(rez_credits[0][2]).scaleb(-18), ".2f"),
        "USDC_wallet_proceeds": str(Decimal(wallet_usdc_raw).scaleb(-6)),
        "USDC_embedded_router_fee": str(
            Decimal(routed_usdc_raw - wallet_usdc_raw).scaleb(-6)
        ),
        "gas_eth": {
            label: eth(gas_wei(receipts[label]))
            for label in ("claim", "approval", "sale")
        },
        "total_gas_eth": eth(
            sum(gas_wei(receipts[label]) for label in ("claim", "approval", "sale"))
        ),
        "attributable_REZ_from_this_position": None,
        "attributable_EIGEN_from_this_position": None,
    }
    return cashflow, wallet_reward


def build():
    evidence = make_evidence()
    cashflow, reward = calculate(evidence)
    write(SIDECAR, evidence)
    report = {
        "coverage": [
            [
                6182,
                STATUS,
                "Second public Notional ETH/ezETH position closed at +0.054088979086991414 ETH after financing and gas before points. The same wallet later sold 9,783.27 claimed REZ for 444.876876 USDC after the embedded router fee, with 0.000695802796505286 ETH paid in claim/approval/sale gas. The signed claim shows wallet-level rewards. The season data do not apportion rewards to this position, so a position-attributable all-in result remains unresolved.",
            ]
        ],
        "results": [],
        "original_sample": {
            "wallet": PRIOR_WALLET,
            "cash_pnl_eth_after_gas_before_points": "-0.053515352693183500",
            "direct_REZ_or_EIGEN_transfers_observed": 0,
        },
        "alternative": {
            "wallet": WALLET,
            "vault": VAULT,
            "entry": SOURCES["entry"],
            "exit": SOURCES["exit"],
            "cashflow_eth": cashflow,
        },
        "wallet_reward_proceeds": reward,
        "cohort_screen": {
            "operators_in_both_indexed_vault_actions": 7,
            "operators_with_August_REZ_distributor_receipts": 4,
            "operators_with_September_EIGEN_distributor_receipts": 3,
            "scope": "Overlap screen only. An operator in both event types can have multiple holds or a partial unwind. Only the separate 0x41e0 position was fully reconciled here.",
        },
        "attribution_gap": "The active Notional worker establishes effective exposure by wallet, vault and block. The public distributor claim and sale establish token allocation and proceeds by wallet. Renzo can combine different deployments, wallet exposure, campaign boosts and referral credits. An authoritative dated position/feed-level allocation or audited unique-origin proof is needed before assigning any realized rewards to this Notional position.",
        "evidence_file": SIDECAR,
        "evidence_sha256": hash_file(SIDECAR),
        "sources": SOURCES,
    }
    write(REPORT, report)


def verify():
    report = read(REPORT)
    evidence = read(SIDECAR)
    assert report["coverage"][0][:2] == [6182, STATUS] and report["results"] == []
    assert report["evidence_sha256"] == hash_file(SIDECAR)
    cashflow, rewards = calculate(evidence)
    assert report["alternative"]["cashflow_eth"] == cashflow
    assert report["wallet_reward_proceeds"] == rewards
    assert cashflow["pre_rewards_net_cash_pnl"] == "0.054088979086991414"
    assert rewards["total_gas_eth"] == "0.000695802796505286"
    print(
        "Verified 5 matching receipt pairs, 4 historical states, native balances and REZ claim / sale. Exact reward attribution remains pending."
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--build", action="store_true")
    if parser.parse_args().build:
        build()
    verify()
