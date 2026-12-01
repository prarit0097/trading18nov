"""Check pinned D-Man Maker startup, venue admission, and archived first-rung witnesses."""
import argparse
import ast
import asyncio
import csv
from decimal import Decimal as D
import gzip
from hashlib import sha256
import importlib.util
import io
import json
from pathlib import Path
from types import SimpleNamespace as S
from zipfile import ZipFile

from pydantic import field_validator

START = 1769987100
PAIR = "ETH-USDT"
CONNECTOR = "binance_perpetual"
US = 1_000_000
SOURCES = (
    ("helpers.py", "878e6598793af9406ee6817c6950d1fbed0b2fd59aef1f44a04e3a8f45d81b00",
     ("parse_comma_separated_list", "parse_enum_value")),
    ("data_types.py", "a360ee1acfc9442de39a5ccb132373b4a740db955f1c7c45366cddc50d648d53",
     ("DCAMode","DCAExecutorConfig")),
    ("market_making_controller_base.py", "0e0b40ffc1f9d03f49e1fbcb24eadc115ad5ec7c0eefa62ddbc2a25cea726116",
     ("MarketMakingControllerConfigBase","MarketMakingControllerBase")),
    ("dman.py", "f2dd04831db28c79e02448d4755ba8dde8ec3d279430bec996035117af28dc39",
     ("DManMakerV2Config","DManMakerV2")),
)


def sample(path, before_s, through_s):
    with gzip.open(path, "rt", newline="") as file:
        last=0
        for r in csv.DictReader(file):
            t=int(r["local_timestamp"])
            assert last<=t
            last=t
            if t>through_s*US:
                break
            if t>=before_s*US:
                assert int(r["timestamp"])<=t and r["exchange"]=="binance-futures" and r["symbol"]=="ETHUSDT"
                yield r


def official_env(args):
    spec=importlib.util.spec_from_file_location("host5978",args.base)
    base=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    env=base.runtime(args.prior)
    source=(args.prior/"controller_base.py").read_bytes()
    filter_method=base.item(base.item(ast.parse(source).body,"ControllerBase").body,"filter_executors")
    base.bind([filter_method],"controller_base.py",env)

    class ControllerHost(base.ControllerBase):
        filter_executors=env["filter_executors"]

        def __init__(self, config, market_data_provider):
            super().__init__(config,market_data_provider)
            self.processed_data={}

    env.update({"ControllerBase":ControllerHost,"Decimal":D,"field_validator":field_validator,"StopExecutorAction":S})
    for file,digest,names in SOURCES:
        raw=(args.folder/file).read_bytes()
        assert sha256(raw).hexdigest()==digest
        base.bind([base.item(ast.parse(raw).body,n) for n in names],file,env)
    for name in ("DCAExecutorConfig","MarketMakingControllerConfigBase","DManMakerV2Config"):
        env[name].model_rebuild(_types_namespace=env)
    raw=(args.folder/"dca_executor.py").read_bytes()
    assert sha256(raw).hexdigest()=="62c41c054e4bdb6519015c3667e54064d7e8bb4526d70e865f9947ebb9f0d29e"
    executor=base.item(ast.parse(raw).body,"DCAExecutor")
    base.bind([base.item(executor.body,"is_any_amount_lower_than_min_order_size")],"dca_executor.py",env)
    return env


async def native_controls(env, mid, min_qty, min_quote, tick, step):
    class Venue:
        def __init__(self):
            self.clock=START

        def initialize_rate_sources(self,pairs):
            assert len(pairs)==1 and pairs[0].connector_name==CONNECTOR

        def time(self):
            return self.clock

        def get_price_by_type(self,connector,pair,kind):
            assert (connector,pair,kind.name)==(CONNECTOR,PAIR,"MidPrice")
            return mid

    cfg=env["DManMakerV2Config"]
    control=env["DManMakerV2"]
    venue=Venue()
    default=cfg(id="research5987")
    assert default.trading_pair=="WLD-USDT"
    assert all(isinstance(getattr(default,key),str) for key in
               ("dca_amounts","dca_spreads","buy_spreads","sell_spreads"))
    try:
        control(default,market_data_provider=venue)
    except TypeError as failure:
        error=type(failure).__name__
    else:
        raise AssertionError("Expected raw string defaults to fail")
    common={key:getattr(default,key) for key in ("dca_amounts","dca_spreads","buy_spreads","sell_spreads","position_mode")}
    market_map={CONNECTOR:S(trading_rules={PAIR:S(min_order_size=min_qty,min_notional_size=min_quote)})}
    groups={}
    for capital in (100,2000):
        c=cfg(id="research5987",trading_pair=PAIR,total_amount_quote=capital,buy_amounts_pct=None,sell_amounts_pct=None,**common)
        bot=control(c,market_data_provider=venue)
        await bot.update_processed_data()
        proposals=bot.determine_executor_actions()
        assert len(proposals)==4
        rows=[]
        for a in proposals:
            x=a.executor_config
            assert x.mode.name=="MAKER" and x.leverage==20 and x.time_limit==2700
            assert x.take_profit==D(".02") and x.stop_loss==D(".03")
            raw_prices=x.prices
            legal_price=[str(p//tick*tick) for p in raw_prices]
            legal_qty=[str((q/p)//step*step) for p,q in zip(raw_prices,x.amounts_quote,strict=True)]
            rejected=env["is_any_amount_lower_than_min_order_size"](S(config=x,connectors=market_map))
            rows.append({"level":x.level_id,"side":x.side.name,"prices":legal_price,"base_qty":legal_qty,
                         "reference_valid_is_minimum":not rejected,"native_quote_notional":list(map(str,x.amounts_quote))})
        assert all(r["reference_valid_is_minimum"]==(capital==2000) for r in rows)
        bot.executors_info=[S(is_active=True,is_trading=False,timestamp=START,id="unfilled",
                              custom_info={"level_id":"buy_0"})]
        venue.clock=START+300
        assert not bot.executors_to_refresh()
        venue.clock=START+301
        assert [x.executor_id for x in bot.executors_to_refresh()]==["unfilled"]
        bot.executors_info[0].is_trading=True
        assert not bot.executors_to_refresh()
        venue.clock=START
        groups[str(capital)]=rows
    return error,groups


def verify_signed_prints(folder, witnesses):
    path=folder/"ETHUSDT-aggTrades-2026-02-01.zip"
    digest=sha256(path.read_bytes()).hexdigest()
    assert digest==path.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    sorted_targets=sorted(witnesses,key=lambda x:int(x["first_eligible_trade"]["id"]))
    cursor=0
    with ZipFile(path) as z, z.open(z.namelist()[0]) as raw:
        for agg in csv.DictReader(io.TextIOWrapper(raw,encoding="utf8")):
            lo,hi=int(agg["first_trade_id"]),int(agg["last_trade_id"])
            while cursor<len(sorted_targets):
                item=sorted_targets[cursor]
                native=item["first_eligible_trade"]
                tid=int(native["id"])
                if tid>hi:
                    break
                assert lo<=tid
                assert D(agg["price"])==D(native["price"]) and D(agg["quantity"])>=D(native["amount"])
                assert agg["is_buyer_maker"]=="true" and native["side"]=="sell"
                assert abs(int(agg["transact_time"])*1000-int(native["timestamp"]))<=100_000
                item["official_aggregate_print"]=agg
                cursor+=1
            if cursor==len(sorted_targets):
                break
    assert cursor==len(sorted_targets)
    return {"url":"https://data.binance.vision/data/futures/um/daily/aggTrades/ETHUSDT/"+path.name,
            "sha256":digest}


def main(args):
    inputs=args.folder
    launch=list(sample(inputs/"eth-feb-quotes.csv.gz",START-2,START+1))
    opening=[x for x in launch if int(x["local_timestamp"])<=START*US][-1]
    assert 0<=START*US-int(opening["local_timestamp"])<US
    mid=(D(opening["bid_price"])+D(opening["ask_price"]))/2
    meta=json.loads(args.metadata.read_bytes())
    item=next(x for x in meta["symbols"] if x["symbol"]=="ETHUSDT")
    assert item["contractType"]=="PERPETUAL" and item["marginAsset"]=="USDT"
    filters={x["filterType"]:x for x in item["filters"]}
    min_qty=D(filters["LOT_SIZE"]["minQty"])
    min_notional=D(filters["MIN_NOTIONAL"]["notional"])
    tick=D(filters["PRICE_FILTER"]["tickSize"])
    step=D(filters["LOT_SIZE"]["stepSize"])
    env=official_env(args)
    fail,configs=asyncio.run(native_controls(env,mid,min_qty,min_notional,tick,step))

    samples=list(sample(inputs/"eth-feb-trades.csv.gz",START,START+5*60))
    witness=[]
    for lane in configs["2000"]:
        for rung,(raw_p,raw_q) in enumerate(zip(lane["prices"],lane["base_qty"],strict=True)):
            p,q=D(raw_p),D(raw_q)
            offered=(START+rung+1)*US+250_000
            eligible=[r for r in samples if int(r["timestamp"])>offered and D(r["amount"])>=q
                      and (r["side"]=="sell" and D(r["price"])<p if lane["side"]=="BUY"
                           else r["side"]=="buy" and D(r["price"])>p)]
            if eligible:
                witness.append({"level":lane["level"],"rung":rung,"resting_price":raw_p,"size":raw_q,
                                "assumed_earliest_order_acceptance_us":offered,"first_eligible_trade":eligible[0]})

    exit_time=START+2700
    close_book=[r for r in sample(inputs/"eth-feb-quotes.csv.gz",exit_time-2,exit_time+1)
                if int(r["local_timestamp"])<=exit_time*US+250_000][-1]
    latest_depth=[r for r in sample(inputs/"eth-feb-book_snapshot_5.csv.gz",exit_time-2,exit_time+1)
                  if int(r["local_timestamp"])<=exit_time*US+250_000][-1]
    for side in ("bid","ask"):
        for field in ("price","amount"):
            assert D(close_book[f"{side}_{field}"])==D(latest_depth[f"{side}s[0].{field}"])
    screens=json.loads((inputs/"predeclared-launch-screen.json").read_bytes())
    assert len(screens)==28 and sum(len(day["launch_screen"]) for day in screens)==4
    assert witness and all(r["level"].startswith("buy") for r in witness)
    signed_archive=verify_signed_prints(inputs,witness)
    out={
        "coverage":[[5987,"Pending · Published config failure and ETH ladder witnesses verified",
                     "Raw string defaults fail construction and the 100 USDT default fails all four native admission checks after explicit parsing. A 2,000 USDT ETH setup produced timestamped potential rung fills. Multiple executors share capacity and a joint fill and exit lifecycle remains unverified."]],
        "results":[],
        "source":"https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/controllers/market_making/dman_maker_v2.py",
        "startup_exception":fail,"controller_clock":"Refresh strictly after 300 seconds when active but unfilled",
        "default_reference_market":"WLD-USDT","historical_market_for_alternate":PAIR,
        "trigger_screen":{
            "method":"Outer plus inner first-tier default price threshold, with candle-open price proxy and a five-minute sampled launch clock. This screen only chooses follow-up data.",
            "dated_markets":len(screens),"candidate_windows":[x for x in screens if x["launch_screen"]]},
        "startup_book":opening,"startup_mid":str(mid),"controller_order_proposals":configs,
        "venue_filter_fixture":{
            "publisher":"https://fapi.binance.com/fapi/v1/exchangeInfo",
            "server_time":meta["serverTime"],"sha256":sha256(args.metadata.read_bytes()).hexdigest(),
            "note":"Later dated exchangeInfo capture used as a fixed filter fixture. Historical observed increments support the scale. Exact deployment risk and order limits remain unverified.",
            "qty_step":str(step),"time_limit_seconds":2700,"quote_tick":str(tick),"minimum_quote":str(min_notional)},
        "official_signed_trade_archive":signed_archive,"archived_signed_trade_count":len(samples),"independent_ladder_candidates":witness,
        "time_limit_quote_witness":close_book,"time_limit_quote_depth_confirmed":True,
        "limits":"The independent signed-trade witnesses can share an exchange print. They do not model private fills or available residual depth. A joint order/cancel/ack replay, verified held amounts and costs are needed.",
        "source_hashes":{**{x[0]:x[1] for x in SOURCES},
                         "dca_executor.py":"62c41c054e4bdb6519015c3667e54064d7e8bb4526d70e865f9947ebb9f0d29e"},
        "historical_input_sha256":{
            file.name:sha256(file.read_bytes()).hexdigest() for file in (
                inputs/"eth-feb-quotes.csv.gz",inputs/"eth-feb-trades.csv.gz",inputs/"eth-feb-book_snapshot_5.csv.gz")},
    }
    args.output.write_text(json.dumps(out,indent=2,ensure_ascii=False)+"\n",encoding="utf8",newline="\n")
    print("Native control",fail,"archived trade count",len(samples),"separate ladder print witnesses",len(witness))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("base","prior","folder","metadata","output"):
        p.add_argument(f"--{key}",required=True,type=Path)
    main(p.parse_args())
