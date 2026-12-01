"""Assemble workbook rows and evidence for the exact public upstream BTC simulation."""
from decimal import Decimal as D
import json
import sys

sys.dont_write_bytecode=True
from replay_decimal_3190_r89 import CDD_BTC_SHA, CDD_ETH_SHA, TEST_START, TEST_STOP
from verify_primary_3190_r89 import INITIAL, MARKET_URL, PUBLISHER_URL, ROOT, SOURCE_URL, digest

COMPANION="fmz-native-round89-3190-upstream-roc.json"
EVIDENCE="fmz-native-round89-3190-upstream-roc-evidence.json"

def read(file):
    return json.loads((ROOT/file).read_bytes())

def save(name,obj):
    (ROOT/name).write_text(json.dumps(obj,ensure_ascii=False,default=str,indent=2)+"\n",encoding="utf8",newline="\n")

def main():
    native=read("r89-3190-native-accounting.json")
    model=read("r89-3190-causal-replay.json")
    eth_native=read("r89-3190-eth-pine-independent.json")
    v=native["verified"]
    pub=native["publisher"]
    assert v["closed_trades"]==model["native_comparison_exact_closed"]==33
    assert len(model["btc"]["orders"])==len(pub["native_filled_orders"])==56
    assert D(v["net"])+D(v["closed_fees"])==D(v["gross"])
    assert D(v["net"])==D(model["btc"]["stats"]["net"])
    assert model["btc"]["opposing_same_day_tickets"]==[]
    changes=pub["native_stats"]["all"]
    assert changes["totalTrades"]==33 and changes["totalOpenTrades"]==1
    assert sum(v["trades"][i]["exit_kind"]=="protective_stop" for i in range(33))==22
    addresses={
        "public_publisher":PUBLISHER_URL,
        "public_chart":"https://s3.tradingview.com/l/l2nAUB2f_big.png?v=1699972214",
        "original_open_pine_v1":SOURCE_URL,
        "official_strategy_execution_reference":"https://www.tradingview.com/pine-script-docs/concepts/strategies/",
        "fmz_variant":"https://www.fmz.com/lang/en/strategy/435134",
        "bitstamp_ohlc_reference":"https://www.bitstamp.net/api/#tag/Market-info/operation/GetOHLCData",
        "pinned_bitstamp_ohlc_community_mirror":MARKET_URL,
        "independent_cdd_btc_bitstamp_candles":"https://www.cryptodatadownload.com/cdd/Bitstamp_BTCUSD_d.csv",
        "eth_transfer_candles":"https://www.cryptodatadownload.com/cdd/Bitstamp_ETHUSD_d.csv",
    }
    retained=(
        "tradingview-author.html","tradingview-author.png","tradingview-author.pine","tradingview-source-response.json",
        "fmz3190-publisher.md","bitstamp-daily.csv","bitstamp-cdd-btcusd.csv","bitstamp-cdd-ethusd.csv",
        "verify_primary_3190_r89.py","replay_decimal_3190_r89.py","assemble_3190_report_r89.py",
        "r89-3190-native-accounting.json","r89-3190-causal-replay.json",
        "verify_eth_3190_r89.py","r89-3190-eth-pine-independent.json",
    )
    artifact_hashes={f:digest(ROOT/f) for f in retained}
    assert artifact_hashes["bitstamp-cdd-btcusd.csv"]==CDD_BTC_SHA
    assert artifact_hashes["bitstamp-cdd-ethusd.csv"]==CDD_ETH_SHA
    row={
        "id":3190,"market":"BTCUSD","group":"TradingView BITSTAMP:BTCUSD · exact upstream author simulator",
        "period":"2017-01-01 to 2023-11-14 UTC publisher capture",
        "exit":"Native ROC reversals and 6% protective stops",
        "interval":"1d","archive_interval":"1d","currency":"USD",
        "trades":33,"unsettled":1,"gross_wins":v["gross_wins"],"fee_wins":v["net_wins"],"net_wins":v["net_wins"],
        "gross":float(D(v["gross"])),"fees":float(D(v["closed_fees"])),"after_fees":float(D(v["net"])),
        "execution":0.0,"funding":0.0,"net":float(D(v["net"])),
        "gross_dd":float(D(v["gross_drawdown"]["absolute"])),"fee_dd":float(D(v["net_drawdown"]["absolute"])),
        "net_dd":float(D(v["net_drawdown"]["absolute"])),"net_dd_pct":float(D(v["net_drawdown"]["over_starting_seed"])),
    }
    e=model["eth"]["0.01"]["stats"]
    assert len(eth_native["orders"])==len(model["eth"]["0.01"]["orders"])==61
    assert e["closed"]==eth_native["closed_count"]==39 and e["net"]==eth_native["net"]
    assert eth_native["all_daily_equity_rows"]==2196 and len(eth_native["causal_prefix_checks"])==7
    rows=[row,{
        "id":3190,"market":"ETHUSD","group":"TradingView Pine · Bitstamp ETHUSD authored-rule transfer",
        "period":"2017-11-09 data warmup through 2023-11-14 UTC exclusive",
        "exit":"Native ROC reversals and 6% protective stops",
        "interval":"1d","archive_interval":"1d","currency":"USD",
        "trades":39,"unsettled":1,"gross_wins":e["gross_wins"],"fee_wins":e["net_wins"],"net_wins":e["net_wins"],
        "gross":float(D(e["gross"])),"fees":float(D(e["fees"])),"after_fees":float(D(e["net"])),
        "execution":0.0,"funding":0.0,"net":float(D(e["net"])),
        "gross_dd":float(D(e["gross_dd"]["absolute"])),"fee_dd":float(D(e["net_dd"]["absolute"])),
        "net_dd":float(D(e["net_dd"]["absolute"])),"net_dd_pct":float(D(e["net_dd"]["over_starting_seed"])),
    }]
    src={
        "publisher_author":"geneZ_fi (code header gsanson66)","captured_date":pub["published"],
        "public_id":pub["public_id"],"market":pub["market"],"exchange_clock":pub["exchange_bar_timezone"],
        "display_timezone":pub["display_timezone"],"publisher_settings":pub["properties"],
        "trade_clock":pub["native_settings"],"signal_window_open_ms":TEST_START,
        "last_completed_day_end_ms":TEST_STOP,"quote_tick_usd":pub["reported_tick_usd"],"publisher_timeframe":"1D",
        "fee":"0.18% on each fill side",
        "fill_model":"The public screenshot metadata specifies one USD tick for this historic chart. Three adverse simulation ticks are already included in every author fill. Gross and fee-adjusted P&L both use those actual simulator prices. Prose stating three cents differs from the stored chart tick size.",
        "position_model":"Simulator shorts use spot-reference OHLC and synthetic exposure. Its configured long and short margin fields are zero. Borrow and funding charges are absent from the author report.",
        "corrected_trade_count":"Public description counts 34. Embedded simulator marks 33 closed positions and one open long at publication.",
        "exact_closed_trade_records":v["trades"],"terminal_open":v["end_open"],
        "native_open_inclusive_net_profit":changes["netProfit"],"native_all_fees_including_open":changes["commissionPaid"],
        "native_reported_marked_max_dd":pub["native_stats"]["maxStrategyDrawDown"],
        "native_reported_marked_max_dd_ratio":pub["native_stats"]["maxStrategyDrawDownPercent"],
        "closed_trade_drawdown":v["net_drawdown"],
        "drawdown_scope":"Workbook closed drawdown fraction uses the 1,000 USD starting seed. Separate peak-relative closed drawdown and original marked drawdown are preserved.",
    }
    save(EVIDENCE,{
        "id":3190,"classification":"Exact historical upstream author simulation on BITSTAMP:BTCUSD plus independently verified ETHUSD transfer. FMZ Binance perpetual fork remains a distinct one-open-trade publication.",
        "source_urls":addresses,"artifacts_sha256":artifact_hashes,"publisher":src,
        "closed_trades_metrics":v,
        "verification":{
            "native_order_FIFO_completed":56,"independent_replay_exact_order_fills":56,"exact_closed_trade_records":33,
            "first_or_opposite_roc_and_bubble_rule":"365 daily closes, previous-bar zero cross plus same side on current bar. Bubble reversal is enabled by a 180 downward crossing after all seven prior ROC closes exceed 180. A stop closing an exposure causes the authored opposite-side order at the next open.",
            "market_matching":"Archived daily open rounds nearest to saved chart tick and fills with three ticks in trade direction. The one 2020-07-27 market-open discrepancy is corroborated by the independent CDD archived 9,941.25 open, which yields the native 9,944 buy fill. All others use the pinned mirror.",
            "stop_matching":"The trigger remains at the raw prior signal-close stop. Fill uses adverse directional rounding and three ticks. The 2017-04-20 short stop's raw trigger 1243.2846 lies below the independent observed daily high 1243.88. An integer trigger at 1244 would shift it a full day and change the subsequently allocated quantities.",
            "size_and_scope":"Quantity floors cashOrder / prior signal close to six decimals. Fixed-ratio cash size changes by 200 USD for each completed 400 USD equity tier. All journal prices, order sides, quantities, timestamps and per-trade cash equal the independent reconstruction."
        },
        "scoped_eth_transfer":{
            "score_status":"Separate verified historical transfer of the exact upstream author v1.0 Pine script to Bitstamp ETHUSD.",
            "warmup":"Bitstamp ETHUSD daily candles from 2017-11-09. The first modeled order occurs on 2019-09-19. Same coded time gate and same publication-day cutoff.",
            "execution":"The transfer uses a declared USD 0.01 price tick for the three-tick simulator slippage and a floored six-decimal quantity. Its counterfactual one-USD tick model is recorded separately. The publisher's ETH settings are unavailable.",
            "market_risk":"Same initial 1000 USD, 0.18% fees, synthetic shorts without modeled funding or borrow, and zero margin settings. Drawdown uses ending daily equity or realized closed ledgers as labeled.",
            "opposing_same_day_tickets":model["eth"]["0.01"]["opposing_same_day_tickets"],
            "independent_check":"Unmodified author Pine v1.0 independently reproduces all 61 orders, all 39 closed trades, and all 2196 marked daily equity observations on provider input. Seven clipped-prefix checks preserve the earlier fills and closes.",
            "causal_prefix_checks":eth_native["causal_prefix_checks"],
            "runtime_sha256":eth_native["runtime_sha256"],
            "alternative_tick_models":{"USD_0.01":e,"USD_1":model["eth"]["1"]["stats"]}
        },
        "fmz_fork":"FMZ archives use a separate BTC perpetual caption and market, 50,000 USDT cash bridge, default 200 bubble threshold and 10% stop, and unconditional inRange. Its own publisher figure has zero closed trades. This companion uses the upstream original authored spot-reference simulator.",
        "results":rows,
    })
    save(COMPANION,{
        "classification":"Exact upstream author simulation BTC scope and verified ETH transfer. FMZ 2023 Binance fork has a distinct native publication.",
        "coverage":[[3190,"Tested · exact authored BTC and verified ETH transfer",
            "Recovered upstream public TradingView report with 56 fills, 33 closed BTCUSD positions and one open long. Independent causal replay exactly matches all dates, prices, sizes and cash with the authored price clock, fee and risk rules. A distinct ETH transfer closes 39 trades with two exact execution-engine witnesses. FMZ BTC perpetual fork has zero native closes."]],
        "results":rows,"source_report":EVIDENCE,"source_report_sha256":digest(ROOT/EVIDENCE),"verifier":"assemble_3190_report_r89.py",
    })
    print("closed",row["trades"],"wins",row["net_wins"],"gross",row["gross"],"closed fee",row["fees"],"net",row["net"],"DD",row["net_dd"],flush=True)
    print("EVIDENCE",digest(ROOT/EVIDENCE),"COMPANION",digest(ROOT/COMPANION),flush=True)

if __name__=="__main__":
    main()
