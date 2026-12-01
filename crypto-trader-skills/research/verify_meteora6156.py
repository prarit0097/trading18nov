from __future__ import annotations

import hashlib
import json
import struct
import sys
from decimal import Decimal
from pathlib import Path

ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
PROGRAM = "LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo"
SYSTEM = "11111111111111111111111111111111"
POOL = "132hWzkrhLUvamLHpfikDTXXtCVXL3rxPNvkruqzX6sf"
POSITION = "FoNGUb78B2aNXB8WP51aycZDW7TqMaDaAderLqifMY83"
OWNER = "BDCpUmZFTfwU8G5wocXdwLYsC1VvmubeYPxhWV5q7GYs"
BTC = "cbbtcf3aa214zXHbiAZQwf4122FBYbraNdFqgw4iMij"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
TRANSFER_RECIPIENT = "HFqU5x63VTqvQss8hp11i4wVV8bD44PvwucfZ2bU7gRe"
EVENT_PREFIX = bytes.fromhex("e445a52e51cb9a1d")
EVIDENCE = Path("meteora-6156-curve-evidence.json")
REPORT = Path("nonpine-round60-meteora-curve-6156.json")
SOURCE = "https://github.com/MeteoraAg/docs/blob/d0ad649d8fca2a77cc5d79395d1a4082c33c0a0f/user-guides/how-to-use-dlmm/dynamic-terminal.mdx"
IDL = "https://github.com/MeteoraAg/dlmm-sdk/blob/1532e540db41ac405dbf4c5bb2ddfceaa1f98ff1/idls/dlmm.json"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def decode(text):
    n = 0
    for ch in text:
        n = n * 58 + ALPHABET.index(ch)
    return b"\x00" * (len(text) - len(text.lstrip("1"))) + n.to_bytes(
        (n.bit_length() + 7) // 8, "big"
    )


def tag(kind, name):
    return hashlib.sha256(f"{kind}:{name}".encode()).digest()[:8]


def keys(tx):
    loaded = tx["meta"]["loadedAddresses"]
    return (
        tx["transaction"]["message"]["accountKeys"]
        + loaded["writable"]
        + loaded["readonly"]
    )


def instructions(b, program):
    account_keys = keys(b)
    raw = b["transaction"]["message"]["instructions"] + [
        i for t in b["meta"]["innerInstructions"] for i in t["instructions"]
    ]
    return [
        (decode(i["data"]), [account_keys[j] for j in i["accounts"]])
        for i in raw
        if account_keys[i["programIdIndex"]] == program
    ]


def ix(tx, name, position_index):
    disc = tag("global", name)
    [found] = [
        (a[8:], b)
        for a, b in instructions(tx, PROGRAM)
        if a[:8] == disc and b[position_index] == POSITION
    ]
    return found


def event(tx, name, position_index):
    disc = EVENT_PREFIX + tag("event", name)
    [found] = [
        d[16:]
        for d, _ in instructions(tx, PROGRAM)
        if d[:16] == disc
        and d[16 + 32 * position_index : 16 + 32 * (position_index + 1)]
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
            int(r["uiTokenAmount"]["amount"])
            for r in tx["meta"][side + "TokenBalances"]
            if r["owner"] == OWNER and r["mint"] == mint
        )

    return balance("post") - balance("pre")


def verify_protocol(open_tx, close_tx):
    data, acc = ix(open_tx, "initialize_position", 1)
    assert acc[:4] == [OWNER, POSITION, POOL, OWNER]
    assert struct.unpack("<ii", data) == (6648, 21)
    assert event(open_tx, "PositionCreate", 1) == decode(POOL) + decode(
        POSITION
    ) + decode(OWNER)
    data, acc = ix(open_tx, "add_liquidity_by_strategy2", 0)
    assert acc[:2] == [POSITION, POOL] and acc[7:10] == [BTC, USDC, OWNER]
    assert struct.unpack_from("<QQiiiiB", data) == (
        0,
        50000000000,
        6668,
        5,
        6648,
        6668,
        7,
    )
    add = event(open_tx, "AddLiquidity", 2)
    assert add[:96] == decode(POOL) + decode(OWNER) + decode(POSITION)
    assert struct.unpack_from("<QQi", add, 96) == (0, 49999999990, 6668)

    data, acc = ix(close_tx, "remove_liquidity_by_range2", 0)
    assert acc[:2] == [POSITION, POOL] and acc[7:10] == [BTC, USDC, OWNER]
    assert struct.unpack_from("<iiH", data) == (6648, 6668, 10000)
    removal = event(close_tx, "RemoveLiquidity", 2)
    assert removal[:96] == decode(POOL) + decode(OWNER) + decode(POSITION)
    assert struct.unpack_from("<QQi", removal, 96) == (0, 50000031020, 6692)
    data, acc = ix(close_tx, "claim_fee2", 1)
    assert acc[:3] == [POOL, POSITION, OWNER] and struct.unpack_from("<ii", data) == (
        6648,
        6668,
    )
    claim = event(close_tx, "ClaimFee2", 1)
    assert claim[:96] == decode(POOL) + decode(POSITION) + decode(OWNER)
    assert claim[:-4] == event(close_tx, "ClaimFee", 1)
    assert struct.unpack_from("<QQi", claim, 96) == (49654, 38755168, 6692)
    _, acc = ix(close_tx, "close_position_if_empty", 0)
    assert acc[:3] == [POSITION, OWNER, OWNER]
    assert event(close_tx, "PositionClose", 0) == decode(POSITION) + decode(OWNER)


def quote(packet, symbol, stamp):
    assert packet["url"] == "https://data-api.binance.vision/api/v3/klines"
    assert packet["params"]["symbol"] == symbol and packet["params"]["interval"] == "1m"
    bar = max((b for b in packet["data"] if b[6] < stamp * 1000), key=lambda b: b[6])
    assert 0 < stamp * 1000 - bar[6] <= 60001 and bar[6] + 1 - bar[0] == 60000
    assert Decimal(bar[3]) <= Decimal(bar[4]) <= Decimal(bar[2]) and int(bar[8]) > 0
    return {
        "symbol": symbol,
        "open_unix_ms": bar[0],
        "closed_unix_ms": bar[6] + 1,
        "close": bar[4],
        "position_event_unix_seconds": stamp,
    }


def audit(e):
    a, b = e["histories"]
    assert a == b and len(a) == 2 and not any(x["err"] for x in a)
    signed = [r["signature"] for r in reversed(a)]
    txs = [e["receipts"][h]["public_solana"] for h in signed]
    witnesses = {}
    for j, (h, tx, fee, extra, rent, fl) in enumerate(
        zip(
            signed,
            txs,
            (37557, 82873),
            (0, 126165),
            (41899840, -41899840),
            ((0, -49999999990), (49654, 50038786188)),
        )
    ):
        assert tx == e["receipts"][h]["quicknode"] and tx["meta"]["err"] is None
        assert (
            tx["transaction"]["signatures"][0] == h
            and keys(tx)[0] == OWNER
            and tx["meta"]["fee"] == fee
        )
        assert (token_delta(tx, BTC), token_delta(tx, USDC)) == fl
        actual_native = [
            (struct.unpack_from("<Q", data, 4)[0], accounts)
            for data, accounts in instructions(tx, SYSTEM)
            if data[:4] == b"\x02\x00\x00\x00" and accounts[0] == OWNER
        ]
        assert actual_native == ([(extra, [OWNER, TRANSFER_RECIPIENT])] if j else [])
        assert (
            native_delta(tx, OWNER) == -fee - extra - rent
            and native_delta(tx, POSITION) == rent
        )
        witnesses[h] = {
            p: quote(e["causal_quotes"][h][p], p, tx["blockTime"])
            for p in ("BTCUSDC", "SOLUSDC")
        }
    opened, closed = txs
    verify_protocol(opened, closed)
    pub = {ev["eventType"]: ev for ev in e["index"]["events"]}
    for label, tx, h, amounts in (
        ("add", opened, signed[0], ("0", "49999.99999")),
        ("remove", closed, signed[1], ("0", "50000.03102")),
        ("claim_fee", closed, signed[1], ("0.00049654", "38.755168")),
    ):
        witness = pub[label]
        assert (
            witness["positionAddress"] == POSITION
            and witness["poolAddress"] == POOL
            and witness["userAddress"] == OWNER
        )
        assert (
            witness["signature"] == h
            and witness["blockTime"] == tx["blockTime"] * 1000
            and witness["slot"] == tx["slot"]
        )
        assert tuple(Decimal(witness[f"amount{a}"]) for a in ("X", "Y")) == tuple(
            Decimal(s) for s in amounts
        )
    assert e["pool"]["address"] == POOL and e["pool"]["pool_config"]["bin_step"] == 10
    assert (
        e["pool"]["token_x"]["address"] == BTC
        and e["pool"]["token_y"]["address"] == USDC
    )
    assert closed["blockTime"] - opened["blockTime"] == 18584
    [start, finish] = list(witnesses.values())
    start_sol = Decimal(start["SOLUSDC"]["close"])
    exit_sol = Decimal(finish["SOLUSDC"]["close"])
    btc = Decimal(finish["BTCUSDC"]["close"])
    lp_fees = Decimal("38.755168") + Decimal("0.00049654") * btc
    network = (37557 * start_sol + 82873 * exit_sol) / Decimal(10**9)
    extra = 126165 * exit_sol / Decimal(10**9)
    principal = Decimal("50000.031020") - Decimal("49999.999990")
    return {
        "price_witnesses": witnesses,
        "principal_pnl_usdc": str(principal),
        "claimed_lp_fees_marked_usdc": str(lp_fees),
        "gross_usdc": str(principal + lp_fees),
        "network_fee_usdc": str(network),
        "additional_native_transfer_usdc": str(extra),
        "net_usdc": str(principal + lp_fees - network - extra),
    }


def row(totals):
    gross = Decimal(totals["gross_usdc"])
    fees = Decimal(totals["network_fee_usdc"])
    execution = Decimal(totals["additional_native_transfer_usdc"])
    net = gross - fees - execution
    assert net == Decimal(totals["net_usdc"])
    dd = lambda result: max(Decimal(0), -result)
    return {
        "id": 6156,
        "group": "Meteora DLMM | Closed Curve-shaped liquidity",
        "period": "2026-11-04 09:58:52–15:08:36 UTC",
        "market": "Solana Meteora cbBTC/USDC, 10 bps bins",
        "currency": "USDC",
        "interval": "Two signed Solana receipts with independently timed Binance marks",
        "exit": "100% range removal, fee receipt and position close",
        "trades": 1,
        "unsettled": 0,
        "gross": float(gross),
        "fees": float(fees),
        "execution": float(execution),
        "after_fees": float(gross - fees),
        "net": float(net),
        "gross_wins": int(gross > 0),
        "fee_wins": int(gross > fees),
        "net_wins": int(net > 0),
        "gross_dd": float(dd(gross)),
        "fee_dd": float(dd(gross - fees)),
        "net_dd": float(dd(net)),
        "net_dd_pct": float(dd(net) / Decimal("49999.999990")),
    }


def build():
    e = read("curve-evidence-raw.json")
    e["causal_quotes"] = read("curve-causal-quotes.json")
    e["sources"] = [
        SOURCE,
        IDL,
        "https://www.coinbase.com/en-gb/cbbtc",
        "https://developers.binance.com/en/docs/products/spot/rest-api",
        "https://docs.meteora.ag/developer-guides/dlmm/api-reference/overview",
    ]
    e["receipt_urls"] = [
        "https://api.mainnet-beta.solana.com",
        "https://docs-demo.solana-mainnet.quiknode.pro/",
    ]
    e["verified_accounting"] = audit(e)
    write(EVIDENCE, e)
    write(
        REPORT,
        {
            "schema": "Closed Curve-shaped execution with independently timed quote valuation",
            "coverage": [
                [
                    6156,
                    "Tested · actual closed Meteora Curve cbBTC/USDC position",
                    "Exact one-sided CurveImBalanced funding on bins 6648–6668, live on-chain active bins 6668 at entry and 6692 at exit, and exact 100% removal, fee claims and closure. Both complete Solana receipts independently match.",
                ]
            ],
            "results": [row(e["verified_accounting"])],
            "scope": "One actual user position on an issuer-verified BTC exposure quoted in USDC. USDC is settled in native quote units. Retained cbBTC fees and paid SOL costs are marked to Binance BTC/USDC and SOL/USDC evidence using strictly completed one-minute candles before the related transaction. BTC-price valuation uses issuer backing. Neither cbBTC fees nor SOL costs were separately converted to USDC in these receipts.",
            "fees": "Owner paid 120430 network lamports across the two receipts and 126165 additional lamports in a same-transaction native transfer on closing. The latter is attributed as execution cost. The exact 41899840-lamport owner-funded account rent returned to that owner at closure. Gross includes the actual earned fees and pool composition effects embedded in token deltas.",
            "raw_token_amounts": {
                "funded_usdc": "49999.999990",
                "withdrawn_principal_usdc": "50000.031020",
                "claimed_fees_usdc": "38.755168",
                "claimed_fees_cbbtc": "0.00049654",
                "net_cbbtc_satoshis": 49654,
                "net_usdc_micro_units_before_sol_costs": 38786198,
            },
            "intrapositional_marked_drawdown_usdc": None,
            "drawdown_scope": "Closed position only, using decimal net_dd_pct ratio. Public evidence covers the exact range, allocation enum and entry and exit active bins. Historical individual bin reserve and share states and continuous marked drawdown are unavailable.",
            "evidence": {
                "file": EVIDENCE.name,
                "sha256": sha(EVIDENCE),
                "verifier": "verify_meteora6156.py",
            },
        },
    )


def verify():
    e, r = read(EVIDENCE), read(REPORT)
    assert sha(EVIDENCE) == r["evidence"]["sha256"]
    assert e["verified_accounting"] == audit(e) and r["results"] == [
        row(e["verified_accounting"])
    ]
    assert r["intrapositional_marked_drawdown_usdc"] is None
    print(
        "Verified exact Curve instruction, two dual-provider receipts, complete cash and fee settlement, strict Binance valuation, and closed-position results."
    )


if __name__ == "__main__":
    if "--build" in sys.argv:
        build()
    verify()
