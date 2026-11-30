"""Verify the replay of the published FMZ ETH inverse grid."""

import hashlib
import json
import re
import sys
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import urlencode

START, END = 1582761600000, 1582786800000
VALUE, MAKER, TAKER, START_ETH = D(10), D("0.0002"), D("0.0005"), D("1.6")
FILES = {
    "Futures_OKX-feed-60000.json": "c597ad1f6afd70f91d6f7d46d202ca2e635556059cf60889b3850e80e0a45494",
    "Futures_OKX-funding-60000.json": "870a8eeb70a557ad9be3a482340a29f89c4fb7711bc5184f4bf2373a2c65794a",
    "5196-original.py": "039ffe7c06f52bf33a60fd4cccbc884928bf25cb11aa2e5f20266142bbfb0f49",
    "5196.html": "b51145d9376f5251a87c4aaf2462991387824d9b4aac8518dc96652a8362ce9f",
}
EXPECTED = {
    "contract_type": "swap",
    "margin_level": 10,
    "net_type": "$$$__list__$$$做多|做空|多空",
    "net_interval": 0.01,
    "net_amount": 1,
    "net_limit": 100,
    "stop_profit": 15,
    "stop_loss": 15,
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def close(actual, expected):
    assert abs(actual - expected) < D("0.00000000001"), (actual, expected)


def feed_url(symbol):
    query = {
        "eid": "Futures_OKX",
        "symbol": symbol,
        "event": "feed",
        "period": 60000,
        "depth": 5,
        "trades": 0,
        "to": 1582934400,
        "detail": "true",
        "round": "true",
        "feeder": "local",
        "custom": 0,
        "from": 1582675200,
    }
    if symbol.endswith(".funding"):
        query = {
            "eid": "Futures_OKX",
            "symbol": symbol,
            "event": "feed",
            "period": 60000,
            "depth": 5,
            "trades": 0,
            "from": 1582675200,
            "to": 1582934400,
            "detail": "true",
            "round": "true",
            "feeder": "local",
            "custom": 0,
        }
    return "https://q.fmz.com/data/history?" + urlencode(query)


def main(directory, worker, output):
    raw = {name: (directory / name).read_bytes() for name in FILES}
    assert {name: sha(value) for name, value in raw.items()} == FILES
    public = raw["5196.html"].decode()
    match = re.search(r'\[\[([\\]+")contract_type', public)
    rows = json.loads(
        public[match.start() : public.index("]]", match.start()) + 2].replace(
            match[1], '"'
        )
    )
    assert {item[0]: item[3] for item in rows} == EXPECTED
    tape = json.loads(raw["Futures_OKX-feed-60000.json"], parse_float=D)
    assert tape["detail"]["alias"] == "ETH-USD-SWAP"
    assert (
        tape["detail"]["marginCurrency"] == "ETH"
        and tape["detail"]["volumeMultiple"] == VALUE
    )
    bars = {r[0]: r for r in tape["data"] if START <= r[0] <= END}
    assert list(bars) == list(range(START, END + 1, 60000))
    assert not json.loads(raw["Futures_OKX-funding-60000.json"])["data"]
    receipt_bytes = [
        (directory / f"{name}.json").read_bytes() for name in ("first", "repeat")
    ]
    a, b = (json.loads(record, parse_float=D) for record in receipt_bytes)
    assert {k: v for k, v in a.items() if k != "requests"} == {
        k: v for k, v in b.items() if k != "requests"
    }
    assert a["source_sha256"] == FILES["5196-original.py"]
    assert END <= a["cut"] <= a["readback"] < END + 60000
    assert a["market"] == [
        {
            "InstrumentID": "ETH-USD-SWAP",
            "LotTick": 1,
            "PriceTick": D(".01"),
            "VolumeMultiple": 10,
        }
    ]
    assert len(a["submitted"]) == len(a["orders"]) == 6
    paid, filled_inverse = D(0), D(0)
    controls = []
    for i, (intent, receipt) in enumerate(
        zip(a["submitted"], a["orders"], strict=True)
    ):
        _, submitted, side, price, qty, ticket = intent
        assert receipt["Id"] == ticket and receipt["Time"] == submitted
        assert (
            side == "buy"
            and receipt["Type"] == receipt["Offset"] == 0
            and qty == receipt["Amount"] == 1
        )
        assert price == receipt["Price"]
        next_submit = a["submitted"][i + 1][1] if i < 5 else a["readback"]
        support = [
            bar[0]
            for bar in bars.values()
            if submitted < bar[0] + 60000
            and bar[0] < next_submit
            and bar[5] > 0
            and D(bar[3]) / 100 <= price
        ]
        if i < 5:
            assert (
                receipt["Status"] == 1
                and receipt["DealAmount"] == 1
                and receipt["AvgPrice"] == price
                and support
            )
            filled_inverse += VALUE / price
            paid += MAKER * VALUE / price
        else:
            assert receipt["Status"] == 0 and receipt["DealAmount"] == 0 and not support
        controls.append(
            {
                "bid": str(price),
                "submitted_ms": submitted,
                "next_submission_or_cutoff_ms": next_submit,
                "tape_touch_minutes_ms": support,
                "filled": i < 5,
            }
        )
    [position] = a["position"]
    assert (
        position["Amount"] == 5
        and position["Type"] == 0
        and position["MarginLevel"] == 10
    )
    close(position["Price"], VALUE * 5 / filled_inverse)
    close(position["Margin"], filled_inverse / 10)
    account = a["account"]
    close(
        account["FrozenStocks"], VALUE / a["orders"][-1]["Price"] * (D("0.1") + TAKER)
    )
    close(
        account["Stocks"] + account["FrozenStocks"] + position["Margin"],
        START_ETH - paid,
    )
    mark = (VALUE * 5) / (filled_inverse - position["Profit"])
    assert D(bars[END][3]) / 100 <= mark <= D(bars[END][2]) / 100
    uplift = START_ETH - paid + position["Profit"]
    assert abs(account["Equity"] - uplift) < D("0.0000000001")
    result = {
        "id": 5196,
        "market": "OKX ETH-USD inverse perpetual",
        "quote_currency": "ETH",
        "period": "2020-02-27 00:00–07:00 UTC",
        "interval": "1m native replay / source 1s polling",
        "group": "Original Python / authored inverse grid",
        "exit": "Filled entry bids only, five contracts remain open",
        "gross": 0,
        "fees": 0,
        "after_fees": 0,
        "net": 0,
        "execution": 0,
        "funding": 0,
        "gross_dd": 0,
        "fee_dd": 0,
        "net_dd": 0,
        "net_dd_pct": 0,
        "gross_wins": 0,
        "fee_wins": 0,
        "net_wins": 0,
        "trades": 0,
        "unsettled": 1,
    }
    worker_bytes = worker.read_bytes()
    outcome = {
        "coverage": [
            [
                5196,
                "Tested · exact-publisher inverse ETH grid entries",
                "Two isolated native runs verify five inverse ETH grid entries and a sixth resting bid using original logic and recovered author defaults. No closed reductions.",
            ]
        ],
        "results": [result],
        "proof": {
            "worker_sha256": sha(worker_bytes.replace(b"\r\n", b"\n")),
            "executed_worker_sha256": sha(worker_bytes),
            "receipts": [sha(v) for v in receipt_bytes],
            "inputs": FILES,
            "public_feed_urls": [feed_url("ETH_USD.swap"), feed_url("ETH_USD.funding")],
        },
        "settings": EXPECTED | {"net_type": 0},
        "checks": controls,
        "terminal": {
            "open_contracts": 5,
            "resting_bids": 1,
            "maker_fee_eth": str(paid),
            "mark_eth_usd": str(mark),
            "unrealized_eth": str(position["Profit"]),
            "marked_equity_eth": str(uplift),
            "marked_change_eth": str(uplift - START_ETH),
        },
        "method": "The archived date has the same start and end. This study chose 00:00–07:00 UTC on that date. One-minute native simulated ticks use archived FMZ OKX public data and the legacy OKCoin exchange adapter. The complete positive-volume candles establish a compatible price touch before the next grid submission. Actual historical queue priority is unknown. This long-only case remained flat at its opening boundary and ended before 08:00 UTC. No closed trades occurred and win rate is undefined. Fees and valuation of the open position are reported separately.",
    }
    output.write_text(
        json.dumps(outcome, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
