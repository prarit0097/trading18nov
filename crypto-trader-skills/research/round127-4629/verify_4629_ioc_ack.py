from argparse import ArgumentParser
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import builtins
import csv
import io
import importlib.util
import json
import sys

from bs4 import BeautifulSoup


def checked(path, expected):
    body = path.read_bytes()
    assert sha256(body).hexdigest() == expected, path
    return body


def section(page, identifier):
    start = page.find(id=identifier)
    assert start, identifier
    parts = []
    for sibling in start.next_siblings:
        if sibling.name in {"h1", "h2"}:
            break
        if sibling.name:
            parts.append(" ".join(sibling.stripped_strings))
    return " ".join(parts)


parser = ArgumentParser()
parser.add_argument("--research", type=Path, required=True)
parser.add_argument("--source", type=Path, required=True)
parser.add_argument("--trace", type=Path, required=True)
parser.add_argument("--quotes", type=Path, required=True)
parser.add_argument("--archive", type=Path, required=True)
parser.add_argument("--venue", type=Path, required=True)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()

archive_hash = "0a350de7b1a797bbab0e99e2bc29f11ab80b41a8ee738dab2c212b06df2d382e"
venue_hash = "c5517aeb999a9e40a2066696c64cfbb2dd6a2fb9dd4de819ecd15ce070e230ad"
trace_hash = "978383a9b16434d73b9e105eb7d9157f5565d51f2ba21fcdff607e8680f33ab6"
code_hash = "a9dec930fa8c870d83c910634c0114186268f304cea063b4d7ce633cc2d6c87f"
archive = BeautifulSoup(checked(args.archive, archive_hash), "html.parser")
archive_code = archive.select_one("pre").get_text()
normalized_code = "\n".join(line.rstrip() for line in archive_code.splitlines()).strip() + "\n"
assert len(normalized_code.splitlines()) == 584
assert sha256(normalized_code.encode()).hexdigest() == code_hash
assert "XMaxZone" in archive.get_text(" ", strip=True)
assert not archive.select('a[href*="/robot/"]')

venue = BeautifulSoup(checked(args.venue, venue_hash), "html.parser")
new_order = section(venue, "new-order-trade")
trade_list = section(venue, "account-trade-list-user_data")
query_order = section(venue, "query-order-user_data")
assert 'newOrderRespType ENUM NO "ACK", "RESULT", default "ACK"' in new_order
assert "the final status result of the order(FILLED or EXPIRED) will be returned directly" in new_order
assert "/fapi/v1/order" in query_order
assert all(field in query_order for field in ['"orderId"', '"origQty"', '"executedQty"', '"status"'])
assert all(field in trade_list for field in ['"orderId"', '"qty"', '"commission"', '"realizedPnl"', '"time"'])
assert "/fapi/v1/userTrades" in trade_list

sys.dont_write_bytecode = True
runtime_path = args.research / "round92-4629" / "verify4629.py"
spec = importlib.util.spec_from_file_location("round92_4629", runtime_path)
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
_, defaults = prior.read_source(args.source)
trace = json.loads(checked(args.trace, trace_hash))
opening, closing = trace["runs"][0]["closed"][0]["fills"]
assert (opening["side"], opening["quantity"], closing["side"], closing["quantity"]) == (
    "SELL", "0.004", "BUY", "0.004"
)
assert closing["before"] == "-0.004"
assert closing["target_usdt"] == 3.45
manifest_hash = trace["quotes_manifest_hash"]
manifest = json.loads(checked(args.quotes / "archive-quotes-manifest.json", manifest_hash))
eth_hash = manifest["ETH"]["bounded_slice_sha256"]
eth_quotes = csv.DictReader(io.StringIO(checked(args.quotes / "ETH.csv", eth_hash).decode()))
receipt_us = int(closing["book_receipt_us"])
quote = next(row for row in eth_quotes if int(row["local_timestamp"]) == receipt_us)
assert int(quote["timestamp"]) == closing["book_exchange_us"]
assert Decimal(quote["ask_price"]) == Decimal(closing["limit"])
assert Decimal(quote["bid_price"]) < Decimal(quote["ask_price"])
assert prior.truncate(float(Decimal(closing["before"]) * Decimal(quote["bid_price"])), 2) == closing["bid_marked_holding"]
compiled = compile(normalized_code, "archived publisher strategy", "exec")


def observe(reply_status, reply_filled, terminal_status, terminal_filled):
    runtime = prior.Runtime(compiled, defaults)
    runtime.time = float(closing["timestamp_literal"]) / 1000
    runtime.scope["json"] = json
    runtime.positions["ETH"] = Decimal(closing["before"])
    runtime.call("UpdateAccount")

    eth = runtime.scope["assets"]["ETH"]
    eth["ask_price"] = float(quote["ask_price"])
    eth["bid_price"] = float(quote["bid_price"])
    eth["ask_value"] = closing["ask_marked_holding"]
    eth["bid_value"] = closing["bid_marked_holding"]
    eth["btc_diff"] = closing["rounded_diff"]

    exchange = runtime.scope["exchange"]
    original_go = exchange.Go
    reply = {"status": reply_status, "origQty": closing["quantity"], "executedQty": reply_filled}
    exchange_logs = []
    returns_builtin_id = []
    authored_trade = runtime.scope["Trade"]

    def go(*values):
        original_go(*values)
        return SimpleNamespace(wait=lambda: reply)

    def run_trade(*values):
        returns_builtin_id.append(authored_trade(*values) is builtins.id)

    exchange.Go = go
    exchange.Log = lambda *values: exchange_logs.append(values)
    runtime.scope["Trade"] = run_trade
    runtime.call("Process")

    assert len(runtime.orders) == 1
    request = runtime.orders[0]
    assert request == {
        "symbol": "ETHUSDT", "side": "BUY", "type": "LIMIT", "timeInForce": "IOC",
        "quantity": closing["quantity"], "price": closing["limit"], "timestamp": closing["timestamp_literal"],
    }
    assert returns_builtin_id == [True]
    before_refresh = Decimal(str(eth["amount"]))
    assert before_refresh == Decimal(closing["before"])

    # This balance is a hypothetical one-way position receipt, independent of Go.wait().
    after = before_refresh + Decimal(terminal_filled)
    runtime.positions["ETH"] = after
    runtime.call("UpdateAccount")
    after_refresh = Decimal(str(eth["amount"]))
    assert after_refresh == after
    return {
        "authored_request_fields": request,
        "injected_reply": reply,
        "authored_trade_log": exchange_logs,
        "authored_attempt_counters": {
            key: runtime.fx_state.get(key, 0) for key in ("tradeNumber", "buyNumber", "sellNumber", "tradeVolume")
        },
        "author_trade_return_is_python_builtin_id": returns_builtin_id[0],
        "position_held_until_update_account": str(before_refresh),
        "hypothetical_terminal_status": terminal_status,
        "hypothetical_executed_quantity": terminal_filled,
        "position_after_injected_account_update": str(after_refresh),
        "hypothetical_position_is_flat": after_refresh == 0,
    }


cases = {
    "ack_then_zero_fill": observe("NEW", "0", "EXPIRED", "0"),
    "ack_then_partial_fill": observe("NEW", "0", "EXPIRED", "0.002"),
    "ack_then_full_fill": observe("NEW", "0", "FILLED", "0.004"),
    "counterfactual_terminal_reply": observe("EXPIRED", "0", "EXPIRED", "0"),
}
for case in cases.values():
    assert case["authored_trade_log"] == [(2, 4317.3, 0.004, "ETH")]
    assert case["authored_attempt_counters"] == {
        "tradeNumber": 1, "buyNumber": 0, "sellNumber": 1, "tradeVolume": 17.2692,
    }
assert [case["hypothetical_position_is_flat"] for case in cases.values()] == [False, False, True, False]

status = "Pending · original January capture and IOC acknowledgement limits verified"
reason = (
    "A January 27, 2022 FMZ capture preserves the same original executable. Binance's November 2021 "
    "specification defaults to ACK and documents immediate terminal status for special limit orders with RESULT. The exact "
    "source logs the same requested 0.004 ETH across injected zero, partial and full fill outcomes, "
    "then refreshes quantity from a later account position. The original signed request, accepted "
    "quantity and attributable fills are still missing."
)
report = {
    "strategy_id": 4629,
    "status": status,
    "coverage": [[4629, status, reason]],
    "results": [],
    "source_evidence": {
        "january_fmz_capture": {
            "url": "https://web.archive.org/web/20220127143046id_/https://www.fmz.com/strategy/322094",
            "sha256": archive_hash,
            "normalized_code_sha256": code_hash,
            "executable_lines": 584,
            "public_robot_link_found": False,
        },
        "november_binance_futures_specification": {
            "url": "https://web.archive.org/web/20211103091620id_/https://binance-docs.github.io/apidocs/futures/en/",
            "sha256": venue_hash,
            "new_order_response": "ACK default. Explicit RESULT returns terminal results for special limit-order time in force.",
            "query_order": "Order ID, original quantity, status and executed quantity.",
            "account_trade_list": "Order ID, fill quantity, fill price, commission, realized PnL and fill time.",
        },
        "prior_conditional_trace_sha256": trace_hash,
        "inherited_quote_manifest_sha256": manifest_hash,
        "inherited_eth_quote_slice_sha256": eth_hash,
    },
    "offline_diagnostic": {
        "scope": "The exact archived Process, Trade and UpdateAccount consume the conditional November 1 first exit inputs, a fixture FMZ host and hypothetical venue receipts. No new historical fill inference is made.",
        "exit_intent_utc": closing["utc"],
        "eth_quote_exchange_microseconds": closing["book_exchange_us"],
        "eth_quote_receipt_microseconds": receipt_us,
        "cases": cases,
        "separating_evidence": "The order log records the requested quantity for every non-None return. The built-in id return is not an exchange ID. An explicit post-order zero position supports a flat observation, while order-linked fills are needed to attribute the close.",
    },
    "next_distinct_route": "Recover an attributable November 2021 FMZ wire trace with order IDs and original account seed or contemporaneous venue order and user-trade rows joined by account, symbol and order ID. Require signed sides and quantities and consecutive one-way positions to link the opening and closing fills.",
}
body = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode()
args.out.write_bytes(body)
print(sha256(body).hexdigest(), args.out)
