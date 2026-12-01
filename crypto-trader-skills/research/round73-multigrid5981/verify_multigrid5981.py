"""Verify publisher settings, exact pinned controller paths and public market evidence."""

import argparse
import ast
import asyncio
from collections import Counter, defaultdict
from decimal import Decimal as D
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import yaml


ROOT = Path(__file__).resolve().parent
REV = "3351adad0a09f6a57a202219d3e52fe794672421"
REPORT = "nonpine-round73-hummingbot-multi-grid-5981.json"
BASE_HASH = "124424757b52a872a82d771726c96a69aeb477beef30794e24ecd72f8ab38adf"
DERIVE = "hummingbot/connector/derivative/derive_perpetual/"
OWN_SOURCES = {
    "multi_grid_strike.py": ("controllers/generic/multi_grid_strike.py", "a0061cffa61afbdb0e61c5b61dbf01de235c80494daa511240aa1f9d44c5c804"),
    "v2_with_controllers.py": ("scripts/v2_with_controllers.py", "3de6403017eef1f6053ab2e92a6fd2f933304b6344bcbdb0033831cae20e13ad"),
    "perpetual_derivative_py_base.py": ("hummingbot/connector/perpetual_derivative_py_base.py", "330ce8b40deb1f6d7e08b5515a37ec737ea247650b870406ed4d4e0b98e5fa2e"),
    "derive_perpetual_derivative.py": (DERIVE + "derive_perpetual_derivative.py", "90931991d1e8292a56ea13c4955d40084767612c16927c124b2a6059ab99cdc7"),
    "derive_perpetual_web_utils.py": (DERIVE + "derive_perpetual_web_utils.py", "522286dc8d861584a33d9346728151995f43bb3d5fd05e30f9fe916fd166ad28"),
    "derive_perpetual_api_order_book_data_source.py": (DERIVE + "derive_perpetual_api_order_book_data_source.py", "80652710e907063fa26b9ef4630239f6d156b7517944c7a9baeaca6c0f5c2dae"),
}
DATA_HASHES = {
    "public-deriveperp1.yml": "edeff245439bf14a89db140c4c17256c77f033f7c1b39c11458fbc6efa23bc56",
    "public-multiplegsderive2.yml": "7afda481c348321ed6c89719064f0d654ff004b5cabcc546295aa1a881f21b32",
    "derive-eth-perp-prints-2025-10-27.json": "c6e321ae3dead0e5ddfb25f9057cb3b679511d54a26ebd7ffcec7f9016f6edf9",
    "derive-eth-perp-prints-2025-10-30.json": "549e6e1dc89c591891dd219f71f17f08b4455c445a0606fbc0fbd4ba532dd47f",
    "derive-eth-perp-prints-2025-11-05.json": "f00193870e71dc5f1941f661d098a6948231daf57946533289ce8a4ec7f912eb",
    "derive-eth-perp-funding.json": "429f360fb1ae453360cd0927a67fa18671bf95c98a17f8e275ffbb84d181aff2",
    "derive-openapi.json": "47021314ae54000303574d4ae65ea91b170bf73644d2e44381ee6fc28f612e80",
}
CONFIG_ARCHIVE = "https://github.com/user-attachments/files/23389715/conf.%2B.data.zip"
CONFIG_ARCHIVE_HASH = "daea570dd51473a5f2ef98d50b8c6bb9bf62357dd8aaaa9aba7ac5ab736b7c63"
ARCHIVE_MEMBERS = {
    "deriveperp1.yml": "fe75b87a0da1fe9ef75337dfde4868cba90e44d765ada1f4f8a0e030b0d2e28a",
    "multiplegsderive2.yml": "240378f46c509066ee370eff386c64d79899c4c8d1a2a7b2d317facfbee9b6d8",
}


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def load(path, expected):
    raw = path.read_bytes()
    assert sha(raw) == expected, path
    return raw


def helper(path):
    load(path, BASE_HASH)
    spec = importlib.util.spec_from_file_location("grid5978", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replay(folder, base):
    env = base.runtime(folder)
    trees = {name: ast.parse(load(folder / name, item[1])).body for name, item in OWN_SOURCES.items()}

    def methods(file, name, *selected):
        body = base.item(trees[file], name).body
        return [base.item(body, item) for item in selected]

    class Provider:
        def __init__(self, mid):
            self.mid = D(mid)

        def initialize_rate_sources(self, pairs):
            self.pairs = pairs

        def get_price_by_type(self, connector, pair, price_type):
            assert price_type == env["PriceType"].MidPrice
            return self.mid

        def time(self):
            return 1761523200

    class ControllerHarness:
        def __init__(self, config, mid):
            self.config = config
            self.market_data_provider = Provider(mid)
            self.executors_info = []

    class ConnectorHarness:
        def __init__(self):
            self.errors = []
            self._instrument_ticker = []

        def logger(self):
            return SimpleNamespace(error=self.errors.append)

        def _set_trading_pair_symbol_map(self, mapping):
            self.symbols = mapping

    class Stop(SimpleNamespace):
        pass

    def unexpected_network_task(*args):
        raise AssertionError("unsupported HEDGE should never start a task")

    env.update(ControllerBase=ControllerHarness, ConnectorHarness=ConnectorHarness, bidict=dict,
               web_utils=SimpleNamespace(), combine_to_hb_trading_pair=lambda a, b: f"{a}-{b}",
               StopExecutorAction=Stop, safe_ensure_future=unexpected_network_task)
    web_utils = "derive_perpetual_web_utils.py"
    base.bind([base.item(trees[web_utils], "is_exchange_information_valid")], web_utils, env)
    env["web_utils"].is_exchange_information_valid = env["is_exchange_information_valid"]
    config_file = "multi_grid_strike.py"
    base.bind([base.item(trees[config_file], c) for c in
              ("GridConfig", "MultiGridStrikeConfig", "MultiGridStrike")], config_file, env)
    for model_name in ("GridConfig", "MultiGridStrikeConfig"):
        env[model_name].model_rebuild(_types_namespace=env)
    controller_class = base.item(ast.parse((folder / "controller_base.py").read_bytes()).body, "ControllerBase")
    base.bind([base.item(controller_class.body, "update_config")], "controller_base.py", env)
    ControllerHarness.update_config = env["update_config"]

    pin = "derive_perpetual_derivative.py"
    connector = methods(pin, "DerivePerpetualDerivative", "supported_position_modes", "_set_trading_pair_leverage",
                        "get_max_leverage", "_instrument_for_trading_pair", "_initialize_trading_pair_symbols_from_exchange_info")
    connector += methods("perpetual_derivative_py_base.py", "PerpetualDerivativePyBase", "set_position_mode")
    base.bind([base.host_class("BoundDerive", "ConnectorHarness", connector)], pin, env)
    settings_method = methods("v2_with_controllers.py", "V2WithControllers", "apply_initial_setting")[0]
    base.bind([settings_method], "v2_with_controllers.py", env)
    book_method = methods("derive_perpetual_api_order_book_data_source.py", "DerivePerpetualAPIOrderBookDataSource",
                          "_request_order_book_snapshot")[0]
    assert "Derive publishes whole books on the orderbook channel" in ast.get_docstring(book_method)

    cfg = env["MultiGridStrikeConfig"]
    strategy = env["MultiGridStrike"]
    eth_yaml = yaml.safe_load(load(folder / "public-deriveperp1.yml", DATA_HASHES["public-deriveperp1.yml"]))
    ena_yaml = yaml.safe_load(load(folder / "public-multiplegsderive2.yml", DATA_HASHES["public-multiplegsderive2.yml"]))
    eth = cfg(**eth_yaml, id="published-eth")
    ena = cfg(**ena_yaml, id="published-ena")
    assert len(eth.grids) == 1 and len(ena.grids) == 2
    assert strategy(cfg(id="zero"), "4300").determine_executor_actions() == []
    case = strategy(eth, "4300")
    allocation = case.determine_executor_actions()[0].executor_config
    assert allocation.total_amount_quote == 2697 and allocation.leverage == 5
    assert allocation.side == env["TradeType"].BUY
    assert allocation.triple_barrier_config.take_profit == D("0.008")
    assert allocation.triple_barrier_config.open_order_type == env["OrderType"].LIMIT_MAKER
    assert allocation.triple_barrier_config.take_profit_order_type == env["OrderType"].LIMIT_MAKER
    assert allocation.triple_barrier_config.time_limit is None
    ena_native = strategy(ena, "0.42")
    assert all(g.enabled and g.start_price > g.end_price for g in ena.grids)
    for price in ("0.37", "0.39", "0.41", "0.42", "0.47"):
        ena_native.market_data_provider.mid = D(price)
        assert ena_native.determine_executor_actions() == []

    connector = env["BoundDerive"]()
    instrument = {"instrument_name": "ETH-PERP", "base_currency": "ETH", "quote_currency": "USDC"}
    connector._initialize_trading_pair_symbols_from_exchange_info([instrument])
    assert connector.symbols == {"ETH-PERP": "ETH-USDC"}
    leverage_calls = []
    connector.set_leverage = lambda **kwargs: leverage_calls.append(kwargs)
    env["apply_initial_setting"](SimpleNamespace(
        controllers={eth.id: case}, max_pnl_by_controller={}, is_perpetual=lambda name: name == "derive_perpetual",
        connectors={"derive_perpetual": connector},
    ))
    assert leverage_calls == [{"leverage": 5, "trading_pair": "ETH-USDC"}]
    assert connector.supported_position_modes() == [env["PositionMode"].ONEWAY]
    assert len(connector.errors) == 1 and "not supported. Mode not set." in connector.errors[0]
    accepted, reason = asyncio.run(connector._set_trading_pair_leverage("ETH-USDC", 5))
    assert not accepted and "requested 5x was not applied" in reason

    def grid(**changes):
        return env["GridConfig"](**{**eth_yaml["grids"][0], "amount_quote_pct": "0.75", **changes})

    def proposals(*grids):
        fixture = strategy(cfg(**{**eth_yaml, "grids": list(grids)}, id="fixture"), "4300")
        return fixture, [action.executor_config for action in fixture.determine_executor_actions()]

    _, separate = proposals(grid(grid_id="a"), grid(grid_id="b"))
    assert sum(x.total_amount_quote for x in separate) == 450
    duplicate, configs = proposals(grid(grid_id="same"), grid(grid_id="same"))
    assert [x.level_id for x in configs] == ["same", "same"]
    duplicate.executors_info = [SimpleNamespace(id=ident, is_active=True, config=config)
                                for ident, config in zip(("first", "second"), configs)]
    asyncio.run(duplicate.update_processed_data())
    assert duplicate.get_executor_by_grid_id("same").id == "second"
    duplicate.update_config(cfg(**{**eth_yaml, "grids": []}, id="fixture"))
    stops = duplicate.determine_executor_actions()
    assert [a.executor_id for a in stops] == ["second"] and all(isinstance(a, Stop) for a in stops)

    case.executors_info = [SimpleNamespace(id="old", is_active=True, config=allocation)]
    asyncio.run(case.update_processed_data())
    case.update_config(cfg(**{**eth_yaml, "grids": [grid(start_price=4200)]}, id=eth.id))
    assert not case.determine_executor_actions() and case.executors_info[0].config.start_price == 4100
    case.executors_info[0].is_active = False
    asyncio.run(case.update_processed_data())
    assert case.determine_executor_actions() == []
    case.executors_info.clear()
    assert case.determine_executor_actions()[0].executor_config.start_price == 4200

    return {
        "eth_public_parameters": eth_yaml,
        "ena_public_parameters": ena_yaml,
        "eth_controller_quote_allocation_usdc": str(allocation.total_amount_quote),
        "book_capture_requirement": "causally prior timestamped full-book snapshot from the Derive orderbook stream",
        "eth_position_mode_error": connector.errors[0], "eth_leverage_applied": accepted,
        "eth_leverage_reason": reason, "eth_mapping": connector.symbols,
        "synthetic_control_clock": {"utc_epoch_s": 1761523200, "mid_usdc": "4300"},
        "isolated_fixtures": {
            "default_empty_admissions": 0,
            "duplicate_ids_create": [x.level_id for x in configs],
            "duplicate_ids_stop": [a.executor_id for a in stops],
            "quote_for_two_75_pct_grids_usdc": "450",
            "changed_bounds_keep_active_executor_at_original_bounds": True,
            "inactive_report_blocks_recreate_until_removed": True,
            "ena_inverted_enabled_ranges_are_mathematically_inadmissible": True,
        },
    }


def tape(folder):
    raw = {name: json.loads(load(folder / name, expected)) for name, expected in DATA_HASHES.items()
           if name.endswith(".json")}
    sessions = []
    for name, day in sorted((name, data) for name, data in raw.items() if "-prints-" in name):
        groups = defaultdict(list)
        for row in day["rows"]:
            assert day["params"]["from_timestamp"] <= row["timestamp"] <= day["params"]["to_timestamp"]
            assert row["instrument_name"] == "ETH-PERP"
            groups[row["trade_id"]].append(row)
        takers = []
        for pair in groups.values():
            maker, taker = pair
            assert (maker["liquidity_role"], taker["liquidity_role"]) == ("maker", "taker")
            assert {maker["direction"], taker["direction"]} == {"buy", "sell"}
            assert all(maker[k] == taker[k] for k in ("timestamp", "trade_price", "trade_amount",
                                                       "is_rfq", "is_block_trade", "batch_status"))
            if taker["batch_status"] == "Settled" and not (taker["is_rfq"] or taker["is_block_trade"]):
                takers.append(taker)
        prices = [D(row["trade_price"]) for row in takers]
        sessions.append({
            "day_utc": day["day_utc"], "records": len(day["rows"]), "unique_reported_trade_ids": len(groups),
            "eligible_settled_non_rfq_non_block_trade_ids": len(takers),
            "taker_counts_by_side": dict(Counter(row["direction"] for row in takers)),
            "matched_eth_amount": str(sum(D(row["trade_amount"]) for row in takers)),
            "min_print_usdc": str(min(prices)), "max_print_usdc": str(max(prices)),
            "earliest_timestamp_ms": takers[0]["timestamp"], "latest_timestamp_ms": takers[-1]["timestamp"],
            "prints_in_published_entry_band": sum(D("4100") <= p <= D("4500") for p in prices),
            "source": day["url"], "normalized_input_sha256": DATA_HASHES[name],
        })
    assert [s["prints_in_published_entry_band"] for s in sessions] == [97, 0, 0]
    funding = {day: len(record["rows"]) for day, record in raw["derive-eth-perp-funding.json"].items()}
    assert list(funding.values()) == [0, 0, 0, 24]
    api = raw["derive-openapi.json"]["paths"]
    assert "/public/get_trade_history" in api and "/public/get_funding_rate_history" in api
    assert all("order_book" not in path and "orderbook" not in path for path in api if path.startswith("/public/"))
    ticker = api["/public/get_ticker"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    ticker = raw["derive-openapi.json"]["components"]["schemas"][ticker["$ref"].rsplit("/", 1)[-1]]
    assert list(ticker["properties"]) == ["instrument_name"]
    return {"utc_trade_sessions": sessions, "dated_funding_counts": funding,
            "public_rest_ticker_fields": ["instrument_name"], "public_rest_historical_bbo_route_in_captured_schema": None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=ROOT)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    base = helper(args.base)
    proof = {
        "coverage": [[5981, "Pending · Published one-grid ETH input and dated Derive prints verified",
                      "Public Derive ETH config uses a single grid, allocates 899% of declared quote and requests unsupported HEDGE plus unapplied 5x. 1,590 settled regular prints verified across three days, including 97 in-band. Timestamped Derive BBO and applicable 2025 funding were unavailable in examined sources. No admissible authored BTC/ETH multi-grid portfolio or scored fills."]],
        "results": [], "strategy_id": 5981, "pinned_revision": REV, "source_files": OWN_SOURCES,
        "public_data_sha256": DATA_HASHES, "config_archive": CONFIG_ARCHIVE,
        "config_archive_sha256": CONFIG_ARCHIVE_HASH, "config_members_sha256": ARCHIVE_MEMBERS,
        "sources": {
            "publisher_introduction": "https://github.com/hummingbot/hummingbot/pull/7711",
            "independent_config_publication": "https://github.com/hummingbot/hummingbot/issues/7845",
            "api_usage_without_numeric_config": "https://github.com/hummingbot/hummingbot-api/pull/174",
            "derive_public_request_schema": "https://docs.derive.xyz/openapi.json",
        },
        "source_replay": replay(args.folder, base), "market_evidence": tape(args.folder),
        "evaluation_scope": "Archive diagnostics and exact offline controller decisions only. Oct 27 is a nearby pre-publication tape-only diagnostic day, not a known deployment. Prints are settled price and aggressor observations, not a BBO or resting orders that can be attributed to this configuration. The fixture mid is synthetic. No fees, fills, return, win rate or drawdown are imputed.",
        "next_evidence_needed": "An eligible BTC/ETH multi-grid configuration with source-supported effective position mode/collateral, time-linked Derive BBO and signed trade capacity, plus funding, fee eligibility and closed inventory evidence.",
    }
    blob = (json.dumps(proof, sort_keys=True, ensure_ascii=False, indent=2) + "\n").encode()
    target = args.folder / REPORT
    if args.write:
        target.write_bytes(blob)
    else:
        assert target.read_bytes() == blob, "saved report differs from source replay"
    print("Verified #5981 pinned, public config and Derive tape checkpoints. Report sha256:", sha(blob))


if __name__ == "__main__":
    main()
