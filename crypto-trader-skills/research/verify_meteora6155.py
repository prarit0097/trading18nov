from __future__ import annotations

import hashlib
import json
import struct
import sys
from decimal import Decimal
from pathlib import Path

BASE58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
PROGRAM = "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo"
SYSTEM = "11111111111111111111111111111111"
POOL = "FV7Y42oBKfdm5BwszydeUmvsojzpnJ2hFrwxkTW4oDj4"
POSITION = "5vBR8HTdjDTjr23kvXjG9qUq4CshLcaMV7vSEeo3WaDo"
OWNER = "3WxatVmrQBY5LRcgbsuGPdkUDU4gZP75ZWcBAyvbSpxd"
HYPE = "98sMhvDwXj1RQi5c5Mndm3vPe9cBqPrbLaufMXFNMh5g"
BTC = "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij"
NATIVE_RECIPIENT = "HFqU5x63VTqvQss8hp11i4wVV8bD44PvwucfZ2bU7gRe"
RENT = 57406080
EVENT_PREFIX = bytes.fromhex("e445a52e51cb9a1d")
EVIDENCE = Path("meteora-6155-spot-evidence.json")
REPORT = Path("nonpine-round60-meteora-spot-6155.json")
PRODUCTS = ("HYPE-USD", "BTC-USD", "SOL-USD")
EVENTS = ("add", "add", "claim_fee", "claim_fee", "remove")
SYSTEM_COSTS = (0, 8000, 0, 0, 7038)
OWNER_TOKEN_FLOWS = (
    (-64771769986, -5799990),
    (-489910550, -39970),
    (662907711, 56885),
    (1001541472, 107012),
    (1357036564, 11870746),
)
RECEIPT_FEES = (180718, 5000, 67885, 28445, 5000)
SOURCE = "https://github.com/MeteoraAg/docs/blob/d0ad649d8fca2a77cc5d79395d1a4082c33c0a0f/user-guides/how-to-use-dlmm/dynamic-terminal.mdx"
SDK = "https://github.com/MeteoraAg/dlmm-sdk/blob/1532e540db41ac405dbf4c5bb2ddfceaa1f98ff1"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decode(text):
    n = 0
    for ch in text:
        n = n * 58 + BASE58.index(ch)
    return b"\x00" * (len(text) - len(text.lstrip("1"))) + n.to_bytes(
        (n.bit_length() + 7) // 8, "big"
    )


def discriminator(namespace, name):
    return hashlib.sha256(f"{namespace}:{name}".encode()).digest()[:8]


def keys(tx):
    lookup = tx["meta"]["loadedAddresses"]
    return (
        tx["transaction"]["message"]["accountKeys"]
        + lookup["writable"]
        + lookup["readonly"]
    )


def instructions(tx, program):
    account_keys = keys(tx)
    raw = tx["transaction"]["message"]["instructions"] + [
        i for p in tx["meta"]["innerInstructions"] for i in p["instructions"]
    ]
    return [
        (decode(i["data"]), [account_keys[j] for j in i["accounts"]])
        for i in raw
        if account_keys[i["programIdIndex"]] == program
    ]


def ix(tx, name, position_index):
    tag = discriminator("global", name)
    [found] = [
        (data[8:], accounts)
        for data, accounts in instructions(tx, PROGRAM)
        if data[:8] == tag and accounts[position_index] == POSITION
    ]
    return found


def event(tx, name, position_index):
    tag = EVENT_PREFIX + discriminator("event", name)
    [found] = [
        data[16:]
        for data, _ in instructions(tx, PROGRAM)
        if data[:16] == tag
        and data[16 + 32 * position_index : 16 + 32 * (position_index + 1)]
        == decode(POSITION)
    ]
    return found


def native_delta(tx, account):
    idx = keys(tx).index(account)
    meta = tx["meta"]
    return meta["postBalances"][idx] - meta["preBalances"][idx]


def token_delta(tx, mint):
    def balance(side):
        return sum(
            int(row["uiTokenAmount"]["amount"])
            for row in tx["meta"][side + "TokenBalances"]
            if row["owner"] == OWNER and row["mint"] == mint
        )

    return balance("post") - balance("pre")


def verify_protocol(txs):
    opened, top_up, claim1, claim2, closed = txs
    data, accounts = ix(opened, "initialize_position", 1)
    assert accounts[:4] == [OWNER, POSITION, POOL, OWNER]
    assert struct.unpack("<ii", data) == (-4690, 69)
    assert event(opened, "PositionCreate", 1) == decode(POOL) + decode(
        POSITION
    ) + decode(OWNER)
    data, accounts = ix(opened, "add_liquidity_by_strategy2", 0)
    assert accounts[:2] == [POSITION, POOL] and accounts[7:10] == [HYPE, BTC, OWNER]
    assert struct.unpack_from("<QQiiiiB", data) == (
        64771770000,
        5800000,
        -4656,
        10,
        -4690,
        -4622,
        6,
    )
    initial = event(opened, "AddLiquidity", 2)
    assert initial[:96] == decode(POOL) + decode(OWNER) + decode(POSITION)
    assert struct.unpack_from("<QQi", initial, 96) == (64771769986, 5799990, -4656)
    data, accounts = ix(top_up, "rebalance_liquidity", 0)
    assert accounts[:2] == [POSITION, POOL]
    assert struct.unpack_from("<i", data) == (-4656,)
    assert struct.unpack_from("<II", data, 72) == (0, 1)  # No removes and one add.
    slopes = struct.unpack_from("<iiQQQQBB", data, 80)
    assert slopes == (-34, 34, 1363, 1142, 0, 0, 0, 0)
    rebalanced = event(top_up, "Rebalancing", 1)
    assert rebalanced[:96] == decode(POOL) + decode(POSITION) + decode(OWNER)
    assert struct.unpack_from("<i6Q4i2Q", rebalanced, 96) == (
        -4655,
        0,
        489910550,
        0,
        39970,
        0,
        0,
        -4690,
        -4622,
        -4690,
        -4621,
        0,
        0,
    )
    for tx, amounts, bin_id in (
        (claim1, OWNER_TOKEN_FLOWS[2], -4663),
        (claim2, OWNER_TOKEN_FLOWS[3], -4622),
        (closed, (0, 0), -4622),
    ):
        c = event(tx, "ClaimFee2", 1)
        l = event(tx, "ClaimFee", 1)
        assert c[:-4] == l
        assert c[:96] == decode(POOL) + decode(POSITION) + decode(OWNER)
        assert struct.unpack_from("<QQi", c, 96) == (*amounts, bin_id)
    data, accounts = ix(closed, "remove_liquidity_by_range2", 0)
    assert accounts[:2] == [POSITION, POOL] and accounts[7:10] == [HYPE, BTC, OWNER]
    assert struct.unpack_from("<iiH", data) == (-4690, -4621, 10000)
    removal = event(closed, "RemoveLiquidity", 2)
    assert removal[:96] == decode(POOL) + decode(OWNER) + decode(POSITION)
    assert struct.unpack_from("<QQi", removal, 96) == (*OWNER_TOKEN_FLOWS[-1], -4622)
    _, accounts = ix(closed, "close_position_if_empty", 0)
    assert accounts[:3] == [POSITION, OWNER, OWNER]
    assert event(closed, "PositionClose", 0) == decode(POSITION) + decode(OWNER)


def conversion(packet, product, event_time):
    assert (
        packet["url"] == f"https://api.exchange.coinbase.com/products/{product}/candles"
    )
    assert packet["params"]["granularity"] == 60
    bar = max(
        (r for r in packet["data"] if r[0] + 60 <= event_time), key=lambda r: r[0]
    )
    assert (
        0 <= event_time - (bar[0] + 60) < 60
        and bar[1] <= bar[4] <= bar[2]
        and bar[-1] > 0
    )
    return {"symbol": product, "close_usd": str(bar[4]), "bar_finished": bar[0] + 60}


def audit(p):
    first, second = p["histories"]
    assert first == second and len(first) == 5 and all(x["err"] is None for x in first)
    hashes = [r["signature"] for r in reversed(first)]
    results = []
    txs = []
    event_table = {}
    for x in p["index"]["events"]:
        assert (
            x["positionAddress"] == POSITION
            and x["poolAddress"] == POOL
            and x["userAddress"] == OWNER
        )
        if x["eventType"] == "claim_fee" and not (
            Decimal(x["amountX"]) or Decimal(x["amountY"])
        ):
            continue
        event_table[x["signature"]] = x
    for number, (h, kind, flows, fee, extra) in enumerate(
        zip(hashes, EVENTS, OWNER_TOKEN_FLOWS, RECEIPT_FEES, SYSTEM_COSTS)
    ):
        r = p["receipts"][h]
        tx = r["public_solana"]
        assert (
            tx == r["quicknode"] and tx["meta"]["err"] is None and keys(tx)[0] == OWNER
        )
        txs.append(tx)
        assert tx["transaction"]["signatures"][0] == h and tx["meta"]["fee"] == fee
        assert tuple(token_delta(tx, t) for t in (HYPE, BTC)) == flows
        x = event_table[h]
        assert (
            x["eventType"] == kind
            and x["slot"] == tx["slot"]
            and x["blockTime"] == tx["blockTime"] * 1000
        )
        assert Decimal(x["amountX"]) == Decimal(abs(flows[0])) / 10**9
        assert Decimal(x["amountY"]) == Decimal(abs(flows[1])) / 10**8
        native = [
            (struct.unpack_from("<Q", d, 4)[0], a)
            for d, a in instructions(tx, SYSTEM)
            if d[:4] == b"\x02\x00\x00\x00" and a[0] == OWNER
        ]
        assert native == ([(extra, [OWNER, NATIVE_RECIPIENT])] if extra else [])
        rent = RENT if number == 0 else (-RENT if number == 4 else 0)
        assert native_delta(tx, POSITION) == rent
        assert native_delta(tx, OWNER) == -fee - extra - rent
        w = [
            conversion(p["independent_prices"][h][prod], prod, tx["blockTime"])
            for prod in PRODUCTS
        ]
        prx, pry, prsol = (Decimal(row["close_usd"]) for row in w)
        gross = Decimal(flows[0]) * prx / 10**9 + Decimal(flows[1]) * pry / 10**8
        results.append(
            {
                "kind": kind,
                "signature": h,
                "slot": tx["slot"],
                "block_time": tx["blockTime"],
                "token_owner_deltas_raw": list(flows),
                "network_fee_lamports": fee,
                "native_transfer_cost_lamports": extra,
                "reversible_rent_flow_lamports": rent,
                "price_references": w,
                "usd_cashflow": str(gross),
                "usd_network_fee": str(Decimal(fee) * prsol / 10**9),
                "usd_additional_native_cost": str(Decimal(extra) * prsol / 10**9),
            }
        )
    verify_protocol(txs)
    assert p["pool"]["address"] == POOL and p["pool"]["pool_config"]["bin_step"] == 20
    assert [p["pool"][f"token_{side}"]["address"] for side in ("x", "y")] == [HYPE, BTC]
    return results


def summarize(legs):
    gross = sum(Decimal(r["usd_cashflow"]) for r in legs)
    fees = sum(Decimal(r["usd_network_fee"]) for r in legs)
    execution = sum(Decimal(r["usd_additional_native_cost"]) for r in legs)
    net = gross - fees - execution
    funded = -sum(Decimal(r["usd_cashflow"]) for r in legs if r["kind"] == "add")
    dd = lambda r: max(Decimal(0), -r)
    return {
        "id": 6155,
        "group": "Meteora DLMM | Closed Spot-shaped liquidity",
        "period": "2026-06-10 through 2026-06-15 UTC",
        "market": "Meteora HYPE/cbBTC (USD marks), 20 bp bins",
        "currency": "USD",
        "interval": "Five signed Solana receipts and independent previous completed 1-minute Coinbase marks",
        "exit": "Remove 100% across the position range and close the account",
        "trades": 1,
        "unsettled": 0,
        "gross": float(gross),
        "fees": float(fees),
        "execution": float(execution),
        "net": float(net),
        "after_fees": float(gross - fees),
        "gross_wins": int(gross > 0),
        "fee_wins": int(gross > fees),
        "net_wins": int(net > 0),
        "gross_dd": float(dd(gross)),
        "fee_dd": float(dd(gross - fees)),
        "net_dd": float(dd(net)),
        "net_dd_pct": float(dd(net) / funded),
    }


def build():
    raw = read("spot-evidence-raw.json")
    raw["independent_prices"] = read("spot-6155-independent-prices.json")
    raw["sources"] = [
        SOURCE,
        SDK + "/idls/dlmm.json",
        SDK + "/ts-client/src/dlmm/helpers/rebalance/liquidity_strategy/spot.ts",
        "https://www.coinbase.com/en-gb/cbbtc",
        "https://tokens.solana.com/hyperliquid",
        "https://docs.meteora.ag/developer-guides/dlmm/api-reference/overview",
    ]
    raw["receipt_urls"] = [
        "https://api.mainnet-beta.solana.com",
        "https://docs-demo.solana-mainnet.quiknode.pro/",
    ]
    raw["verified_cashflows"] = audit(raw)
    write(EVIDENCE, raw)
    row = summarize(raw["verified_cashflows"])
    write(
        REPORT,
        {
            "schema": "Closed Spot-shape execution with independently timed reference valuation",
            "coverage": [
                [
                    6155,
                    "Tested · actual Meteora Spot HYPE/cbBTC position",
                    "Exact SpotImBalanced opening, zero-gradient add-only top-up that expanded the upper bound by one bin, two nonzero fee claims, full signed exit and account closure. Complete five-transaction history matches two Solana RPCs. Coinbase BTC and HYPE prices are independent causal valuation references for retained wrapped assets. BTC is the quote asset in this observed scope.",
                ]
            ],
            "results": [row],
            "scope": "Individual public on-chain position. USD P&L values actual SPL token flows with the latest completed Coinbase one-minute candle before each transaction. It marks the BTC and HYPE wrappers at corresponding native exposures, and does not claim that any payout was sold for USD. The verified bin range began at −4690 through −4622. The add-only top-up moved the upper position bound to −4621 and used zero X and Y gradients. Entry and exit active bins were −4656 and −4622. Historical pre/post per-bin account balances and intraposition marked drawdown are unavailable.",
            "fee_scope": "Gross includes paid LP claim revenue and amounts after any pool composition effects already embedded by protocol. Solana receipt fees totaled 287048 lamports. Additional same-transaction native transfers totaled 15038 lamports and are reported as execution cost. The wallet paid all of them. Account rent of 57406080 lamports returned to the same owner on closure, so is omitted from permanent costs.",
            "funded_tokens": {"HYPE": "65.261680536", "cbBTC": "0.05839960"},
            "withdrawn_tokens": {"HYPE": "1.357036564", "cbBTC": "0.11870746"},
            "fee_tokens": {"HYPE": "1.664449183", "cbBTC": "0.00163897"},
            "closed_drawdown_definition": "Single fully settled position at total contributed USD marks. net_dd_pct stores decimal ratio.",
            "marked_drawdown_usd": None,
            "evidence": {
                "file": EVIDENCE.name,
                "sha256": sha(EVIDENCE),
                "verifier": "verify_meteora6155.py",
            },
        },
    )


def verify():
    e, r = read(EVIDENCE), read(REPORT)
    assert r["evidence"]["sha256"] == sha(EVIDENCE)
    assert e["verified_cashflows"] == audit(e)
    assert r["results"] == [summarize(e["verified_cashflows"])]
    assert r["marked_drawdown_usd"] is None
    print(
        "Verified exact Spot opening, Spot-preserving add, two accrued fee claims, full exit, all token/native flows and five dual-provider receipts."
    )


if __name__ == "__main__":
    if "--build" in sys.argv:
        build()
    verify()
