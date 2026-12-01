"""Verify the pinned Hedge Asset open, funding and close in an offline ETH fixture."""

import argparse
import ast
import asyncio
import bisect
import csv
import gzip
import hashlib
import importlib.util
import io
import json
import logging
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pydantic

ROOT = Path(__file__).resolve().parent
REPORT = "nonpine-round72-hummingbot-hedge-asset-5979.json"
V2 = "hummingbot/strategy_v2/"
DAY = 1793491200
FUNDING_TIME = DAY + 8 * 3600
OPEN_DECISION = FUNDING_TIME - 5 * 60
CLOSE_DECISION = FUNDING_TIME + 5 * 60
END = CLOSE_DECISION + 2
US = 1_000_000
MARKET = "ETH-USDT"
SPOT = "binance"
PERP = "binance_perpetual"
FEE_RATE = Decimal("0.0005")
ACK_US = 1_250_000
DEPENDENCY_HASHES = {
    "r68": "2fce81e57bd216898f4d69cdf3f65cbcdce8eb5250539b4b334731554af2628c",
    "r71": "a79a10f229ebc0bf9c518e214a77582d8cd575772dc1aa4858daca0cc32119f9",
}
OWN_SOURCES = {
    "hedge_asset.py": (
        "controllers/generic/hedge_asset.py",
        "6a5e54a6cae2c9a9db4565dcf557c72d720c08f30a9f30b0c2d17c55045e23c9",
    ),
    "client_config_map.py": (
        "hummingbot/client/config/client_config_map.py",
        "57bc9d6cedfc4c9ba0f2af7684786712c6895596ef1a670fc9176da5a5dc598d",
    ),
    "market_data_provider.py": (
        "hummingbot/data_feed/market_data_provider.py",
        "cb827515faee62eca460c8596f9195f5c889503f18ec0236d505df3a8db9dfba",
    ),
}
OWN_MARKETS = {
    "ETHUSDC-spot-quotes.csv.gz": (
        "https://datasets.tardis.dev/v1/binance/quotes/2026/11/01/ETHUSDC.csv.gz",
        "8bbb7771bb233bdc229967b481570d4d10b5872f5a731d66509f4b6fcdcefda5",
    ),
    "USDCUSDT-spot-quotes.csv.gz": (
        "https://datasets.tardis.dev/v1/binance/quotes/2026/11/01/USDCUSDT.csv.gz",
        "c83107efc4a28dd5c4a7a1c7f370abb410f2870f083b2a6fcb96936b9896d63c",
    ),
    "ETHUSDT-mark-2026-11-01.zip": (
        "https://data.binance.vision/data/futures/um/daily/markPriceKlines/ETHUSDT/1m/ETHUSDT-1m-2026-11-01.zip",
        "64668a030e1bbe2c8a6a0661a0d668c41cbfb3e63490a98144c8337b76be40bb",
    ),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def utc(seconds):
    return datetime.fromtimestamp(seconds, UTC).isoformat()


def load_module(kind, path):
    assert sha(path.read_bytes()) == DEPENDENCY_HASHES[kind], path
    spec = importlib.util.spec_from_file_location(kind, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def runtime(folder, base, lifecycle):
    env, _, _ = base.runtime(folder)
    lifecycle.bind_lifecycle(base, env, folder)
    code = {
        f: ast.parse(base.verified(folder / f, digest), filename=f)
        for f, (_, digest) in {
            **base.SOURCES,
            **lifecycle.MORE_SOURCE,
            **OWN_SOURCES,
        }.items()
        if f.endswith(".py")
    }

    def pick(f, parent, *names):
        nodes = code[f].body if parent is None else base.item(code[f].body, parent).body
        return [base.item(nodes, n) for n in names]

    def use(f, parent, *names):
        base.bind(pick(f, parent, *names), f, env)

    use("hedge_asset.py", None, "HedgeAssetConfig", "HedgeAssetController")
    use("controller_base.py", "ControllerBase", "update_config")
    env["HedgeAssetController"].update_config = env["update_config"]
    env["HedgeAssetConfig"].model_rebuild(_types_namespace=env)
    use(
        "market_data_provider.py",
        "MarketDataProvider",
        "get_price_by_type",
        "get_balance",
        "get_available_balance",
    )

    env.update(
        GatewayBase=type("UnreachableGateway", (), {}),
        CONSTANTS=SimpleNamespace(
            ORDER_URL="/fapi/v1/order", POST_ORDER_LIMIT_ID="POST_ORDER"
        ),
    )
    use(
        "order_executor.py",
        "OrderExecutor",
        "place_open_order",
        "get_order_type",
        "get_order_price",
        "validate_sufficient_balance",
        "get_price_for_balance_validation",
        "process_order_completed_event",
        "executed_amount_base",
        "update_tracked_order_with_order_id",
    )
    use("binance_perpetual_derivative.py", "BinancePerpetualDerivative", "_place_order")
    balance = pick(
        "client_config_map.py", "PaperTradeConfigMap", "paper_trade_account_balance"
    )[0]
    assert isinstance(balance.value, ast.Call)
    defaults = ast.literal_eval(
        next(row.value for row in balance.value.keywords if row.arg == "default")
    )
    assert defaults["ETH"] == 20 and defaults["USDT"] == 100000
    return env, defaults


def market_manifest(base):
    existing = base.market_manifest()
    names = (
        "ETHUSDT-quotes.csv.gz",
        "ETHUSDT-funding.json",
        "ETHUSDT-fundingRate-2026-11.zip",
        base.RULES[0],
    )
    return {
        **{name: existing[name] for name in names},
        **{
            name: {"url": url, "sha256": digest}
            for name, (url, digest) in OWN_MARKETS.items()
        },
    }


@dataclass(frozen=True)
class Quote:
    received: int
    exchange: int
    bid: Decimal
    ask: Decimal
    bid_size: Decimal
    ask_size: Decimal

    @property
    def mid(self):
        return (self.bid + self.ask) / 2

    def describe(self):
        return {k: str(v) for k, v in asdict(self).items()}


class Tape:
    def __init__(self, folder, base, manifest, name, venue, symbol):
        base.verified(folder / name, manifest[name]["sha256"])
        self.quotes = []
        previous = 0
        with gzip.open(folder / name, "rt", newline="") as stream:
            for row in csv.DictReader(stream):
                loc, exch = int(row["local_timestamp"]), int(row["timestamp"])
                assert previous <= loc and exch <= loc
                previous = loc
                if loc < (OPEN_DECISION - 30) * US:
                    continue
                if loc > (END + 20) * US:
                    break
                assert row["exchange"] == venue and row["symbol"] == symbol
                q = Quote(
                    loc,
                    exch,
                    Decimal(row["bid_price"]),
                    Decimal(row["ask_price"]),
                    Decimal(row["bid_amount"]),
                    Decimal(row["ask_amount"]),
                )
                assert 0 < q.bid < q.ask and q.bid_size > 0 and q.ask_size > 0
                self.quotes.append(q)
        self.stamps = [r.received for r in self.quotes]
        assert self.stamps[0] < OPEN_DECISION * US and self.stamps[-1] > END * US

    def before(self, time):
        j = bisect.bisect_right(self.stamps, time) - 1
        assert j >= 0
        return self.quotes[j]

    def around(self, time):
        j = bisect.bisect_right(self.stamps, time)
        assert 0 < j < len(self.quotes)
        return self.quotes[j - 1], self.quotes[j]


def make_provider(env, rules, quotes, spot_inventory, collateral):
    class Capture(env["PerpetualDerivativePyBase"]):
        def set_leverage(self, trading_pair, leverage):
            self.leverage_calls.append([trading_pair, leverage])

        def set_position_mode(self, val):
            super().set_position_mode(val)
            self.position_mode = val

        def get_price_by_type(self, trading_pair, price_type):
            assert trading_pair == MARKET
            row = quotes.before(self.now_us)
            return {"MidPrice": row.mid, "BestBid": row.bid, "BestAsk": row.ask}[
                price_type.name
            ]

        def get_price(self, trading_pair, is_buy):
            return self.get_price_by_type(
                trading_pair,
                env["PriceType"].BestAsk if is_buy else env["PriceType"].BestBid,
            )

        def get_available_balance(self, asset):
            assert asset == "USDT"
            return self.virtual_collateral

        async def _place_order_and_process_update(self, *, order, **kwargs):
            self.would_submit = order
            self._order_tracker.active_orders.clear()

    perp = Capture(rules, [env["OrderType"].MARKET])
    perp.virtual_collateral = collateral
    spot = SimpleNamespace(
        get_balance=lambda asset: spot_inventory if asset == "ETH" else Decimal(0)
    )
    connectors = {SPOT: spot, PERP: perp}
    provider = SimpleNamespace(
        get_connector=lambda name: connectors[name],
        get_connector_with_fallback=lambda name: connectors[name],
        time=lambda: perp.now_us / US,
    )
    for name in ("get_price_by_type", "get_balance", "get_available_balance"):
        setattr(provider, name, env[name].__get__(provider))
    return provider, perp


async def request_and_post(env, perp, cfg, identifier, submit_us, observed_short):
    cfg.id = identifier
    capture = {}
    margin = []

    def submit(**intent):
        capture.update(intent)
        return identifier

    def check_margin(_connector, candidates):
        assert len(candidates) == 1
        c = candidates[0]
        amount = c.amount * c.price
        cover = amount + amount * FEE_RATE
        # Use a stricter model than leverage minimum: the virtual collateral covers full notional.
        if c.position_close:
            assert c.amount <= observed_short
        assert perp.virtual_collateral > cover
        margin.append((amount, cover, c.position_close))
        return candidates

    perp.now_us = submit_us
    host = SimpleNamespace(
        config=cfg,
        connectors={PERP: perp},
        _order=None,
        _partial_filled_orders=[],
        _held_position_orders=[],
        current_market_price=perp.get_price_by_type(MARKET, env["PriceType"].MidPrice),
        place_order=submit,
        logger=lambda: logging.getLogger("hedge5979"),
        stop=lambda: None,
        adjust_order_candidates=check_margin,
        is_perpetual_connector=lambda c: c == PERP,
    )
    host.executed_amount_base = env["executed_amount_base"].fget(host)
    for key in (
        "get_order_type",
        "get_order_price",
        "get_price_for_balance_validation",
    ):
        setattr(host, key, env[key].__get__(host))
    await env["validate_sufficient_balance"](host)
    env["place_open_order"](host)
    assert set(capture) == {
        "connector_name",
        "trading_pair",
        "order_type",
        "amount",
        "price",
        "side",
        "position_action",
    }
    assert (
        capture.pop("connector_name") == PERP and capture["order_type"].name == "MARKET"
    )
    capture["trade_type"] = capture.pop("side")
    perp.failure = perp.would_submit = None
    await perp._create_order(order_id=identifier, **capture)
    assert perp.failure is None and perp.would_submit is not None
    order = perp.would_submit
    encoded = {}

    async def market_id(trading_pair):
        assert trading_pair == MARKET
        return "ETHUSDT"

    async def capture_api(**api):
        encoded.update(api["data"])
        return {"orderId": identifier, "updateTime": submit_us // 1000}

    perp.exchange_symbol_associated_to_pair = market_id
    perp._api_post = capture_api
    await env["_place_order"](
        perp,
        identifier,
        MARKET,
        order["amount"],
        order["trade_type"],
        order["order_type"],
        order["price"],
        order["position_action"],
    )
    assert (
        encoded["positionSide"] == "SHORT"
        and encoded["type"] == "MARKET"
        and "reduceOnly" not in encoded
    )
    assert Decimal(encoded["quantity"]) == cfg.amount
    return host, encoded, margin[0]


def fit_ack(tape, identifier, side, decision, size):
    submit = (decision + 1) * US
    acknowledgment = decision * US + ACK_US
    previous, following = tape.around(acknowledgment)
    assert previous.received <= acknowledgment < following.received < submit + US
    assert acknowledgment - previous.received < US
    if side == "SELL":
        price, size_before, size_after, price_before = (
            following.bid,
            previous.bid_size,
            following.bid_size,
            previous.bid,
        )
    else:
        price, size_before, size_after, price_before = (
            following.ask,
            previous.ask_size,
            following.ask_size,
            previous.ask,
        )
    assert min(size_before, size_after) >= size
    assert price == price_before
    return {
        "id": identifier,
        "requested_at": utc(decision),
        "submission_us": submit,
        "assumed_ack_us": acknowledgment,
        "modeled_execution_us": following.received,
        "modeled_execution_utc": utc(following.received / US),
        "modeled_price": str(price),
        "quantity": str(size),
        "size_pre_ack": str(size_before),
        "size_post_ack": str(size_after),
        "last_observed_quote_at_ack": previous.describe(),
        "first_received_quote_after_ack": following.describe(),
        "trading_fee": str(price * size * FEE_RATE),
    }


def commit_filled_order(env, host, params, model, orchestrator, ctrl):
    qty = Decimal(model["quantity"])
    price = Decimal(model["modeled_price"])
    fee = Decimal(model["trading_fee"])
    action = host.config.position_action.name
    order = {
        "client_order_id": host.config.id,
        "order_type": params["type"],
        "trade_type": params["side"],
        "position": action,
        "executed_amount_base": str(qty),
        "executed_amount_quote": str(qty * price),
        "cumulative_fee_paid_quote": str(fee),
    }

    def from_fixture(connector, identity):
        assert connector == PERP and identity == host.config.id
        return SimpleNamespace(to_json=lambda: order)

    host.get_in_flight_order = from_fixture
    host.update_tracked_order_with_order_id = env[
        "update_tracked_order_with_order_id"
    ].__get__(host)
    env["process_order_completed_event"](
        host, None, None, SimpleNamespace(order_id=host.config.id)
    )
    assert host.close_type == env[
        "CloseType"
    ].POSITION_HOLD and host._held_position_orders == [order]
    info = SimpleNamespace(
        config=host.config,
        is_done=True,
        close_type=host.close_type,
        id=host.config.id,
        connector_name=PERP,
        trading_pair=MARKET,
        custom_info={"held_position_orders": host._held_position_orders},
        timestamp=host.config.timestamp,
    )
    orchestrator.active_executors[ctrl.config.id].append(
        SimpleNamespace(executor_info=info)
    )
    env["_update_positions_from_done_executors"](orchestrator)
    ctrl.executors_info.append(info)
    rebuild_controller_report(ctrl, orchestrator, Decimal(model["modeled_price"]))


def rebuild_controller_report(ctrl, orchestrator, price):
    ctrl.positions_held = [
        p.get_position_summary(price)
        for p in orchestrator.positions_held[ctrl.config.id]
    ]


async def hedge_lifecycle(env, rules, tape, inventory, collateral):
    provider, perp = make_provider(env, rules, tape, inventory, collateral)
    config_class = env["HedgeAssetConfig"]
    default = config_class(id="pinned-default-control")
    assert default.asset_to_hedge == "SOL" and default.hedge_trading_pair == "SOL-USDT"
    assert default.hedge_ratio == 0 and default.leverage == 20
    # Default witness validates behavior at a funded positive SOL spot balance and flat hedge.
    pv_default = SimpleNamespace(
        get_connector=lambda _: perp,
        time=lambda: OPEN_DECISION,
        get_price_by_type=lambda *_: Decimal(100),
        get_available_balance=lambda *_: collateral,
        get_balance=lambda *_: Decimal(100),
    )
    source_default = env["HedgeAssetController"](
        default, market_data_provider=pv_default
    )
    source_default.processed_data = {}
    await source_default.update_processed_data()
    assert source_default.determine_executor_actions() == []
    perp.mode_calls.clear()
    perp.leverage_calls.clear()

    configured = config_class(
        id="r72-ethereum-hedge", asset_to_hedge="ETH", hedge_trading_pair=MARKET
    )
    market_set = []

    def add_or_update(connector, pair):
        market_set.append((connector, pair))

    configured.update_markets(SimpleNamespace(add_or_update=add_or_update))
    assert market_set == [(SPOT, "ETH-USDC"), (PERP, MARKET)]
    ctrl = env["HedgeAssetController"](configured, market_data_provider=provider)
    ctrl.processed_data = {}
    assert perp.mode_calls == ["HEDGE"] and perp.leverage_calls == [[MARKET, 20]]
    orchestrator = SimpleNamespace(
        active_executors={configured.id: []},
        positions_held={configured.id: []},
        executors_ids_position_held=[],
        strategy=SimpleNamespace(connectors={PERP: perp}),
        logger=lambda: logging.getLogger("hedge5979"),
    )
    for key in ("_determine_position_side", "_find_existing_position"):
        setattr(orchestrator, key, env[key].__get__(orchestrator))

    perp.now_us = OPEN_DECISION * US
    await ctrl.update_processed_data()
    assert ctrl.determine_executor_actions() == []
    nonzero = config_class(**(configured.model_dump() | {"hedge_ratio": Decimal(1)}))
    ctrl.update_config(nonzero)
    await ctrl.update_processed_data()
    actions = ctrl.determine_executor_actions()
    assert len(actions) == 1
    first = actions[0].executor_config
    assert (
        first.side.name == "SELL"
        and first.position_action.name == "OPEN"
        and first.amount == inventory
    )
    opening = fit_ack(tape, "offline-hedge-open", "SELL", OPEN_DECISION, inventory)
    host, open_wire, open_margin = await request_and_post(
        env, perp, first, opening["id"], opening["submission_us"], Decimal(0)
    )
    perp.now_us = opening["modeled_execution_us"]
    commit_filled_order(env, host, open_wire, opening, orchestrator, ctrl)
    assert ctrl.hedge_position_size == inventory
    assert ctrl.positions_held[0].side.name == "SELL"

    checks = 0
    for now in range(OPEN_DECISION + 2, CLOSE_DECISION):
        perp.now_us = now * US
        rebuild_controller_report(ctrl, orchestrator, tape.before(now * US).mid)
        await ctrl.update_processed_data()
        if now == OPEN_DECISION + 10:
            assert not ctrl.processed_data["cool_down_time_condition"]
        if now == OPEN_DECISION + 11:
            assert ctrl.processed_data["cool_down_time_condition"]
        assert ctrl.determine_executor_actions() == []
        checks += 1

    perp.now_us = CLOSE_DECISION * US
    ctrl.update_config(configured)
    assert ctrl.config.hedge_ratio == 0
    await ctrl.update_processed_data()
    actions = ctrl.determine_executor_actions()
    assert len(actions) == 1
    last = actions[0].executor_config
    assert (
        last.side.name == "BUY"
        and last.position_action.name == "CLOSE"
        and last.amount == inventory
    )
    closing = fit_ack(tape, "offline-hedge-close", "BUY", CLOSE_DECISION, inventory)
    host, close_wire, close_margin = await request_and_post(
        env, perp, last, closing["id"], closing["submission_us"], inventory
    )
    perp.now_us = closing["modeled_execution_us"]
    commit_filled_order(env, host, close_wire, closing, orchestrator, ctrl)
    holds = orchestrator.positions_held[configured.id]
    assert (
        len(holds) == 1
        and holds[0].side.name == "SELL"
        and holds[0].net_amount_base == 0
    )
    assert ctrl.hedge_position_size == 0
    perp.now_us = END * US
    await ctrl.update_processed_data()
    assert ctrl.determine_executor_actions() == []

    return {
        "config": nonzero.model_dump(mode="json"),
        "default_config": default.model_dump(mode="json"),
        "default_positive_inventory_generated_actions": 0,
        "market_registration": market_set,
        "inventory_held_eth": str(inventory),
        "opened": opening,
        "closed": closing,
        "open_matching_futures_wire_fields": open_wire,
        "close_matching_futures_wire_fields": close_wire,
        "fixed_configuration_at_phase_entrance": {
            "at": utc(OPEN_DECISION),
            "hedge_ratio": "1",
        },
        "fixed_configuration_at_phase_exit": {
            "at": utc(CLOSE_DECISION),
            "hedge_ratio": "0",
        },
        "unchanged_target_1s_checks": checks,
        "both_market_order_models_use_named_short_bucket": True,
        "native_hold_bucket_count": len(holds),
        "native_hold_orders": sorted(holds[0].order_ids),
        "native_residual_size_eth": str(holds[0].net_amount_base),
        "native_realized_market_price_pnl_usdt": str(holds[0].realized_pnl_quote),
        "native_cumulative_fee_usdt": str(holds[0].cum_fees_quote),
        "open_budget_check_notional_and_full_cover_usdt": [
            str(x) for x in open_margin[:2]
        ],
        "close_budget_check_notional_and_full_cover_usdt": [
            str(x) for x in close_margin[:2]
        ],
    }


def funding_and_margin(folder, base, manifest, result, inventory, collateral):
    file = "ETHUSDT-funding.json"
    rows = json.loads(base.verified(folder / file, manifest[file]["sha256"]))
    monthly_zip = "ETHUSDT-fundingRate-2026-11.zip"
    official = base.zip_records(folder, manifest, monthly_zip)
    checks = {int(r["calc_time"]): Decimal(r["last_funding_rate"]) for r in official}
    assert len(rows) == 3 and all(
        checks[int(r["fundingTime"])] == Decimal(r["fundingRate"]) for r in rows
    )
    active = [
        r
        for r in rows
        if result["opened"]["modeled_execution_us"]
        < int(r["fundingTime"]) * 1000
        < result["closed"]["modeled_execution_us"]
    ]
    assert len(active) == 1
    item = active[0]
    elapsed = int(item["fundingTime"]) // 1000 - FUNDING_TIME
    assert abs(elapsed) <= 1
    enter, leave = (result[k]["modeled_execution_us"] for k in ("opened", "closed"))
    # Keep both modeled fills well outside Binance's contemporaneous uncertainty window.
    assert (
        int(item["fundingTime"]) * 1000 - enter > 60 * US
        and leave - int(item["fundingTime"]) * 1000 > 60 * US
    )
    rate = Decimal(item["fundingRate"])
    mark_price = Decimal(item["markPrice"])
    funding = inventory * mark_price * rate
    assert funding > 0

    mark_file = "ETHUSDT-mark-2026-11-01.zip"
    digest = manifest[mark_file]["sha256"]
    assert (folder / (mark_file + ".CHECKSUM")).read_text().split()[0] == digest
    with ZipFile(io.BytesIO(base.verified(folder / mark_file, digest))) as archive:
        rows = list(
            csv.DictReader(io.StringIO(archive.read(archive.namelist()[0]).decode()))
        )
    assert len(rows) == 1440
    eligible = [r for r in rows if OPEN_DECISION <= int(r["open_time"]) // 1000 <= END]
    assert len(eligible) == 11
    matching = next(r for r in eligible if int(r["open_time"]) == FUNDING_TIME * 1000)
    assert Decimal(matching["low"]) <= mark_price <= Decimal(matching["high"])
    high = max(Decimal(r["high"]) for r in eligible)
    low = min(Decimal(r["low"]) for r in eligible)
    worst_loss = (
        max(high - Decimal(result["opened"]["modeled_price"]), Decimal(0)) * inventory
    )
    price_cover = high * inventory
    worst_fees = price_cover * FEE_RATE * 2
    assert collateral - worst_loss - worst_fees > price_cover
    definition = {
        "fee_reference": "https://www.binance.com/en/support/faq/detail/360033544231",
        "funding_reference": "https://www.binance.com/en/support/faq/detail/360033525031",
        "modeled_funding_payment_usdt": str(funding),
        "funding_record": item,
        "exact_trade_fee_rate": str(FEE_RATE),
        "market_mark_window_minutes": len(eligible),
        "mark_price_range_usdt": [str(low), str(high)],
        "max_observed_absolute_notional_usdt": str(price_cover),
        "conservative_equity_at_high_mark_and_both_fees": str(
            collateral - worst_loss - worst_fees
        ),
        "scope": "Fully covered model with enough cash to cover an adverse mark move, both fees and entire observed notional. Historical maintenance-margin settings and account identity are unspecified.",
    }
    return definition, funding, int(item["fundingTime"]) * 1000


def peak_drawdown(stream):
    peaks = stream[0]
    worst = Decimal(0)
    for value in stream:
        peaks = max(value, peaks)
        worst = max(worst, peaks - value)
    return worst


def accounting(tapes, result, funding, funding_us, inventory, collateral):
    entry = Decimal(result["opened"]["modeled_price"])
    exit_price = Decimal(result["closed"]["modeled_price"])
    fees = Decimal(result["native_cumulative_fee_usdt"])
    gross_price = (entry - exit_price) * inventory
    assert gross_price == Decimal(result["native_realized_market_price_pnl_usdt"])
    assert fees == sum(Decimal(result[x]["trading_fee"]) for x in ("opened", "closed"))
    gross = gross_price + funding
    net = gross - fees

    def value(now_us):
        spot = tapes["spot"].before(now_us).mid
        fx = tapes["fx"].before(now_us).mid
        return inventory * spot * fx

    window = range(OPEN_DECISION, END + 1)
    spot_hodl = [value(second * US) for second in window]
    open_us = result["opened"]["modeled_execution_us"]
    close_us = result["closed"]["modeled_execution_us"]
    open_fee = Decimal(result["opened"]["trading_fee"])
    perp_marks = []
    perp_prefee_marks = []
    for second in window:
        now = second * US
        if now < open_us:
            pnl = before_cost = Decimal(0)
        elif now < close_us:
            exit_mark = tapes["perp"].before(now).ask
            before_cost = (entry - exit_mark) * inventory
            if now >= funding_us:
                before_cost += funding
            pnl = before_cost - open_fee - exit_mark * inventory * FEE_RATE
        else:
            pnl = net
            before_cost = gross
        perp_marks.append(pnl)
        perp_prefee_marks.append(before_cost)
    hedge_and_spot = [x + y for x, y in zip(spot_hodl, perp_marks, strict=True)]
    hedge_and_spot_prefee = [
        x + y for x, y in zip(spot_hodl, perp_prefee_marks, strict=True)
    ]
    ages = {
        n: max(t * US - tape.before(t * US).received for t in window)
        for n, tape in tapes.items()
    }
    spot_mark_change = spot_hodl[-1] - spot_hodl[0]
    return {
        "closed_perpetual_hedge": {
            "gross_price_only_usdt": str(gross_price),
            "funding_usdt": str(funding),
            "before_trading_fees_usdt": str(gross),
            "trading_fees_usdt": str(fees),
            "net_usdt": str(net),
            "marked_intratrade_drawdown_usdt": str(peak_drawdown(perp_marks)),
            "closed_equity_drawdown_usdt": str(max(Decimal(0), -net)),
            "closed_equity_drawdown_fraction_of_allocated_collateral": str(
                max(Decimal(0), -net) / collateral
            ),
        },
        "underlying_spot_inventory": {
            "ownership_assumption_eth": str(inventory),
            "start_mark_eth_value_usdt": str(spot_hodl[0]),
            "end_mark_eth_value_usdt": str(spot_hodl[-1]),
            "modeled_mark_change_usdt": str(spot_mark_change),
            "standalone_marked_drawdown_usdt": str(peak_drawdown(spot_hodl)),
            "scope": "ETH inventory stays held. Marks use ETH-USDC mid × USDC-USDT mid. No spot entry, spot sale, spot fee or acquisition basis is attributed.",
        },
        "model_hedged_inventory": {
            "initial_virtual_capital_spot_mark_plus_collateral_usdt": str(
                spot_hodl[0] + collateral
            ),
            "portfolio_mark_change_usdt": str(hedge_and_spot[-1] - hedge_and_spot[0]),
            "portfolio_marked_drawdown_usdt": str(peak_drawdown(hedge_and_spot)),
            "portfolio_before_trading_fees_mark_change_usdt": str(
                hedge_and_spot_prefee[-1] - hedge_and_spot_prefee[0]
            ),
            "portfolio_before_trading_fees_marked_drawdown_usdt": str(
                peak_drawdown(hedge_and_spot_prefee)
            ),
            "quote_max_sample_receipt_age_us": ages,
            "number_of_one_second_marks": len(perp_marks),
            "scope": "Underlying value marked on independent spot and FX quotes. Active short marks use the best observed offer and a hypothetical close fee. Execution capacity is verified at the modeled fills only. Actual modeled close uses retained source-admissible quote and settled funding.",
        },
    }


async def controller_limits(env, rules, tape, collateral):
    rule = rules[MARKET]
    market_cfg = env["HedgeAssetConfig"](
        id="native-dust-threshold",
        asset_to_hedge="ETH",
        hedge_trading_pair=MARKET,
        hedge_ratio=Decimal(1),
    )
    provider, perp = make_provider(env, rules, tape, Decimal("0.005"), collateral)
    perp.now_us = OPEN_DECISION * US
    ctrl = env["HedgeAssetController"](market_cfg, market_data_provider=provider)
    ctrl.processed_data = {}
    await ctrl.update_processed_data()
    assert ctrl.processed_data["min_notional_size_condition"]
    attempted = ctrl.determine_executor_actions()[0].executor_config
    gap = attempted.amount * attempted.price
    assert 10 < gap < rule.min_notional_size and attempted.amount == Decimal("0.005")
    await perp._create_order(
        order_id="offline-small-threshold",
        trade_type=attempted.side,
        trading_pair=MARKET,
        amount=attempted.amount,
        order_type=env["OrderType"].MARKET,
        price=Decimal("NaN"),
        position_action=attempted.position_action,
    )
    assert perp.failure is not None and perp.would_submit is None
    assert "minimum notional size" in perp.failure[1]

    # The controller reads available collateral. Venue/OrderExecutor enforcement remains separate.
    provider, perp_zero = make_provider(env, rules, tape, Decimal(20), Decimal(0))
    perp_zero.now_us = OPEN_DECISION * US
    empty = env["HedgeAssetController"](market_cfg, market_data_provider=provider)
    empty.processed_data = {}
    await empty.update_processed_data()
    assert empty.processed_data["perp_available_balance"] == 0
    assert len(empty.determine_executor_actions()) == 1

    clock = []
    market_cfg.__class__.get_controller_class = lambda _: env["HedgeAssetController"]
    engine = SimpleNamespace(
        __controller_class_cache=SimpleNamespace(
            get_or_add=lambda *_: env["HedgeAssetController"]
        ),
        backtesting_data_provider=SimpleNamespace(
            update_backtesting_time=lambda *time: clock.extend(time),
            initialize_trading_rules=lambda *_: None,
        ),
    )
    try:
        await env["run_backtesting"](engine, market_cfg, OPEN_DECISION, CLOSE_DECISION)
    except AttributeError as error:
        assert "object has no attribute 'connector_name'" in str(error)
        native = str(error)
    else:
        raise AssertionError(
            "Expected published candle runner to require one trading connector"
        )
    assert clock == [OPEN_DECISION, CLOSE_DECISION]
    return {
        "gate_fixture": "A 0.005 ETH inventory uses the recorded futures mid at the 07:55 decision. This is a request-admission control only.",
        "controller_gap_usdt": str(gap),
        "controller_min_notional_usdt": "10",
        "venue_min_notional_usdt": str(rule.min_notional_size),
        "venue_rejection": perp.failure[1],
        "controller_proposals_with_zero_available_collateral": 1,
        "detail": "OrderExecutor/venue preflight controls constrain actual admission. The zero-collateral fixture stops at controller proposal and supplies no execution result.",
        "native_candle_engine_error": native,
    }


async def evaluate(folder, base, lifecycle):
    env, seeds = runtime(folder, base, lifecycle)
    inventory = Decimal(seeds["ETH"])
    collateral = Decimal(seeds["USDT"])
    manifest = market_manifest(base)
    tapes = {
        "perp": Tape(
            folder,
            base,
            manifest,
            "ETHUSDT-quotes.csv.gz",
            "binance-futures",
            "ETHUSDT",
        ),
        "spot": Tape(
            folder, base, manifest, "ETHUSDC-spot-quotes.csv.gz", "binance", "ETHUSDC"
        ),
        "fx": Tape(
            folder, base, manifest, "USDCUSDT-spot-quotes.csv.gz", "binance", "USDCUSDT"
        ),
    }
    rules, _ = await base.rule_data(folder)
    rs = json.loads(base.verified(folder / base.RULES[0], base.RULES[2]))
    instrument = next(x for x in rs["symbols"] if x["symbol"] == "ETHUSDT")
    filters = {f["filterType"]: f for f in instrument["filters"]}
    mr = filters["MARKET_LOT_SIZE"]
    assert Decimal(mr["minQty"]) <= inventory <= Decimal(mr["maxQty"])
    assert inventory % Decimal(mr["stepSize"]) == 0
    assert rules[MARKET].min_notional_size == 20
    executed = await hedge_lifecycle(env, rules, tapes["perp"], inventory, collateral)
    limits = await controller_limits(env, rules, tapes["perp"], collateral)
    funding_receipt, funding, funding_us = funding_and_margin(
        folder, base, manifest, executed, inventory, collateral
    )
    results = accounting(tapes, executed, funding, funding_us, inventory, collateral)
    overlay = results["closed_perpetual_hedge"]
    gross, net = (
        Decimal(overlay["gross_price_only_usdt"]),
        Decimal(overlay["net_usdt"]),
    )
    fees = Decimal(overlay["trading_fees_usdt"])
    after_fees = gross - fees
    assert gross > 0 and after_fees < 0 and net == after_fees + funding
    draw = max(Decimal(0), -net)
    return {
        "strategy_id": 5979,
        "coverage": [
            [
                5979,
                "Tested · Paper-inventory ETH hedge overlay",
                (
                    "Pinned controller defaults to zero hedge. The explicitly adapted ETH scenario uses the pinned 20 ETH and 100,000 USDT public paper seed, a fixed 1→0 ratio schedule, source-admitted Binance USD-M market route and observed matching book size. "
                    "One modeled perpetual hedge closed and source HEDGE bookkeeping reconciled flat. Price, funding and trading fees are accounted for. The underlying spot holding stays open and appears only in separate mark-based metrics."
                ),
            ]
        ],
        "results": [
            {
                "id": 5979,
                "market": "ETHUSDT perp",
                "period": "2026-11-01",
                "group": "Hummingbot · Paper-inventory hedge overlay",
                "currency": "USDT",
                "interval": "10m fixed hedge cycle",
                "archive_interval": "Binance USD-M BBO and funding",
                "exit": "Source controller manual ratio reset to 0",
                "trades": 1,
                "unsettled": 0,
                "gross": float(gross),
                "after_fees": float(after_fees),
                "funding": float(funding),
                "net": float(net),
                "fees": float(fees),
                "execution": 0.0,
                "gross_wins": int(gross > 0),
                "fee_wins": int(after_fees > 0),
                "net_wins": int(net > 0),
                "gross_dd": 0.0,
                "fee_dd": float(max(Decimal(0), -after_fees)),
                "net_dd": float(draw),
                "net_dd_pct": float(draw / collateral),
            }
        ],
        "commit": base.COMMIT,
        "source_files": {
            f: {"url": base.GH + p, "sha256": h}
            for f, (p, h) in {
                **base.SOURCES,
                **lifecycle.MORE_SOURCE,
                **OWN_SOURCES,
            }.items()
        },
        "public_market_files": manifest,
        "dependency_sha256": DEPENDENCY_HASHES,
        "pinned_generic_config_defaults": {k: seeds[k] for k in ("ETH", "USDT")},
        "unscored_controller_and_connector_guards": limits,
        "documented_ratio_fields": "https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/controllers/generic/hedge_asset.py",
        "launch_selection": "Nov 1 synchronized archive. Fixed window starts five minutes before 08:00 UTC and ends five minutes after 08:00 UTC, independent of price outcomes and funding sign.",
        "sizing_basis": "ETH and USDT balances are publicly visible pinned generic paper account defaults. The model dedicates ETH to underlying inventory and the USDT seed to derivative collateral. Those are scenario balances and separate from any actual Hummingbot account.",
        "lifecycle": executed,
        "funding_and_margin": funding_receipt,
        "accounting": results,
        "metric_basis": [
            "Workbook gross is the modeled short price P&L. After-fees applies two 0.05% taker fees, and net adds the signed funding receipt. The quoted bid/ask already carries spread expense.",
            "Only the fully closed perpetual overlay counts as a tested trade. The ETH spot allocation is marked, with no terminal spot trade. Portfolio marked results and hedge-only realized results carry distinct scopes.",
            "Workbook closed drawdown is normalized to the explicit 100,000 USDT modeled derivatives collateral. Intratrade and combined portfolio marked drawdown appear only in detailed evidence.",
            "One second executor dispatch and 250ms acknowledgment are fixed scenario timings. Both market sides checked displayed capacity immediately before and after the assumed acknowledgment. Modeled execution uses the first received quote after it. Market price/size and ratio schedules do not identify actual account trades.",
        ],
        "pydantic_version": pydantic.__version__,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=ROOT)
    for key, folder, name in (
        ("r68", "round68-statarb5985", "verify_statarb5985.py"),
        ("r71", "round71-statarb5985", "verify_r71_statarb5985.py"),
    ):
        local = ROOT / name
        parser.add_argument(
            "--" + key,
            type=Path,
            default=local if local.exists() else ROOT.parent / folder / name,
        )
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    summary = asyncio.run(
        evaluate(
            args.inputs, load_module("r68", args.r68), load_module("r71", args.r71)
        )
    )
    blob = (json.dumps(summary, sort_keys=True, indent=2) + "\n").encode()
    path = ROOT / REPORT
    if args.build:
        path.write_bytes(blob)
    else:
        if not path.exists():
            path = ROOT.parent / REPORT
        assert path.read_bytes() == blob
    print("OK", REPORT, sha(blob))
    print(summary["accounting"])


if __name__ == "__main__":
    main()
