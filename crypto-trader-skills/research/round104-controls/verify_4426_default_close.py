"""Verify the pinned 4426 default UI and manual branch against one offline quote point."""
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import sys


BASE = Path(os.environ["LOCALAPPDATA"]) / "CryptoStrategyResearch"
PRIOR = BASE / "round74" / "hedge4426" / "fresh"
ETH = BASE / "round100" / "scope4426"
REPO = Path("E:/coding/code/Trade/crypto-trader-skills/research/round74-hedge4426")
sys.path.insert(0, str(REPO))
import verify_hedge4426 as prior

sha = lambda payload: hashlib.sha256(payload).hexdigest()
code, defaults = prior.source(PRIOR)
manifest_raw = (PRIOR / "archive-quotes-manifest.json").read_bytes()
assert sha(manifest_raw) == prior.MANIFEST_SHA
manifest = json.loads(manifest_raw)
manifest["ETH"] = json.loads((ETH / "eth-receipt.json").read_bytes())
raw_by_asset = {
    asset: ((ETH if asset == "ETH" else PRIOR) / f"{asset}.csv").read_bytes()
    for asset in manifest
}
assert all(sha(raw) == manifest[asset]["bounded_slice_sha256"] for asset, raw in raw_by_asset.items())
readers = {asset: csv.DictReader(io.StringIO(payload.decode())) for asset, payload in raw_by_asset.items()}
first = {asset: next(reader) for asset, reader in readers.items()}
poll_step = defaults["Interval"] * 1_000_000
common_clock = max(int(row["local_timestamp"]) for row in first.values())
poll = (common_clock + poll_step - 1) // poll_step * poll_step
for asset, reader in readers.items():
    for row in reader:
        if int(row["local_timestamp"]) > poll:
            break
        first[asset] = row
assert all(int(row["timestamp"]) <= int(row["local_timestamp"]) <= poll for row in first.values())

runtime = prior.Runtime(code, defaults, alias=True)
runtime.now = poll / 1_000_000
runtime.init()
for asset, row in first.items():
    runtime.snapshot[asset] = {
        "symbol": row["symbol"],
        "bidPrice": row["bid_price"],
        "askPrice": row["ask_price"],
    }

def position(asset, amount):
    return {
        "symbol": asset + "USDT", "positionSide": "BOTH",
        "initialMargin": "1", "maintMargin": "1", "unrealizedProfit": "0",
        "positionInitialMargin": "1", "leverage": "20", "positionAmt": amount,
        "entryPrice": first[asset]["ask_price"], "unRealizedProfit": "0",
        "liquidationPrice": "0", "marginType": "cross",
    }

positions = [position("IOST", "1000"), position("BTC", "0.01"), position("ETH", "-0.25")]
exchange = runtime.scope["exchange"]
exchange.GetAccount = lambda: {"Info": {
    "assets": [], "positions": positions,
    "totalInitialMargin": "3", "totalMaintMargin": "3",
    "totalMarginBalance": "1000", "totalWalletBalance": "1000", "totalUnrealizedProfit": "0",
}}
exchange.GetPosition = lambda: positions
exchange.GetRawJSON = lambda: json.dumps(positions)
status = []
runtime.scope.update(
    LogStatus=status.append, update_profit_time=int(runtime.now * 1000),
    AppendedStatus=lambda: {"upTable": "", "indexTable": {}},
)
assert prior.capture_error(NameError, lambda: runtime.call("updateAccount")).name == "json"
runtime.scope["json"] = json
runtime.call("updateAccount")
runtime.call("updateTick")
runtime.call("updateStatus")
assert len(status) == 1
table, _ = json.loads(status[0].split(chr(96))[1])
buttons = {row[2]: row[-1]["cmd"] for row in table["rows"]}
assert len(buttons) == 20
assert buttons["BTC"].split(":")[2] == "0"
assert "ETH" not in buttons and "ETH" not in runtime.scope["assets"]
assert buttons["IOST"].split(":")[2] == "1000.0"
assert not runtime.calls

def run_command(command):
    runtime.scope["GetCommand"] = lambda: command
    runtime.calls.clear()
    runtime.call("RunCommand")
    return list(runtime.calls)

visible_btc = run_command(buttons["BTC"])
assert visible_btc == []
control = run_command(buttons["IOST"])
assert control == [
    ("IO", "currency", "IOST_USDT"), ("SetContractType", "swap"),
    ("SetDirection", "sell"), ("Sell", -1, 1000.0, "IOST"),
]
injected_btc = run_command(f"fixture:BTC:{positions[1]['positionAmt']}:")
injected_eth = run_command(f"fixture:ETH:{positions[2]['positionAmt']}:")
assert injected_btc == [
    ("IO", "currency", "BTC_USDT"), ("SetContractType", "swap"),
    ("SetDirection", "sell"), ("Sell", -1, 0.01, "BTC"),
]
assert injected_eth == [
    ("IO", "currency", "ETH_USDT"), ("SetContractType", "swap"),
    ("SetDirection", "buy"), ("Buy", -1, 0.25, "ETH"),
]

report = {
    "strategy_id": 4426,
    "source_document_sha256": prior.FILE_SHA,
    "source_line_ranges": {"updateAccount": [101, 154], "RunCommand": [260, 276], "updateStatus": [422, 474]},
    "sources": {
        "published_strategy": prior.FMZ_PAGE,
        "pinned_strategy": prior.PIN,
        "fmz_status_buttons": "https://www.fmz.com/syntax-guide/fun/log/logstatus",
        "fmz_order_direction": "https://www.fmz.com/syntax-guide/fun/futures/exchange.setdirection",
        "fmz_cancel_request": "https://www.fmz.com/bbs-topic/5447",
        "binance_new_order": "https://developers.binance.com/docs/derivatives/usds-margined-futures/trade/rest-api/New-Order",
    },
    "staged_quote_point": {
        "poll_receive_timestamp_us": poll,
        "prior_manifest_sha256": prior.MANIFEST_SHA,
        "btc_eth": {
            asset: {"event_timestamp_us": int(first[asset]["timestamp"]),
                    "receive_timestamp_us": int(first[asset]["local_timestamp"]),
                    "sha256": manifest[asset]["bounded_slice_sha256"]}
            for asset in ("BTC", "ETH")
        },
    },
    "scope": "One shared five-second quote decision point with the published configuration and controlled BOTH positions. The published Python block uses the prior lowercase false compatibility alias. The ordinary Python fixture first raises at the missing json binding in updateAccount, then injects the standard-library module to isolate the button behavior. The status wrapper is stubbed outside button generation, the profit log is held inactive, and order methods record calls in memory.",
    "default_status": {"buttons": len(buttons), "btc_button_amount": 0, "eth_button_present": False},
    "visible_btc_calls": visible_btc,
    "visible_altcoin_control_calls": control,
    "injected_btc_calls": injected_btc,
    "injected_eth_calls": injected_eth,
    "remaining_boundary": "The manual parser accepts BTC and ETH only when a corresponding nonzero command is supplied outside the default published status-button path. It issues market calls with FMZ buy/sell directions, without explicit close directions, a cancellation call, or order-state confirmation. One-way netting can depend on actual venue order parameters and position state. No historical command, outbound order arguments, exchange acknowledgments, cancellation timestamps or paired fills were recovered.",
    "coverage": [[4426, "Pending · default BTC and ETH close controls verified", "With matched historical quotes and controlled BOTH positions, the published settings render a zero-BTC button and no ETH button. Injected nonzero commands produce market-order intents only. The default strategy has no authenticated BTC/ETH close or paired fills."]],
    "results": [],
}
output = Path(__file__).with_name("4426-default-close-control.json")
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
print(sha(output.read_bytes()))
