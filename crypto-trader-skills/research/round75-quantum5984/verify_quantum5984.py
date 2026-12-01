"""Offline Quantum Grid Allocator ETH replay using the verified GridExecutor host."""
import argparse
import ast
import asyncio
from bisect import bisect_right
import csv
from decimal import Decimal as D
from hashlib import sha256
import importlib.util
import io
import json
import logging
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pandas as pd
import pandas_ta as ta
from pydantic import field_validator


PIN = "e658b7ab6fb8070da30c9404162ce29500f5cb494336662301b3a53c9ed38540"
START_USDT = D("2000")
START_ETH = D("0.005")


def load_host(path):
    spec = importlib.util.spec_from_file_location("verified_grid5978", path)
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    return base


def load_candles(path):
    all_times, all_closes, file_sha = [], [], {}
    for date in ("2026-02-28", "2026-03-01"):
        file = path / f"ETHUSDT-1s-{date}.zip"
        digest = sha256(file.read_bytes()).hexdigest()
        assert digest == file.with_suffix(".zip.CHECKSUM").read_text().split()[0]
        file_sha[file.name] = digest
        with ZipFile(file) as archive:
            rows = csv.reader(io.TextIOWrapper(archive.open(archive.namelist()[0]), encoding="utf8"))
            for row in rows:
                all_times.append(int(row[0]) // 1_000_000)
                all_closes.append(float(row[4]))
    assert len(all_times) == 172_800
    assert all_times == list(range(all_times[0], all_times[-1] + 1))
    return all_times, all_closes, file_sha


def bind_controller(base, env, inputs, market):
    path = inputs / "quantum.py"
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == PIN
    env.update({"ta": ta, "field_validator": field_validator})
    controller = ast.parse(raw, filename=path.name)
    upstream_base = ast.parse((market / "controller_base.py").read_bytes())
    source_parent = base.item(upstream_base.body, "ControllerBase")
    filter_func = base.item(source_parent.body, "filter_executors")
    base.bind([filter_func], "controller_base.py", env)

    class ControllerHost(base.ControllerBase):
        filter_executors = env["filter_executors"]

        def __init__(self, config, market_data_provider):
            super().__init__(config, market_data_provider)
            self.processed_data = {}

        def logger(self):
            return logging.getLogger("quantum5984")

    env["ControllerBase"] = ControllerHost
    names = ("QGAConfig", "QuantumGridAllocator")
    base.bind([base.item(controller.body, name) for name in names], path.name, env)
    env["QGAConfig"].model_rebuild(_types_namespace=env)
    return env["QGAConfig"], env["QuantumGridAllocator"]


def venue_type(base, candles):
    times, closes, _ = candles

    class QuantumVenue(base.ShadowVenue):
        def __init__(self, env, rules, folder, latency):
            super().__init__(env, rules, folder, latency)
            self.quote_cash = START_USDT
            self.base_cash = START_ETH

        def initialize_rate_sources(self, pairs):
            assert [(p.connector_name, p.trading_pair) for p in pairs] == [("binance", "BNB-USDT")]

        def get_balance(self, connector, asset):
            assert connector == base.MARKET
            return {"ETH": self.base_cash, "USDT": self.quote_cash}[asset]

        def get_trading_rules(self, connector, pair):
            assert connector == base.MARKET and pair == base.PAIR
            return self.rules

        def get_candles_df(self, *, connector_name, trading_pair, interval, max_records):
            assert connector_name == base.MARKET and trading_pair == base.PAIR
            assert interval == "1s" and max_records == 200
            # One full second beyond candle close is assumed before the candle is visible.
            end = bisect_right(times, int(self.current_timestamp) - 2)
            assert end >= max_records
            return pd.DataFrame({"close": closes[end-max_records:end]})

        def submit(self, args):
            if args["position_action"].name == "OPEN":
                if self.last_submit_open is not None:
                    assert self.now - self.last_submit_open >= 2 * base.US
                # The Round 69 host's three-second assertion is specific to Grid Strike.
                self.last_submit_open = None
            return super().submit(args)

    return QuantumVenue


async def run(base, env, config, Controller, Venue, folder, rules, lag):
    host = Venue(env, rules, folder, lag)
    start = base.DAY + 60
    host.go(start * base.US)
    assert host.now - host.book[0] < base.US
    controller = Controller(config, market_data_provider=host)
    assert controller.get_candles_config()[0].interval == "1s"
    await controller.update_processed_data()
    actions = controller.determine_executor_actions()
    assert len(actions) == 1
    executor_cfg = actions[0].executor_config
    assert executor_cfg.side.name == "BUY"
    assert executor_cfg.keep_position and executor_cfg.coerce_tp_to_step
    assert executor_cfg.order_frequency == 2 and executor_cfg.max_open_orders == 2
    host.native = native = env["NativeGrid"](host, executor_cfg)
    await native.validate_sufficient_balance()
    assert native.status == base.Status.RUNNING
    launch_mid = host.get_price_by_type(base.MARKET, base.PAIR, env["PriceType"].MidPrice)
    capital = host.quote_cash + host.base_cash * launch_mid
    launch_metrics = controller.metrics
    terminal_start = None
    tick = start + 1

    while tick < base.DAY + 12 * 3600:
        host.go(tick * base.US)
        running_before = native.status == base.Status.RUNNING
        await native.control_task()
        host.attach()
        host.mark_equity()
        controller.executors_info = [SimpleNamespace(is_active=native.status != base.Status.TERMINATED,
                                                      config=executor_cfg)]
        if native.status == base.Status.TERMINATED:
            break
        await controller.update_processed_data()
        assert controller.determine_executor_actions() == []
        if native.status == base.Status.SHUTTING_DOWN:
            if terminal_start is None:
                terminal_start = tick
            tick += 1 if running_before else 6
        else:
            tick += 1

    if native.status == base.Status.TERMINATED:
        assert not host.resting and not host.events
    assert native.status == base.Status.TERMINATED and native.close_type.name == "POSITION_HOLD"
    assert {r["client_order_id"] for r in native._held_position_orders} == {lot.id for lot in host.lots.values()}
    held_base = sum((lot.amount for lot in host.lots.values()), D(0))
    assert host.base_cash == START_ETH + held_base - host.fee_base_total
    for trade in host.trades:
        assert D(trade["amount_eth"]) * (D(trade["exit_price"])-D(trade["entry_price"])) == D(trade["gross_usdt"])
    assert sum((D(x["net_usdt"]) for x in host.trades), D(0)) == host.net_closed
    assert native.realized_pnl_quote == host.net_closed
    assert native.realized_fees_quote == host.gross_closed-host.net_closed
    return host, start, terminal_start, tick, launch_metrics, capital, executor_cfg


async def main(args):
    base = load_host(args.base)
    env = base.runtime(args.market)
    tracked_source = (args.inputs / "tracked_executor.py").read_bytes()
    assert sha256(tracked_source).hexdigest() == "bb567313b858df2f908f7570199ff661b3f353d51fa6692ec40476ddeda584d6"
    tracked = base.item(ast.parse(tracked_source).body, "TrackedOrder")
    base.bind([base.host_class("TrackedOrder", "ShadowTracked", [base.item(tracked.body, "price")])],
              "tracked_executor.py",env)
    Config, Controller = bind_controller(base, env, args.inputs, args.market)
    defaults = Config(id="quantum5984")
    assert defaults.portfolio_allocation == {"SOL": D(".50")}
    config = Config(id="quantum5984", portfolio_allocation={"ETH": D(".50")})
    changed = {key for key, value in defaults.model_dump().items() if config.model_dump()[key] != value}
    assert changed == {"portfolio_allocation"}
    candles = load_candles(args.inputs)
    Venue = venue_type(base, candles)
    rules, metadata_time, _ = base.venue_rules(args.market)
    before = Venue(env, rules, args.market, 250_000)
    before.go((base.DAY + 60) * base.US)
    raw_controller = Controller(config, market_data_provider=before)
    try:
        await raw_controller.update_processed_data()
    except KeyError as err:
        assert err.args == ("BBB_100_2.0",)
        startup_failure = str(err)
    else:
        raise AssertionError("Expected exact source dependency interface mismatch")

    def alias_bollinger_width(close, **params):
        result = ta.bbands(close, **params)
        assert params == {"length": 100, "std": 2.0}
        assert "BBB_100_2.0" not in result.columns
        return result.rename(columns={"BBB_100_2.0_2.0": "BBB_100_2.0"})

    env["ta"] = SimpleNamespace(bbands=alias_bollinger_width)
    runs = []
    for lag in (250_000, 1_000_000):
        runs.append(await run(base,env,config,Controller,Venue,args.market,rules,lag))
        host = runs[-1][0]
        print("Run",lag,host.native.status.name,host.native.close_type,host.net_closed,len(host.trades),host.stats,flush=True)
    linked = base.crosscheck_binance_prints(args.market, [(run[0],None,None) for run in runs])
    payload = []
    for host, start, first_stop, end, alloc, capital, cfg in runs:
        now = base.utc(end)
        result = base.summarize(host, start, first_stop, linked)
        for borrowed_field in ("fee_reserve_initial_eth", "fee_reserve_final_eth", "fee_reserve_initial_usdt_equivalent_at_reference", "initial_wallet_quote_and_fee_inventory_at_reference_usdt"):
            del result[borrowed_field]
        assert all(fill["official_aggregate_receipt"] is not None for fill in result["fills"])
        held_base = sum((lot.amount for lot in host.lots.values()), D(0))
        retained_pnl = sum((lot.amount * (host.book[1][0]-lot.execution_price) - lot.fee_quote
                           for lot in host.lots.values()), D(0))
        result.update({
            "starting_capital_usdt":str(capital),
            "launch_metrics":alloc,
            "maximum_current_open_orders":host.maximum_open_entries,
            "published_grid_config":cfg.model_dump(exclude={"timestamp","id","controller_id"}),
            "observed_grid_state":host.native.status.name,
            "terminal_cutoff_utc":now,
            "unsettled_levels":len(host.lots),
            "unsettled_base_eth":str(held_base),
            "starting_wallet_eth":str(START_ETH),
            "ending_wallet_eth":str(host.base_cash),
            "unsettled_pnl_at_indicative_bid_after_entry_fees_usdt":str(retained_pnl),
            "closed_drawdown_ratio_of_starting_wallet":str(D(result["net_closed_drawdown_usdt"])/capital),
            "held_records":host.native._held_position_orders,
            "last_book":host.book,
        })
        drawdown = D(result["net_closed_drawdown_usdt"])
        result["net_closed_drawdown_ratio_of_grid_quote_allocation"] = str(drawdown/cfg.total_amount_quote)
        payload.append(result)

    report = {"sha256_allocator":PIN,"market_input_sha256":candles[2],"unmodified_startup_key_error":startup_failure,
              "pandas_ta_version":ta.version,"pandas_version":pd.__version__,"market_filter_date":metadata_time,
              "starting_usdt":str(START_USDT), "starting_eth":str(START_ETH), "replays":payload}
    args.output.write_text(json.dumps(report,default=lambda o: o.name if hasattr(o,"name") else str(o),
                                      indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("base","market","inputs","output"):
        parser.add_argument(f"--{name}",required=True,type=Path)
    asyncio.run(main(parser.parse_args()))
