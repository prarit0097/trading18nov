import json
from decimal import Decimal as D
from pathlib import Path

data = json.loads(Path("nonpine-round56-negrisk-6179.json").read_text())
receipts = json.loads(Path("negrisk-6179-receipts.json").read_text())
cfg = data["settings"]
ids = {x["no_position_id"] for x in data["siblings"]}
usd_transfer = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
order_filled = "0xd0a08e8c493f9c94f29311604c9de1b4e8c8d4c06bd0c789af57f2d65bfec0f6"
positions_converted = (
    "0xb03d19dddbc72a87e735ff0ea3b57bef133ebe44e1894284916a84044deb367e"
)


def split_words(hex_value):
    return [int(hex_value[i : i + 64], 16) for i in range(2, len(hex_value), 64)]


def addr(topic):
    return "0x" + topic[-40:]


def usd_receipt(receipt, owner):
    e = [
        (addr(l["topics"][1]), addr(l["topics"][2]), int(l["data"], 16))
        for l in receipt["logs"]
        if l["address"] == cfg["usdc_e"]
        and l["topics"][0] == usd_transfer
        and owner in map(addr, l["topics"][1:])
    ]
    assert len(e) == 1
    return e[0]


assert len(receipts) == 13 and all(x["status"] == "0x1" for x in receipts.values())
pnl = D(0)
cashout = D(0)
for c in data["observed_cases"]:
    owner = c["wallet"]
    qty = c["size_each_no_position_atoms"]
    assert {f["token_id"] for f in c["fills"]} == ids
    for f in c["fills"]:
        r = receipts[f["tx"]]
        assert usd_receipt(r, owner) == (owner, cfg["exchange"], f["cash_paid_atoms"])
        assert [0, int(f["token_id"]), f["cash_paid_atoms"], qty, 0] in [
            split_words(l["data"])
            for l in r["logs"]
            if l["address"] == cfg["exchange"]
            and l["topics"][0] == order_filled
            and addr(l["topics"][2]) == owner
        ]
        assert r["from"] not in (owner, c["controller"])
        assert (
            int(r["gasUsed"], 16) * int(r["effectiveGasPrice"], 16)
            == f["network_gas_wei"]
        )
    r = receipts[c["conversion_tx"]]
    assert usd_receipt(r, owner)[1:] == (owner, qty * 4)
    assert [
        (
            addr(l["topics"][1]),
            l["topics"][2],
            int(l["topics"][3], 16),
            int(l["data"], 16),
        )
        for l in r["logs"]
        if l["address"] == cfg["adapter"] and l["topics"][0] == positions_converted
    ] == [(owner, cfg["event_neg_risk_market_id"], 31, qty)]
    assert r["from"] == c["conversion_network_gas_payer"]
    spent = int(r["gasUsed"], 16) * int(r["effectiveGasPrice"], 16)
    if r["from"] == c["controller"]:
        m = data["gas_oracle_evidence"]
        assert spent == m["paid_poly_raw"] and m["block_used"] + 1 == int(
            r["blockNumber"], 16
        )
        p, u = m["pol"], m["usdc"]
        mark = (
            D(spent).scaleb(-18)
            * D(p["answer"]).scaleb(-p["scale"])
            / D(u["answer"]).scaleb(-u["scale"])
        )
        assert abs(mark - D(c["marked_owner_gas_usdce"])) < D("1e-28")
    else:
        mark = D(0)
        assert D(c["other_payer_conversion_network_gas_pol"]) == D(spent).scaleb(-18)
    delta = D(qty * 4 - sum(f["cash_paid_atoms"] for f in c["fills"])).scaleb(-6)
    assert delta == D(c["cash_pnl_usdce"]) and delta < 0
    pnl += delta - mark
    cashout += delta
assert cashout == D("-0.144")
assert abs(D(str(data["results"][0]["net"])) - pnl) < D("1e-16")
assert abs(D(str(data["results"][0]["net_dd"])) + pnl) < D("1e-16")
print(
    "Verified two actual BTC conversion baskets, 10 matched fills, and exact cash and marked costs."
)
