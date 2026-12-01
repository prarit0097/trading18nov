from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

GAMMA_PATH = Path("gammaswap-loan-witnesses-6171.json")
AERO_PATH = Path("aerodrome-lp-witnesses-6171.json")
PROOF = Path("gammaswap-6171-component-evidence.json")
REPORT = Path("nonpine-round58-gammaswap-6171.json")
SOURCE = "https://academy.gammaswap.com/chapter-4-how-to-hedge-il-full-range"
GAMMA = "0x92a1359deb752765ccccb37995a428fe64e7fa5f"
AERO = "0xcdac0d6c6c59727a65f871236188350531885c43"
GAUGE = "0x519bbd1dd8c6a94c46080e24f316c14ee758c025"
DELTASWAP = "0xe5ca910f564e7a3ee1ca7a4d9e0d83e0e5dbdd02"
POS_MANAGER = "0x7135ba051fcba0d3bde77add0601d8b69c91ece1"
GM_FACTORY = "0xfd513630f697a9c1731f196185fb9eba6eaac20b"
WETH = "0x4200000000000000000000000000000000000006"
USDC = "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"
RECEIPT_FIELDS = (
    "transactionHash",
    "blockHash",
    "blockNumber",
    "from",
    "to",
    "status",
    "gasUsed",
    "effectiveGasPrice",
    "l1Fee",
    "transactionIndex",
)
LOG_FIELDS = ("address", "data", "topics", "logIndex", "transactionHash")
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def capture(r, wallet):
    tagged = wallet[2:]
    logs = [
        {k: l[k] for k in LOG_FIELDS}
        for l in r["logs"]
        if l["address"] in (GAMMA, AERO, POS_MANAGER, DELTASWAP)
        or (
            l["address"] in (WETH, USDC)
            and (
                len(l["topics"]) < 3
                or any(x.endswith(tagged) for x in l["topics"][1:3])
            )
        )
    ]
    return {**{k: r[k] for k in RECEIPT_FIELDS}, "logs": logs}


def compact_loan(e, heads):
    d = {
        "initial_loan_number": e["survey"],
        "block": e["block"],
        "timestamp": e["time"],
        "owner": e["wallet"],
        "token_id": str(e["token_id"]),
        "pre_open_counter": heads[str(e["survey"])]["count_no"] - 1,
        "kind": e["kind"],
        "initiating_ratio": e["initiating_ratio"],
        "loan_events": e["modes"],
        "historical_lp_holdings": e["verified_state_calls"],
        "open": {k: e[k] for k in ("receipt_event", "open_state")},
    }
    d["open"]["receipt"] = capture(e["receipt"], e["wallet"])
    d["open"]["alternate_receipt"] = capture(e["alternate_receipt"], e["wallet"])
    d["open"]["transaction_input"] = e["tx"]["input"]
    if "terminal" in e:
        t = e["terminal"]
        d["close"] = {
            k: t[k]
            for k in ("events", "prior", "receipt_event", "event_block_timestamp")
        }
        d["close"]["receipt"] = capture(t["receipt"], e["wallet"])
        d["close"]["alternate_receipt"] = capture(t["alternate_receipt"], e["wallet"])
        d["isolated_component_checks"] = e["isolated_component_checks"]
        d["isolated_component_summary"] = e["isolated_component_summary"]
    return d


def compact_lp(e):
    return {
        "owner": e["wallet"],
        "legs": [
            {
                **{
                    k: v
                    for k, v in l.items()
                    if k not in ("receipt", "alternate_receipt", "transaction")
                },
                "receipt": capture(l["receipt"], e["wallet"]),
                "alternate_receipt": capture(l["alternate_receipt"], e["wallet"]),
            }
            for l in e["legs"]
        ],
    }


def recorded_fee(r):
    return int(r["gasUsed"], 16) * int(r["effectiveGasPrice"], 16) + int(r["l1Fee"], 16)


def amount_flow(r, owner, token):
    return sum(
        int(l["data"], 16)
        * (
            (l["topics"][2][-40:] == owner[-40:])
            - (l["topics"][1][-40:] == owner[-40:])
        )
        for l in r["logs"]
        if l["address"] == token
        and l["topics"][0] == TRANSFER
        and len(l["topics"]) == 3
    )


def verify(proof, report):
    loans = proof["first_eight_gamma_loans"]
    canonical = sorted(
        l["initial_loan_number"]
        for l in loans
        if l["kind"] == "Canonical zero-ratio straddle"
    )
    assert canonical == [2, 4, 6, 7]
    assert [l["initial_loan_number"] for l in loans] == list(range(1, 9))
    assert [l["block"] for l in loans] == sorted({l["block"] for l in loans})

    for case in loans:
        owner = case["owner"]
        for snap in case["historical_lp_holdings"].values():
            assert snap["aero_lp"] == snap["aero_gauge"] == 0
        for leg_name in ("open", "close"):
            if leg_name not in case:
                continue
            leg = case[leg_name]
            assert leg["receipt"] == leg["alternate_receipt"]
            assert leg["receipt"]["from"] == owner and leg["receipt"]["status"] == "0x1"
        if "close" in case:
            checks = case["isolated_component_checks"]
            for leg, check in zip((case["open"], case["close"]), checks):
                rec = leg["receipt"]
                assert [amount_flow(rec, owner, t) for t in (WETH, USDC)] == check[
                    "wallet_token_flows_raw"
                ]
                assert recorded_fee(rec) == check["gas_paid_wei"]
                assert (
                    check["wallet_native_balances"][0]
                    - check["wallet_native_balances"][1]
                    == check["gas_paid_wei"]
                )
            principal = case["open"]["open_state"]["initLiquidity"]
            assert (
                checks[1]["debt_invariant_raw"]
                >= case["open"]["open_state"]["liquidity"]
                >= principal
                > 0
            )
    holders = {l["owner"] for l in loans}
    for case in proof["contemporaneous_aerodrome_round_trips"]:
        owner = case["owner"]
        assert owner not in holders
        opened, closed = case["legs"]
        assert opened["share_before"] == closed["share_after"] == 0
        assert opened["share_after"] == closed["share_before"] > 0
        for check in (opened, closed):
            rec = check["receipt"]
            assert (
                rec == check["alternate_receipt"]
                and rec["from"] == owner
                and rec["status"] == "0x1"
            )
            assert recorded_fee(rec) == check["gas_all_wei"]
            assert [
                check["native_after"] - check["native_before"] + check["gas_all_wei"],
                amount_flow(rec, owner, WETH),
                amount_flow(rec, owner, USDC),
            ] == check["wallet_amounts"]
    assert len(proof["contemporaneous_aerodrome_round_trips"]) == 2
    assert report["coverage"][0][0] == 6171 and not report["results"]
    assert report["evidence"]["sha256"] == sha(PROOF)
    print(
        "Verified first eight GammaSwap openings, six closing repayments, four canonical straddles, two isolated LP lifecycles, 18 dual-provider receipts, and no matched portfolio result."
    )


def build():
    gamma = read(GAMMA_PATH)
    lp = read(AERO_PATH)
    heads = read(Path("first-loan-events.json"))
    proof = {
        "schema": "public GammaSwap and Aerodrome component witnesses",
        "chain_id": 8453,
        "sources": [
            SOURCE,
            "https://github.com/gammaswap/v1-subgraph/blob/cc40cd0a82ad38a965875619f7e666da43947646/networks/base.json",
            "https://github.com/gammaswap/v1-core/tree/2312d0e528042c506de8e93db246b45245ebf8e8",
            "https://github.com/gammaswap/v1-periphery/tree/67743673ff69d85b08d11eb375b7c1361990b4ee",
            "https://github.com/aerodrome-finance/contracts/blob/main/README.md",
        ],
        "contracts": {
            "gammaswap_factory": GM_FACTORY,
            "gammaswap_pool": GAMMA,
            "gammaswap_position_manager": POS_MANAGER,
            "deltaswap_cfmm": DELTASWAP,
            "aerodrome_volatile_pair": AERO,
            "aerodrome_gauge": GAUGE,
            "weth": WETH,
            "usdc": USDC,
        },
        "receipt_providers": [
            "https://base.gateway.tenderly.co",
            "https://base.drpc.org",
        ],
        "observed_gamma_loan_counter": {"block": 64534000, "count": 449},
        "small_sample_rule": "First eight loan creations on this specifically bound Base GammaPool, located by transitions of its monotone creation counter. Two complete Aerodrome direct LP round trips in the bounded 26617000–26638999 scan were selected by matching exact minted shares, owner, burn and historical wallet balances.",
        "first_eight_gamma_loans": [compact_loan(e, heads) for e in gamma],
        "contemporaneous_aerodrome_round_trips": [compact_lp(e) for e in lp],
        "raw_full_receipt_sidecar_hashes": {
            p.name: sha(p) for p in (GAMMA_PATH, AERO_PATH)
        },
    }
    write(PROOF, proof)
    report = {
        "schema": "Verified historical components with combined strategy unresolved",
        "coverage": [
            [
                6171,
                "Pending · GammaSwap straddle and Aerodrome LP verified separately",
                "Decoded the first eight WETH/USDC GammaSwap loans, including four zero-ratio straddles with full terminal repayments, and two complete Aerodrome Basic Volatile LP round trips. The identified borrow owners had zero direct exact-pool LP shares and zero official gauge shares immediately before each opening and each of the six checked terminal exits. The two isolated LP owners differ from all eight borrowers. No matched capital, sized and held concurrently with the hedge, or same-portfolio settlement has been identified.",
            ]
        ],
        "results": [],
        "strategy_source": SOURCE,
        "recipe": "Pair an Aerodrome Basic Volatile WETH/USDC full-range liquidity position with an equal-notional, canonical no-rebalance GammaSwap straddle in WETH/USDC. Select an LTV with an adequate time buffer. The publisher gives worked example rates and a time-to-liquidation estimate rather than historical fees or specific executed transaction hashes.",
        "network": "Base mainnet",
        "assessed_loan_numbers": [1, 2, 3, 4, 5, 6, 7, 8],
        "canonical_straddle_numbers": [2, 4, 6, 7],
        "internally_rebalanced_numbers": [3, 5],
        "externally_rebalanced_numbers": [1, 8],
        "counts": {
            "loan_openings": 8,
            "loan_closing_repayments": 6,
            "isolated_lp_round_trips": 2,
            "matching_portfolios": 0,
            "dual_provider_receipts": 18,
        },
        "first_last_canonical_straddle_event_utc": [
            datetime.fromtimestamp(gamma[1]["time"], UTC).isoformat(),
            datetime.fromtimestamp(
                max(
                    g["terminal"]["event_block_timestamp"]
                    for g in gamma
                    if "terminal" in g
                ),
                UTC,
            ).isoformat(),
        ],
        "fee_scope": "The sidecar records Base L2 gas plus L1 receipt fees for the observed actions and actual per-loan borrow or settlement invariants. Earlier authorization gas and later Aerodrome fee claims were outside the measured direct receipts. Aerodrome fee amounts shown in the sidecar are historical claimable balances and are excluded from paid cash flows. The optional component valuation uses an indicative pre-exit Aerodrome WETH/USDC reserve ratio. Combined strategy win rate, P&L and drawdown require a matched portfolio and are unset.",
        "remaining_scope": "Find a verifiable overlapping LP share balance tied to an equal-notional compatible GammaSwap loan owner or common verifiable custody, bind same-portfolio entry, financing, fees/rebalances and both eventual exits. Direct ownership in the bounded sample does not exclude third-party vault custody, other wallets or later positions.",
        "evidence": {
            "file": PROOF.name,
            "sha256": sha(PROOF),
            "verifier": "verify_gammaswap6171.py",
        },
    }
    write(REPORT, report)


if __name__ == "__main__":
    import sys

    if "--build" in sys.argv:
        build()
    verify(read(PROOF), read(REPORT))
