from csv import DictReader
from decimal import Decimal as D
from gzip import open as gzip_open
from hashlib import sha256
import json
from pathlib import Path
import sys

scratch = Path(sys.argv[1])
dest = scratch / "round108/funding4925"
replay_path = dest / "dec-depth-replay4925.json"
replay = json.loads(replay_path.read_bytes())
run = replay["exact_source_replay"]
btc, *eth = run["original_order_calls"]
assert run["stop"] == {"reason": "EndReplay", "arguments": [], "timestamp_us": 1669939198000000}
assert run["elapsed_polls"] == 43170 and [o["side"] for o in [btc, *eth]] == ["SELL", "BUY", "BUY"]
assert btc["asset"] == "BTC" and all(o["asset"] == "ETH" for o in eth)
assert all(o["state"] == "modeled_immediate_displayed_fill" for o in [btc, *eth])
assert D(btc["value_usdt"]) == sum(D(x["price"]) * D(x["modeled_take"]) for x in btc["level_walk"])
assert D(btc["fee"]) == 0
quotes = scratch / "round64/spot2130/eth/binance-quotes.csv.gz"
captured = []
with gzip_open(quotes, "rt", encoding="utf8", newline="") as rows:
    previous = None
    for row in DictReader(rows):
        local = int(row["local_timestamp"])
        while len(captured) < len(eth) and local >= eth[len(captured)]["seek_us"]:
            assert previous is not None
            captured.append(previous)
        if len(captured) == len(eth):
            break
        previous = row
assert len(captured) == len(eth)
for evidence, order in zip(captured, eth, strict=True):
    assert evidence["exchange"] == "binance" and evidence["symbol"] == "ETHUSDT"
    assert int(evidence["timestamp"]) == order["book_event_us"]
    assert int(evidence["local_timestamp"]) == order["book_receive_us"] < order["seek_us"]
    assert D(evidence["ask_price"]) == D(order["displayed_price"]) <= D(order["limit"])
    assert D(evidence["ask_amount"]) == D(order["displayed_qty"]) >= D(order["amount"])
    assert D(order["fee"]) == D(order["amount"]) * D("0.001")
    assert D(order["fee_usdt"]) == D(order["fee"]) * D(order["displayed_price"])
    assert D(order["value_usdt"]) == D(order["amount"]) * D(order["displayed_price"])
cash = D(run["starting_cash"]) + D(btc["value_usdt"]) - sum(D(x["value_usdt"]) for x in eth)
net_eth = sum(D(x["amount"]) - D(x["fee"]) for x in eth)
net_btc = -D(btc["amount"])
assert cash == D(run["retained_cash_usdt"]) == D("1974.07957870")
assert D(run["retained_holdings"]["BTC"]) == D(run["opening_holdings"]["BTC"]) + net_btc
assert D(run["retained_holdings"]["ETH"]) == D(run["opening_holdings"]["ETH"]) + net_eth
assert replay["modeled_closed_incremental_matches"] == replay["results"] == []
report = {
    "strategy_id": 4925,
    "coverage": [[4925, "Pending ? full December replay closed no inventory increment",
        "Unchanged BTC/ETH source at a 0.25 percentage-point deadband completed 43,170 polls. Recorded depth supported the first conditional BTC sale. Causal quotes supported two ETH buys. The strategy never emitted a BTC buy or ETH sell, so no increment closed."]],
    "results": [],
    "replay_sha256": sha256(replay_path.read_bytes()).hexdigest(),
    "first_depth_receipt_sha256": replay["first_depth_receipt_sha256"],
    "source_sha256": replay["source_sha256"],
    "verified_eth_quotes": captured,
    "fees": {
        "BTC_USDT": "0",
        "BTC_USDT_historical_fee_source": "https://www.binance.com/en/support/announcement/detail/10435147c55d4a40b64fcbf43cb46329",
        "ETH_USDT_assumed_taker_rate": "0.001",
        "total_ETH_paid_in_model": str(sum(D(o["fee"]) for o in eth)),
        "total_USDT_equivalent_at_fills": str(sum(D(o["fee_usdt"]) for o in eth)),
    },
    "net_base_differences_from_opening_wallet": {"BTC": str(net_btc), "ETH": str(net_eth)},
    "retained_cash_usdt": str(cash),
    "funding": "Binance spot only. No futures or funding leg.",
    "closure": "No opposing source orders per symbol through the regular replay end.",
    "scope": "Conditional fills against local-receipt public depth and quotes. December exchangeInfo and the five-minute PERCENT_PRICE guard remain unproved. The 0.1% ETH fee is the standard model assumption.",
}
path = dest / "dec-depth-boundary4925.json"
path.write_text(json.dumps(report, indent=2, ensure_ascii=True) + "\n", encoding="utf8", newline="\n")
print(path.name, sha256(path.read_bytes()).hexdigest())

