
"""Replay the first causal D-Man V3 signal in a predeclared ETH archive interval."""
from argparse import ArgumentParser
import asyncio
import csv
from decimal import Decimal as D
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import sys
from types import SimpleNamespace as S
from zipfile import ZipFile

MARKET_DAY = 1769904000
CANDLE_SHA = "cba2c63c228bfe78417cd59870333264c5fc308121903afcd5cf09a07e8fc0c0"
CANDLE_NAME = "ETHUSDT-3m-2026-02-01.zip"
SEARCH_START = MARKET_DAY + 9*3600
SEARCH_END = MARKET_DAY + 14*3600
HORIZON = 2700
DRAIN = 15
BUDGET = D(2000)


def candles(file, pd):
    assert sha256(file.read_bytes()).hexdigest() == CANDLE_SHA
    assert file.with_suffix(".zip.CHECKSUM").read_text().split()[0] == CANDLE_SHA
    with ZipFile(file) as archive:
        [name] = archive.namelist()
        with archive.open(name) as pipe:
            rows = list(csv.reader(TextIOWrapper(pipe, encoding="utf8", newline="")))
    assert rows.pop(0)[:7] == ["open_time","open","high","low","close","volume","close_time"]
    assert len(rows) == 480
    values = []
    for index, row in enumerate(rows):
        open_ms, close_ms = int(row[0]), int(row[6])
        assert open_ms == (MARKET_DAY + index * 180)*1000
        assert close_ms == open_ms + 180_000 - 1
        values.append((open_ms//1000, (close_ms+1)//1000, *map(float, row[1:6])))
    return pd.DataFrame(values, columns=["timestamp","ready_s","open","high","low","close","volume"])


def setup(prior, archive, helper):
    controller_path = prior / "verify_dman5966.py"
    v3 = helper.module("round63_dman", controller_path)
    for name, digest in v3.SOURCE_SHA256.items():
        assert sha256((prior/name).read_bytes()).hexdigest() == digest
    env = v3.native_scope()
    cache = v3.CandleCache({})
    config = env["DManV3ControllerConfig"](
        id="public-eth-v3", trading_pair="ETH-USDT",
        candles_connector="binance_perpetual", candles_trading_pair="ETH-USDT",
        position_mode="HEDGE", dca_amounts_pct="", dca_spreads="0.001,0.018,0.15,0.25",
        dynamic_order_spread=False, dynamic_target=False, trailing_stop="0.015,0.005",
        total_amount_quote=BUDGET,
    )
    controller = env["DManV3Controller"](config, market_data_provider=cache)
    frame = candles(archive, v3.pd)
    return env, config, cache, controller, frame


async def first_signal(controller, cache, frame):
    scan = []
    for when in range(SEARCH_START, SEARCH_END, 180):
        eligible = frame[frame["ready_s"] <= when].tail(100)
        assert len(eligible) == 100 and eligible["ready_s"].iloc[-1] == when
        cache._time = when
        cache.series["3m"] = eligible
        await controller.update_processed_data()
        last = controller.processed_data["features"].iloc[-1]
        test = {"epoch_s": when, "signal": int(last.signal),
                "closed_at_s": int(last.ready_s), "percent_b": float(last["BBP_100_2.0_2.0"])}
        scan.append(test)
        if test["signal"]:
            return when, scan
    raise RuntimeError("No source signal during the registered interval")


async def score(args, helper, env, config, cache, controller, start, scan):
    end = start + HORIZON + DRAIN
    helper.START, helper.END = start, end
    base, host = helper.native(S(diagnostic=args.diagnostic, host=args.host,
                                 original_host=args.original_host, sources=args.sources))
    manifest, tape = helper.load_window(args.window)
    rules = helper.filters(args.metadata)
    venue = helper.Venue(base, rules, tape, 1_000_000)
    mid = venue.get_price_by_type(helper.CONNECTOR, helper.PAIR, host["PriceType"].MidPrice)
    cache.prices = {f"{helper.CONNECTOR}_{helper.PAIR}": mid}
    env["time"].time = lambda: start
    [action] = controller.determine_executor_actions()
    source = action.executor_config.model_dump()
    assert source["timestamp"] == start and source["time_limit"] == HORIZON
    assert source["take_profit"] is None and config.take_profit == D("0.02")
    values = dict(source)
    values["id"] = "public-eth-v3-1"
    for name in ("mode","side"):
        values[name] = host["DCAMode" if name=="mode" else "TradeType"][source[name].name]
    values["trailing_stop"] = S(**source["trailing_stop"])
    c = S(**values)
    assert c.leverage == 20
    sizes = [quote/price//rules.step*rules.step for quote,price in zip(c.amounts_quote, c.prices, strict=True)]
    assert all(q >= rules.min_order_size and q*p >= rules.min_notional_size
               for q,p in zip(sizes,c.prices,strict=True))
    class SingleCycleDCA(host["ReplayDCA"]):
        def adjust_order_candidates(self, connector, candidates):
            assert connector == helper.CONNECTOR
            assert all(candidate.leverage == 20 for candidate in candidates)
            planned = sum(candidate.amount * candidate.price / candidate.leverage for candidate in candidates)
            assert planned <= BUDGET / config.max_executors_per_side / c.leverage
            assert planned < helper.CAPITAL
            return candidates

    attempt = SingleCycleDCA(venue,c)
    assert attempt.status == base.Status.RUNNING
    await attempt.validate_sufficient_balance()
    assert attempt.status == base.Status.RUNNING
    next_cycle = start+1
    for tick in range(start,end):
        venue.go(tick*helper.SECOND)
        if tick >= next_cycle and attempt.status != base.Status.TERMINATED:
            before = attempt.status
            await attempt.control_task()
            next_cycle = tick+(6 if before == base.Status.SHUTTING_DOWN else 1)
            if attempt.status == base.Status.TERMINATED and attempt.open_filled_amount:
                venue.closed.append(helper.record_closed(attempt,venue))
        venue.risk([attempt] if attempt.status != base.Status.TERMINATED else [])
    funding_times = sorted({int(row["funding_timestamp"]) for _,_,row in tape["derivative_ticker"] if row["funding_timestamp"]})
    assert not any(start*helper.SECOND<=when<=end*helper.SECOND for when in funding_times)
    return {
        "candle_input_sha256": CANDLE_SHA,
        "causal_decision_candidates": scan,
        "signal_mid": str(mid),
        "controller_config": config.model_dump(mode="json"),
        "source_executor_config": action.executor_config.model_dump(mode="json"),
        "market_input": manifest, "modeled_transport_us": 1_000_000, "closed": venue.closed,
        "terminal_status": attempt.status.name, "source_exit": attempt.close_type.name if attempt.close_type else None,
        "opened_eth": str(attempt.open_filled_amount), "closed_eth": str(attempt.close_filled_amount),
        "open_orders_at_end": len(venue.resting), "modeled_order_count": len(venue.orders),
        "quote_budget_usdt": str(BUDGET), "starting_capital_usdt": str(helper.CAPITAL),
        "marked_drawdown_usdt": str(venue.mark_dd), "initial_margin_peak_usdt": str(venue.max_reserved_margin),
        "accepted_full_size_candidates_eth": list(map(str,sizes)),
        "funding_timestamps_associated_with_window_us": funding_times,
    }


async def main(args):
    sys.path.insert(0,str(args.helper.parent))
    import replay_dman5987 as helper
    import stage_dman5987 as stage
    env, config, cache, controller, frame = setup(args.prior, args.window/CANDLE_NAME, helper)
    start, scan = await first_signal(controller, cache, frame)
    print("Selected causal signal", start, scan[-1]["signal"], "of", len(scan), "tested starts", flush=True)
    if args.select_only:
        return
    stage.START,stage.END = start,start+HORIZON+DRAIN
    if args.stage:
        stage.main(args.sources,args.window)
    output = await score(args, helper, env, config, cache, controller, start, scan)
    args.output.write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print("Closed",len(output["closed"]),"opened",output["opened_eth"],"exit",output["source_exit"],flush=True)


if __name__ == "__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("prior","helper","host","original_host","diagnostic","sources","window","metadata","output"):
        p.add_argument(f"--{name.replace('_','-')}",required=True,type=Path)
    p.add_argument("--select-only",action="store_true")
    p.add_argument("--stage",action="store_true")
    asyncio.run(main(p.parse_args()))
