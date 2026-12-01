"""Cross-check frozen replay against raw spot frames, chain state, and connector methods."""
import ast
import asyncio
import gzip
import json
from datetime import datetime
from decimal import Decimal as D
from enum import Enum
from types import SimpleNamespace as NS

import replay5990 as replay

ROOT = replay.ROOT
BASE = ROOT.parent.parent / "round69" / "grid5978"


def method(path, cls, name, env):
    tree = ast.parse(path.read_text(encoding="utf8"))
    class_def = next(x for x in tree.body if isinstance(x, ast.ClassDef) and x.name == cls)
    func = next(x for x in class_def.body if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) and x.name == name)
    module = ast.parse("from __future__ import annotations")
    module.body.append(func)
    exec(compile(module, str(path), "exec"), env)
    output = env[name]
    return output.__func__ if isinstance(output, staticmethod) else output


class OrderType(Enum):
    MARKET = 1
    LIMIT = 2
    LIMIT_MAKER = 3


async def wire(base):
    gw = ROOT / "gateway.py"
    gw_wire = {}
    env = {"asyncio": asyncio, "TradeType": replay.TradeType}
    async def gateway_execute(**kwargs):
        gw_wire.update(kwargs)
        return {}

    async def retry(operation, **kwargs):
        return await operation()

    def fail(order, market, description, exception):
        raise exception

    host = NS(quantize_order_amount=lambda pair, amount: amount,
              quantize_order_price=lambda pair, price: price,
              _order_tracker=NS(fetch_order=lambda order_id: None),
              start_tracking_order=lambda **x: gw_wire.update(tracked_price=x["price"]),
              _swap_provider="uniswap/amm", network="mainnet", chain="ethereum",
              address="offline-only", _parse_dex_name=method(gw, "Gateway", "_parse_dex_name", env),
              _get_gateway_instance=lambda: NS(execute_swap=gateway_execute),
              _execute_with_retry=retry, _handle_operation_failure=fail)
    ledger = base["native_runner"]["native_sequential_proxy_ledger"]
    await method(gw, "Gateway", "_create_order", env)(
        host, replay.TradeType.BUY, "offline1", "WETH-USDT", D(1), D(ledger[0]["tracked_limit"]))
    assert gw_wire == {
        "tracked_price": D("1952.398600"), "dex": "uniswap", "trading_type": "amm",
        "base_asset": "WETH", "quote_asset": "USDT", "side": replay.TradeType.BUY,
        "amount": D(1), "network": "mainnet", "chain": "ethereum",
        "wallet_address": "offline-only", "slippage_pct": None,
    }
    spot = BASE / "binance_spot_connector.py"
    assert replay.hash(spot) == "6a88ef4dfbe2dc53f3cf7f465b76454daa7626fc81822147928cb4f21e5d41f7"
    cex_env = {"OrderType": OrderType, "TradeType": replay.TradeType,
               "CONSTANTS": NS(SIDE_BUY="BUY", SIDE_SELL="SELL",
                               ORDER_PATH_URL="/api/v3/order", TIME_IN_FORCE_GTC="GTC")}
    order_name = method(spot, "BinanceExchange", "binance_order_type", cex_env)
    cex_env["BinanceExchange"] = NS(binance_order_type=order_name)
    cex_wire = {}
    async def spot_symbol(**kwargs):
        assert kwargs == {"trading_pair": "ETH-USDT"}
        return "ETHUSDT"

    async def capture_post(**kwargs):
        cex_wire.update(kwargs)
        return {"orderId": 1, "transactTime": 1772403192250}

    host = NS(exchange_symbol_associated_to_pair=spot_symbol, _api_post=capture_post)
    await method(spot, "BinanceExchange", "_place_order", cex_env)(
        host, "offline2", "ETH-USDT", D(1), replay.TradeType.SELL, OrderType.MARKET,
        D(ledger[1]["tracked_market_price_argument"]))
    assert cex_wire == {"path_url": "/api/v3/order", "is_auth_required": True,
                        "data": {"symbol":"ETHUSDT", "side":"SELL", "quantity":"1",
                                 "type":"MARKET", "newClientOrderId":"offline2"}}
    return {"gateway": gw_wire, "binance": cex_wire}


def check_raw(execution):
    local_snap = int(execution["snapshot"]["local_timestamp"])
    exchange_snap = int(execution["snapshot"]["timestamp"])
    last_book = None
    witnesses = {}
    snapshots = []
    raw_path = ROOT / "live-shape-2213-ethusdt.jsonl.gz"
    with gzip.open(raw_path, "rt") as raw:
        for line in raw:
            stamp, payload = line.rstrip().split(" ", 1)
            local = round(datetime.fromisoformat(stamp).timestamp() * 1_000_000)
            if local > execution["receipt_us"]:
                continue
            envelope = json.loads(payload)
            value = envelope.get("data", envelope)
            if value.get("e") == "depthUpdate" and local <= local_snap:
                for price, size in value["b"]:
                    witnesses[D(price)] = (D(size), str(stamp), value["u"])
                if local == local_snap and int(value["E"]) == exchange_snap:
                    snapshots.append({"received": stamp, "first_id": value["U"], "final_id": value["u"]})
            if envelope.get("stream", "").lower() == "ethusdt@bookticker" and (
                last_book is None or local >= last_book[0]
            ):
                last_book = (local, value)
    assert len(snapshots) == 1, snapshots
    assert last_book and D(last_book[1]["b"]) == D(execution["fills"][0]["bid_price"])
    assert D(last_book[1]["B"]) == D(execution["fills"][0]["visible_size"])
    matches, other = [], []
    for row in execution["fills"]:
        price = D(row["bid_price"])
        seen = witnesses.get(price)
        if seen is None:
            other.append(str(price))
            continue
        assert seen[0] == D(row["visible_size"]), (row, seen)
        matches.append({"price": price, "size": seen[0], "received": seen[1], "final_id": seen[2]})
    assert matches and len(matches) >= 5, matches
    return {"raw_sha256": replay.hash(raw_path), "same_raw_depth_update": snapshots[0],
            "independent_best_bid": last_book,
            "matching_consumed_price_levels": matches, "not_updated_in_raw_clip": other}


def verify():
    path = ROOT / "amm-action5990.json"
    assert path.read_bytes() == (ROOT / "amm-action5990-repeat.json").read_bytes()
    base = replay.load(path)
    scope = base["chain_settlement_evidence"]
    ledger = base["native_runner"]["native_sequential_proxy_ledger"]
    execution = base["execution_depth"]
    snap = execution["snapshot"]
    candidate = base["chosen_first_candidate"]
    assert base["archival_scan"]["source_tape_hash"] == "6c6f28d44c8385e1d9e7640a84fe602d9ab31e53952f16bab2e7a89d1efb1243"
    assert 0 < candidate["second"]*10**6-int(candidate["book_row"]["local_timestamp"]) < 10**6
    assert int(snap["timestamp"]) < int(snap["local_timestamp"]) < execution["receipt_us"]
    assert execution["receipt_us"]-int(snap["local_timestamp"]) < 250_000
    previous = scope["blocks"]["24565508"]
    fill = scope["blocks"]["24565509"]
    previous_header, fill_header = previous["header"], fill["header"]
    receipt = scope["repricing_transaction"]
    quote = D(previous["router_exact_out_words"][2]) / 10**6
    buy = D(fill["router_exact_out_words"][2]) / 10**6
    fee_rate_wei = int(receipt["effectiveGasPrice"],16)
    assert previous_header["hash"] == fill_header["parentHash"]
    assert quote == D(candidate["pool_buy_quote"]) and buy == D(execution["base_purchase_USDT"])
    assert fill_header["hash"] == receipt["blockHash"] and receipt["status"] == "0x1"
    assert scope["pool_sync_log"]["transactionHash"] == receipt["transactionHash"]
    assert replay.pool_quotes(replay.get_reserves(scope["pool_sync_log"]["data"]))[0] == buy
    assert int(fill_header["gasUsed"],16)+300_000 <= int(fill_header["gasLimit"],16)
    assert int(fill_header["baseFeePerGas"],16) <= fee_rate_wei
    assert (int(previous_header["timestamp"],16)*10**6
            < ledger[0]["submitted_us"]
            < int(fill_header["timestamp"],16)*10**6
            < ledger[0]["receipt_us"] == ledger[1]["submitted_us"] < ledger[1]["receipt_us"])
    assert D(ledger[0]["tracked_limit"]) < buy <= D(execution["gateway_max_in_USDT"])
    assert D(base["native_runner"]["accepted_net_edges"]["cex_sell"]) >= D(".01")
    assert ledger[0]["venue"] == replay.AMM == base["native_runner"]["parameters"]["connector_2"]
    assert all(row["completed"] for row in ledger)
    assert sum(D(row["asset_movement"]) for row in ledger) == 0
    assert sum(D(row["consumed"]) for row in execution["fills"]) == 1
    assert all(D(row["consumed"]) <= D(row["visible_size"]) for row in execution["fills"])
    sell = sum(D(row["bid_price"])*D(row["consumed"]) for row in execution["fills"])
    assert sell == D(execution["quote_proceeds"]) == D(ledger[1]["economic_cash_usdt"])
    gross, cex_fee = sell-buy, sell*D(".001")
    gas_eth = D(300_000*fee_rate_wei)/10**18
    gas_quote = gas_eth*sell
    net = gross-cex_fee-gas_quote
    costs = base["costs"]
    assert (gross, cex_fee, gas_quote, net) == tuple(D(costs[key]) for key in (
        "gross_after_lp_swap_effect", "cex_fee_USDT", "modeled_upper_gas_USDT", "net_at_gas_cap_USDT"))
    detached_wire = asyncio.run(wire(base))
    public_raw = check_raw(execution)
    output = {"same_replay_twice": replay.hash(path), "public_raw": public_raw,
              "actual_connector_methods_detached_wire": detached_wire,
              "settlement_costs_independent": [gross, cex_fee, gas_quote, net],
              "local_chain_receipt_and_depth_sequence_valid": True}
    out = ROOT / "verification5990.json"
    out.write_text(json.dumps(output, default=str, indent=2)+"\n", encoding="utf8")
    print(json.dumps(output, default=str, indent=2))


if __name__ == "__main__":
    verify()
