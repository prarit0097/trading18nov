from __future__ import annotations

import hashlib
import json
import struct
import sys
from decimal import Decimal
from pathlib import Path

BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
EVIDENCE = Path("meteora-6157-bid-ask-evidence.json")
REPORT = Path("nonpine-round59-meteora-bid-ask-6157.json")
PROGRAM = "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo"
POOL = "HDhWhQCBrSh9xNWmNtsTi86eWj3yCoEiaRodjgNydo1b"
POSITION = "BxgH7m9asMmuH2wPyAfti2rzhHp1zpEu2jbcGb2R7QiF"
OWNER = "3yMbgQH5PKPHHLko16EEA9Madm5nZiYMmHLf766TvUW4"
PAYER = "HAWK3BVnwptKRFYfVoVGhBc2TYxpyG9jmAbkHeW9tyKE"
RENT = "dche7M2764e8AxNihBdn7uffVzZvTBNeL8x4LZg5E2c"
BTC = "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij"
SOL = "So11111111111111111111111111111111111111112"
SPL = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
SOURCE = "https://github.com/MeteoraAg/docs/blob/d0ad649d8fca2a77cc5d79395d1a4082c33c0a0f/user-guides/how-to-use-dlmm/dynamic-terminal.mdx"
RECEIPT_SEEDS = ["2Uc8ZSELxk1Q", "3UMQdACyYk9r", "4KpxebmvQoXJ"]
EVENT_TAG = bytes.fromhex("e445a52e51cb9a1d")


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, payload):
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def b58(text):
    n = 0
    for ch in text:
        n = n * 58 + BASE58.index(ch)
    return b"\x00" * (len(text) - len(text.lstrip("1"))) + n.to_bytes(
        (n.bit_length() + 7) // 8, "big"
    )


def disc(kind, name):
    return hashlib.sha256(f"{kind}:{name}".encode()).digest()[:8]


def tx_keys(tx):
    message = tx["transaction"]["message"]
    loaded = tx["meta"]["loadedAddresses"]
    return message["accountKeys"] + loaded["writable"] + loaded["readonly"]


def instructions(tx, program):
    keys = tx_keys(tx)
    msg = tx["transaction"]["message"]
    inner = [
        leg for item in tx["meta"]["innerInstructions"] for leg in item["instructions"]
    ]
    return [
        (b58(item["data"]), [keys[i] for i in item["accounts"]])
        for item in msg["instructions"] + inner
        if keys[item["programIdIndex"]] == program
    ]


def exact_instruction(tx, function, position_index):
    d = disc("global", function)
    selected = [
        (data[8:], accounts)
        for data, accounts in instructions(tx, PROGRAM)
        if data[:8] == d and accounts[position_index] == POSITION
    ]
    [answer] = selected
    return answer


def related_event(tx, event, position_index):
    prefix = EVENT_TAG + disc("event", event)
    raw = b58(POSITION)
    selected = [
        data[16:]
        for data, _ in instructions(tx, PROGRAM)
        if data[:16] == prefix
        and data[16 + position_index * 32 : 16 + (position_index + 1) * 32] == raw
    ]
    [answer] = selected
    return answer


def owner_delta(tx, meta_label, mint):
    m = tx["meta"]

    def sum_balances(leg):
        return sum(
            int(x["uiTokenAmount"]["amount"])
            for x in m[leg]
            if x["owner"] == OWNER and x["mint"] == mint
        )

    return sum_balances("post" + meta_label) - sum_balances("pre" + meta_label)


def account_delta(tx, account):
    keys = tx_keys(tx)
    idx = keys.index(account)
    m = tx["meta"]
    return m["preBalances"][idx], m["postBalances"][idx]


def audit(p):
    rpcs = p["solana_rpc_witnesses"]
    [open_tx, pay_tx, close_tx] = [x["solana_public"] for x in rpcs]
    for bundle in rpcs:
        t = bundle["solana_public"]
        assert t == bundle["quicknode_demo"]
        assert t["meta"]["err"] is None and tx_keys(t)[0] == PAYER
        assert account_delta(t, OWNER) == (6124800, 6124800)
    a, b = (
        p["complete_signature_histories"]["solana_public"],
        p["complete_signature_histories"]["quicknode_demo"],
    )
    assert [(x["slot"], x["signature"], x["err"]) for x in a] == [
        (x["slot"], x["signature"], x["err"]) for x in b
    ]
    assert [x["signature"] for x in a] == [
        t["transaction"]["signatures"][0] for t in (close_tx, pay_tx, open_tx)
    ]

    data, accounts = exact_instruction(open_tx, "initialize_position", 1)
    assert accounts[:4] == [RENT, POSITION, POOL, OWNER]
    lower_bin, width = struct.unpack("<ii", data)
    assert (lower_bin, width) == (45836, 41)
    create = related_event(open_tx, "PositionCreate", 1)
    assert create == b58(POOL) + b58(POSITION) + b58(OWNER)
    data, accounts = exact_instruction(open_tx, "add_liquidity_by_strategy2", 0)
    assert accounts[:2] == [POSITION, POOL] and accounts[7:10] == [BTC, SOL, OWNER]
    assert struct.unpack_from("<QQiiiiB", data) == (
        7,
        4761634607,
        45876,
        3,
        45836,
        45876,
        8,
    )
    add = related_event(open_tx, "AddLiquidity", 2)
    assert add[:96] == b58(POOL) + b58(OWNER) + b58(POSITION)
    assert struct.unpack_from("<QQi", add, 96) == (0, 4761634587, 45876)
    assert [owner_delta(open_tx, "TokenBalances", m) for m in (BTC, SOL)] == [
        0,
        -4761634587,
    ]

    data, accounts = exact_instruction(pay_tx, "remove_liquidity_by_range2", 0)
    assert accounts[:2] == [POSITION, POOL] and accounts[7:10] == [BTC, SOL, OWNER]
    assert struct.unpack_from("<iiH", data) == (45836, 45876, 10000)
    removed = related_event(pay_tx, "RemoveLiquidity", 2)
    assert removed[:96] == b58(POOL) + b58(OWNER) + b58(POSITION)
    assert struct.unpack_from("<QQi", removed, 96) == (0, 4761635978, 45880)
    data, accounts = exact_instruction(pay_tx, "claim_fee2", 1)
    assert accounts[:3] == [POOL, POSITION, OWNER]
    assert struct.unpack_from("<ii", data) == (45836, 45876)
    claimed = related_event(pay_tx, "ClaimFee2", 1)
    claim2_legacy = related_event(pay_tx, "ClaimFee", 1)
    assert claimed[:96] == b58(POOL) + b58(POSITION) + b58(OWNER)
    assert struct.unpack_from("<QQi", claimed, 96) == (10, 116012, 45880)
    assert (
        claimed[:-4] == claim2_legacy
    )  # One payout is emitted twice for compatibility.
    assert [owner_delta(pay_tx, "TokenBalances", m) for m in (BTC, SOL)] == [
        10,
        4761742710,
    ]
    automation_recipient = "9GGQjMqqkjPTVsyPrfrVEycGr95j4rbjdtPgHBX5vzPP"
    debits = [
        (struct.unpack_from("<Q", raw, 1)[0], acc)
        for raw, acc in instructions(pay_tx, SPL)
        if raw[0] == 12
        and acc[1] == SOL
        and acc[2] == automation_recipient
        and acc[3] == OWNER
    ]
    assert len(debits) == 1 and debits[0][0] == 9280
    assert 4761635978 + 116012 - debits[0][0] == 4761742710

    _, accounts = exact_instruction(close_tx, "close_position2", 0)
    assert accounts[:3] == [POSITION, OWNER, RENT]
    assert related_event(close_tx, "PositionClose", 0) == b58(POSITION) + b58(OWNER)
    assert [account_delta(t, POSITION) for t in (open_tx, pay_tx, close_tx)] == [
        (0, 57406080),
        (57406080, 57406080),
        (57406080, 0),
    ]
    assert [t["meta"]["fee"] for t in (open_tx, pay_tx, close_tx)] == [
        15387,
        10603,
        15398,
    ]
    assert (
        close_tx["slot"] == pay_tx["slot"] == 425532916 and open_tx["slot"] == 425523773
    )
    assert close_tx["blockTime"] - open_tx["blockTime"] == 3638

    api = {e["eventType"]: e for e in p["meteora_position_events"]["events"]}
    opening, removal, fee = [api[k] for k in ("add", "remove", "claim_fee")]
    assert all(
        e["positionAddress"] == POSITION
        and e["userAddress"] == OWNER
        and e["poolAddress"] == POOL
        for e in api.values()
    )
    assert [
        tuple(Decimal(e[v]) for v in ("amountX", "amountY"))
        for e in (opening, removal, fee)
    ] == [
        (Decimal(0), Decimal("4.761634587")),
        (Decimal(0), Decimal("4.761635978")),
        (Decimal("0.0000001"), Decimal("0.000116012")),
    ]
    assert opening["signature"] == open_tx["transaction"]["signatures"][0]
    assert (
        removal["signature"]
        == fee["signature"]
        == pay_tx["transaction"]["signatures"][0]
    )
    assert (
        p["meteora_closed_pnl"]["positionAddress"] == POSITION
        and p["meteora_closed_pnl"]["isClosed"]
    )
    assert (
        p["pool_metadata"]["token_x"]["address"] == BTC
        and p["pool_metadata"]["token_y"]["address"] == SOL
    )
    assert p["pool_metadata"]["pool_config"]["bin_step"] == 2

    original_usd, withdrawn_usd, fee_usd = [
        Decimal(e["totalUsd"]) for e in (opening, removal, fee)
    ]
    sol_entry, sol_exit = [
        Decimal(e["amountYUsd"]) / Decimal(e["amountY"]) for e in (opening, removal)
    ]
    sponsor_usd = (
        Decimal(15387) * sol_entry + Decimal(10603 + 15398) * sol_exit
    ) / Decimal(1_000_000_000)
    automation_usd = Decimal(9280) * sol_exit / Decimal(1_000_000_000)
    quote = Decimal("1.0002") ** 45880 / Decimal(10)
    result = {
        "principal_difference_wsol_lamports": 1391,
        "actual_claimed_fee_wsol_lamports": 116012,
        "actual_claimed_fee_cbbtc_satoshis": 10,
        "wallet_gross_wsol_lamports": 117403,
        "wallet_automation_fee_wsol_lamports": 9280,
        "automation_fee_payout_token_account": automation_recipient,
        "wallet_retained_wsol_lamports_after_automation": 108123,
        "wallet_solana_network_fee_lamports": 0,
        "a_full_network_fee_sensitivity_lamports": 41388,
        "wallet_wsol_lamports_after_full_network_fee_sensitivity": 66735,
        "exit_active_bin_sol_per_cbbtc": str(quote),
        "gross_sol_reference_including_retained_btc_fee": str(
            Decimal("0.000117403") + Decimal("0.0000001") * quote
        ),
        "net_sol_reference_after_full_network_fee_sensitivity": str(
            Decimal("0.000066735") + Decimal("0.0000001") * quote
        ),
        "funded_value_usd_at_meteora_event_prices": str(original_usd),
        "withdraw_minus_add_usd_at_meteora_event_prices": str(
            withdrawn_usd - original_usd
        ),
        "earned_fee_usd_at_meteora_event_prices": str(fee_usd),
        "gross_usd_at_meteora_event_prices": str(
            withdrawn_usd - original_usd + fee_usd
        ),
        "automation_fee_usd_at_meteora_event_prices": str(automation_usd),
        "owner_result_usd_at_meteora_event_prices": str(
            withdrawn_usd - original_usd + fee_usd - automation_usd
        ),
        "conservative_all_network_fee_usd_at_meteora_event_prices": str(sponsor_usd),
        "all_in_usd_at_meteora_event_prices": str(
            withdrawn_usd - original_usd + fee_usd - automation_usd - sponsor_usd
        ),
    }
    return result


def independent_usd_reference(proof):
    instruments = {
        "open_sol": "SOL-USD",
        "exit_sol": "SOL-USD",
        "exit_btc": "BTC-USD",
    }
    prices = {}
    witness = {}
    for key, product in instruments.items():
        packet = proof["independent_price_inputs"][key]
        assert (
            packet["url"]
            == f"https://api.exchange.coinbase.com/products/{product}/candles"
        )
        assert packet["params"]["granularity"] == 60
        leg = proof["solana_rpc_witnesses"][0 if key == "open_sol" else 1][
            "solana_public"
        ]
        time = leg["blockTime"]
        bar = max(
            (bar for bar in packet["data"] if bar[0] + 60 <= time),
            key=lambda bar: bar[0],
        )
        end = bar[0] + 60
        assert 0 <= time - end < 60
        assert bar[1] <= bar[4] <= bar[2] and bar[5] > 0
        prices[key] = Decimal(str(bar[4]))
        witness[key] = {
            "product": product,
            "bar_starts": bar[0],
            "bar_finished": end,
            "position_event": time,
            "usd_close": str(prices[key]),
        }
    entry, exit, btc = (prices[k] for k in ("open_sol", "exit_sol", "exit_btc"))
    lamports = Decimal(1_000_000_000)
    sats = Decimal(100_000_000)
    funded = Decimal(4761634587) * entry / lamports
    payout = Decimal(4761635978) * exit / lamports
    claimed = Decimal(116012) * exit / lamports + Decimal(10) * btc / sats
    automation = Decimal(9280) * exit / lamports
    sponsor = (Decimal(15387) * entry + Decimal(10603 + 15398) * exit) / lamports
    gross = payout + claimed - funded
    return {
        "closed_price_witnesses": witness,
        "funded_usd": str(funded),
        "principal_only_pnl_usd": str(payout - funded),
        "claimed_lp_fees_usd": str(claimed),
        "gross_before_automation_and_network_usd": str(gross),
        "actual_owner_automation_fee_usd": str(automation),
        "owner_net_usd_mark": str(gross - automation),
        "sponsor_network_fee_upper_bound_usd": str(sponsor),
        "conservative_all_in_net_usd_mark": str(gross - automation - sponsor),
        "observed_marked_drawdown_usd": None,
    }


def build():
    anchor = read("hf-position-BxgH7m9a.json")
    out = {
        "schema": "closed Meteora DLMM Bid-Ask position audit",
        "position": POSITION,
        "closed_position_only": True,
        "sources": [
            SOURCE,
            "https://github.com/MeteoraAg/dlmm-sdk/blob/1532e540db41ac405dbf4c5bb2ddfceaa1f98ff1/idls/dlmm.json",
            "https://www.coinbase.com/en-gb/cbbtc",
            "https://huggingface.co/datasets/DataStore/meteora-dlmm-historical-data",
            "https://docs.meteora.ag/developer-guides/dlmm/api-reference/overview",
        ],
        "pool_metadata": anchor["pool"],
        "meteora_position_events": anchor["position_event_data"][0],
        "meteora_closed_pnl": read("bidask-position-pnl.json")[0],
        "receipt_providers": [
            "https://api.mainnet-beta.solana.com",
            "https://docs-demo.solana-mainnet.quiknode.pro/",
        ],
        "complete_signature_histories": {
            "solana_public": read("bidask-signs-0.json"),
            "quicknode_demo": read("bidask-signs-2.json"),
        },
        "solana_rpc_witnesses": [
            {
                "solana_public": read(f"bidask-{prefix}-0.json"),
                "quicknode_demo": read(f"bidask-{prefix}-2.json"),
            }
            for prefix in RECEIPT_SEEDS
        ],
    }
    out["independent_price_inputs"] = {
        "open_sol": read("reference-open-coinbase.json"),
        "exit_sol": read("reference-exit-coinbase.json"),
        "exit_btc": read("reference-exit-coinbase-btc.json"),
    }
    out["verified_cashflows"] = audit(out)
    out["independent_usd_accounting"] = independent_usd_reference(out)
    write(EVIDENCE, out)
    account = out["independent_usd_accounting"]
    gross = Decimal(account["gross_before_automation_and_network_usd"])
    fees = Decimal(account["actual_owner_automation_fee_usd"]) + Decimal(
        account["sponsor_network_fee_upper_bound_usd"]
    )
    net = gross - fees
    funded = Decimal(account["funded_usd"])
    report = {
        "schema": "Historical same-position signed Bid-Ask execution reconstruction",
        "coverage": [
            [
                6157,
                "Tested · one actual closed Meteora Bid-Ask cbBTC/WSOL position",
                "Decoded the exact one-sided BidAskImBalanced recipe and reconciled one full position lifecycle from 3 verified Solana receipts. The independent USD reference uses the last completed Coinbase one-minute candle before each on-chain cashflow. The calculation includes the exact WSOL automation debit and conservatively charges all 3 external sponsor network fees. The sample uses SOL as quote.",
            ]
        ],
        "results": [
            {
                "id": 6157,
                "group": "Meteora DLMM | Historical closed Bid-Ask position",
                "period": "2026-06-10 10:03:32–11:04:10 UTC",
                "market": "Solana Meteora DLMM cbBTC/WSOL, 2 bps bins",
                "currency": "USD",
                "interval": "Signed Solana instructions and Anchor events",
                "exit": "100% bin-range removal, exact fees transfer, and rent closure",
                "trades": 1,
                "unsettled": 0,
                "gross": float(gross),
                "fees": float(fees),
                "execution": 0.0,
                "after_fees": float(net),
                "net": float(net),
                "gross_wins": 0,
                "fee_wins": 0,
                "net_wins": 0,
                "gross_dd": float(-gross),
                "fee_dd": float(-net),
                "net_dd": float(-net),
                "net_dd_pct": float(-net / funded),
            }
        ],
        "definition": "Gross includes actual LP fees earned before transaction and automation fees. The cash reconciliation shows an additional 9,280-lamport WSOL debit to the automation account. The recorded network cost charges all gas of the three involved transactions conservatively because opening and terminal closing receipts also roll other positions. Position rent was entirely reversible, 57,406,080 lamports from and back to the same rent account. The position owner had zero native SOL change on the three receipts. The USD ledger values actual funding and settlement using the latest completed independent Coinbase SOL/USD and BTC/USD 1-minute candles before each event. cbBTC is valued using its issuer-backed BTC exposure, and the BTC fee was retained. These references are marks on actual token amounts. Meteora-index marks and exit-bin SOL-equivalent accounting are retained as secondary checks. A quote-native SOL-equivalent comparison at the verified exit bin is positive; it is reported in the evidence. Network payer and owner differ.",
        "scope": "Exact strategy enum, 41-bin range, actual entry/exit active bins, token transfers, fee collection, exact automation fee debit, account closure and receipt costs are observed. Full historical per-bin reserve/share snapshots were unavailable through the public RPCs. This is an execution observation and the drawdown is a one-position closed accounting drawdown; no intraposition drawdown or general out-of-sample win rate was estimated.",
        "closed_drawdown_definition": "Peak-to-terminal drawdown on the single closed-position ledger, relative to the funded entry USD reference.",
        "intrapositional_marked_drawdown_usd": None,
        "independent_usd_accounting": account,
        "evidence": {
            "file": EVIDENCE.name,
            "sha256": sha(EVIDENCE),
            "verifier": "verify_meteora6157.py",
        },
    }
    write(REPORT, report)


def verify():
    e, r = read(EVIDENCE), read(REPORT)
    cash = audit(e)
    assert cash == e["verified_cashflows"]
    assert r["evidence"]["sha256"] == sha(EVIDENCE)
    [result] = r["results"]
    account = independent_usd_reference(e)
    assert account == e["independent_usd_accounting"] == r["independent_usd_accounting"]
    assert r["intrapositional_marked_drawdown_usd"] is None
    expected = Decimal(account["conservative_all_in_net_usd_mark"])
    assert result["id"] == 6157 and result["trades"] == 1 and result["unsettled"] == 0
    assert result["net"] == float(expected)
    assert result["net_dd"] == float(-expected)
    assert result["net_dd_pct"] == float(-expected / Decimal(account["funded_usd"]))
    print(
        "Verified BTC-mapped Bid-Ask strategy instruction, exact principal and fees, proof of close, and USD/SOL accounting against three matched public receipt pairs."
    )


if __name__ == "__main__":
    if "--build" in sys.argv:
        build()
    verify()
