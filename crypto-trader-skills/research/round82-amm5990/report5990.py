"""Seal report and workbook row for the conditional historical AMM route."""
import json
from decimal import Decimal as D

import replay5990 as replay
from verify_pool5990 import verify_pool

ROOT = replay.ROOT
NAME = "nonpine-round82-hummingbot-amm-arb-5990"
COSTS = ["gross_after_lp_swap_effect", "cex_fee_USDT", "modeled_upper_gas_USDT", "net_at_gas_cap_USDT"]


def emit(name, payload):
    (ROOT / name).write_text(json.dumps(payload, indent=2, default=str)+"\n", encoding="utf8")


def main():
    evidence = replay.load(ROOT / "amm-action5990.json")
    verify = replay.load(ROOT / "verification5990.json")
    assert verify["same_replay_twice"] == replay.hash(ROOT / "amm-action5990.json")
    assert len(verify["public_raw"]["matching_consumed_price_levels"]) == 10
    costs = evidence["costs"]
    pool_gross, cex_fee, gas, net = (D(costs[n]) for n in COSTS)
    ledger = evidence["native_runner"]["native_sequential_proxy_ledger"]
    route = evidence["chain_settlement_evidence"]
    reserve_base, reserve_quote = replay.get_reserves(route["pool_sync_log"]["data"])
    fee_free_pool_cost = D((reserve_quote*replay.W)//(reserve_base-replay.W)+1)/replay.US
    settled_pool_cost = -D(ledger[0]["economic_cash_usdt"])
    pool_fee_increment = settled_pool_cost-fee_free_pool_cost
    turnover_gross = pool_gross+pool_fee_increment
    fees = pool_fee_increment+cex_fee+gas
    assert turnover_gross-fees == net < pool_gross-cex_fee < 0 < turnover_gross
    opening = evidence["chosen_first_candidate"]
    opening_mid = (D(opening["bid"])+D(opening["ask"]))/2
    capital = 4000+4*opening_mid
    period = "2026-03-01 22:13:08.250 to 22:13:12.250 UTC"
    c = replay.load(ROOT / "public-univ2-chain5990.json")
    assert len(c["sync_events"]) == 1367
    assert replay.get_reserves(c["last_reserves"]) == replay.get_reserves(c["sync_events"][-1]["data"])
    result = {
        "id":5990,
        "group":"Hummingbot AMM arb V1 / sequential configurable alternative",
        "market":"Ethereum Uniswap V2 WETH/USDT + Binance spot ETHUSDT",
        "quote_currency":"USDT",
        "period":period,
        "exit":"1 WETH exact-out buy and 1 ETH market sell after modeled AMM confirmation, price exposure offset. Gas is capped and modeled.",
        "interval":"1s strategy clock, next-block inclusion plus 1s receipt relay, 250ms exchange depth replay",
        "trades":1,"unsettled":0,"gross_wins":1,"fee_wins":0,"net_wins":0,
        "gross":float(turnover_gross),"fees":float(fees),"after_fees":float(net),"net":float(net),
        "execution":0,"funding":0,"gross_dd":0,"fee_dd":float(-net),"net_dd":float(-net),
        "net_dd_pct":float(-net/capital),
        "realized_gross":float(turnover_gross),"realized_after_fees":float(net),"realized_net":float(net),
    }
    coverage = [[5990,"Tested · historical conditional ETH route",
                 "Exact official AMM decision and detached connector methods. First eligible 1 ETH alternate Uniswap/Binance route loses after fees. Next-block inclusion, relay, market-order latency and gas cap are modeled. Original Binance–Balancer startup mock has no authenticated deployment."]]
    companion = {"coverage":coverage, "results":[result], "source_report":NAME+".json"}
    report = {
        "id":5990,
        "result_class":"historical conditional replay, no venue submission",
        "coverage":coverage,
        "gateway_pool_registry":verify_pool(),
        "source": {
            "engine_pin":replay.PIN,"gateway_v217_pin":replay.GATEWAY,
            "pin_sha256": evidence["source_receipts"],
            "strategy":"https://github.com/hummingbot/hummingbot/tree/"+replay.PIN+"/hummingbot/strategy/amm_arb",
            "publisher_startup_mock":"https://github.com/hummingbot/hummingbot/blob/"+replay.PIN+"/test/hummingbot/strategy/amm_arb/test_amm_arb_start.py",
            "official_strategy_docs":"https://hummingbot.org/strategies/v1-strategies/amm-arbitrage/",
            "official_connector_docs":"https://hummingbot.org/exchanges/gateway/uniswap/",
            "official_gateway":"https://github.com/hummingbot/gateway/tree/"+replay.GATEWAY+"/src/connectors/uniswap",
            "actual_original_defaults":{"strategy":"amm_arb","connector_1":None,"connector_2":None,
                "market_1":None,"market_2":None,"amount":None,"min_profitability_pct":1,
                "cex_slippage_buffer_pct":0,"amm_slippage_buffer_pct":1,"concurrent_submission":False,
                "rate_oracle_enabled":True},
            "startup_unit_test_parameters":evidence["authored_startup_mock"],
            "scope_conclusion":"Authored native arbitrage logic and orders. The startup test mocks Binance and Balancer, and patches startup plumbing. No executable original Balancer deployment, date, pool, wallet funding, or fill receipt was established. The production template asks the operator to supply connector, pair and amount."
        },
        "historical_scope": {
            "purpose":"One unchanged decision-body and actual detached connector-wire engineering witness, not an estimated win probability or performance forecast",
            "date_selection":"March 1 selected before exploring AMM outcomes to reuse an already pinned independent Binance spot tape originally used for ID 5978, which had a different selection rule and strategy. Engine evaluates all eligible one-second ticks until the first one qualifying; no margin threshold or size sweep.",
            "timeframe":period,"mainnet_chain_id":1,
            "factory":c["factory"],"pool":c["pool"],"token0":c["token0"],"token1":c["token1"],
            "onchain_archival_provider":c["rpc"],"chain_blocks":[c["first_block"],c["last_block"]],
            "pool_sync_events":len(c["sync_events"]),"seconds_with_visible_quote":evidence["archival_scan"]["verified_seconds"],
            "selected_inputs":opening,
            "corroborating_actual_public_transaction":"https://etherscan.io/tx/"+route["repricing_transaction"]["transactionHash"],
            "observed_effect":"A genuine same-pool transaction changed the Router02 one-WETH exact-output cost between quote block 24565508 and target block 24565509 from 1933.067921 to 1964.167661 USDT. The public receipt belongs to the historical pool move.",
            "fixture":"Pin documented Uniswap classic AMM on Ethereum and Binance spot. Equivalent ETH/WETH underlying with common USDT quote. Size one from publisher unit mock, operator-supplied venues, original default 1% edge and source buffer defaults. Start with 2000 USDT and 2 base assets per venue, plus separate reserved gas. The compatible operator state preregisters the exact WETH/USDT pool, which the published template omits. ERC-20 allowance already available. ETH and WETH inventory stay in their initial venues except for the two matched orders. Rebalancing transfers or costs are outside this first cycle.",
        },
        "wire_and_settlement": {
            "selected_params":evidence["native_runner"]["parameters"],
            "native_edge":evidence["native_runner"]["accepted_net_edges"],
            "ledger":ledger,"chain":route,"cex_fill_depth":evidence["execution_depth"],
            "verified":verify,
            "latency_model":"Submit AMM 250ms after strategy tick. Fit the extra swap after observed transactions in the next eligible archived block where archived headroom remains over the 300,000-unit gas cap. Relay modeled receipt at block time plus 1s; apply opposite CEX market request once native completion condition passes and replay most recent causally visible depth after 250ms. No same-queue fill is assumed from bar data. Historical book and chain state are genuine, proof of fill or inclusion is conditional under this offline execution model.",
            "price_control":"The 1% strategy buffer produced a 1952.398600 tracked AMM price. The unchanged Gateway Python order request omits that tracked price, quote ID and custom slippage. Independently pinned compatible Uniswap Gateway defaults to 2% and routes exact-output buys through swapTokensForExactTokens. Modeled actual 1964.167661 remained below its 1971.729279 limit. The opposite CEX order is MARKET SELL 1 ETH with no price in the detached native payload.",
            "gateway_reporting":"Pinned v2.17 quote-backed wrapper returns estimatedAmountIn after confirmation, while the newer pinned Python Gateway fill code describes realized amounts. The independent economic result uses Router02 chain state and actual historical depth, without adopting the older report's estimated quote as settled cash. No later profitability gate is called between the independent sequential legs.",
            "inventory":"1 WETH delivered to AMM wallet and 1 ETH sold from prefunded CEX. Total traded ETH-equivalent quantity nets zero. Wallet allocations change, and separate modeled gas ETH is spent."
        },
        "cost_accounting": {
            "gross_counterfactual_before_all_fees_USDT":turnover_gross,
            "gross_after_sourced_pool_curve_and_LP_USDT":pool_gross,
            "uniswap_exact_out_actual_scenario_cost_USDT":settled_pool_cost,
            "same_RESERVES_LP_fee_free_counterfactual_cost_USDT":fee_free_pool_cost,
            "LP_cost_increment_from_997_to_1000_USDT":pool_fee_increment,
            "cex_10_bps_assumed_taker_fee_USDT":cex_fee,
            "gas_300000_units_at_actual_neighbor_receipt_rate_USDT":gas,
            "gas_cost_note":"A cap at the observed same-block gas rate from another swap; no production receipt for the modeled swap and no assertion of exact gas used or exact priority. Conditional loss after CEX fees remains before any gas charge.",
            "net_before_gas_USDT":pool_gross-cex_fee,
            "total_fee_and_gas_USDT":fees,
            "net_at_modeled_gas_cap_USDT":net,
            "closed_equity_drawdown_before_fee_USDT":0,
            "closed_equity_drawdown_after_fee_USDT":-net,
            "dd_scope":"One closed cycle, cash-based balance change. No intracycle or preserved inventory mark P&L recorded. Drawdown fraction uses 4000 USDT plus 4 ETH-equivalent base inventory valued at decision midpoint; separate gas reserve excluded from denominator.",
            "starting_account_equity_USDT":capital,
            "closed_equity_drawdown_fraction":(-net/capital)
        },
        "provenance": {
            "archive_quotes_url":"https://datasets.tardis.dev/v1/binance/quotes/2026/03/01/ETHUSDT.csv.gz",
            "archive_depth_url":evidence["execution_depth"]["source"]["url"],
            "raw_binance_stream_endpoint":"https://api.tardis.dev/v1/data-feeds/binance?from=2026-03-01&offset=1333",
            "raw_endpoint_docs":"https://docs.tardis.dev/api/http-api-reference",
            "public_archive_hashes":{p: replay.hash(ROOT / p) for p in (
                "amm-action5990.json","public-univ2-chain5990.json","settlement-inputs5990.json",
                "binance-eth-20260301-book25.csv.gz","live-shape-2213-ethusdt.jsonl.gz","verification5990.json",
                "acquire5990.py","settlement_inputs5990.py","replay5990.py","verify5990.py","report5990.py","verify_pool5990.py","gateway-pool-fixture5990.json")},
            "preexisting_quotes_archive_sha256":replay.hash(replay.DATA/"eth-spot-quotes.csv.gz"),
            "crosscheck":"All 10 consumed price/size levels corroborate by recorded raw Binance depth frames, with independent best-bid witness and causal raw update sequence. Chain Router02 eth_call independently agrees with pool Sync integer formula. Two deterministic replays byte-identical."
        },
        "metrics_ledger":result
    }
    emit(NAME+".json",report)
    emit(NAME+"-workbook.json",companion)
    assert replay.load(ROOT / (NAME+"-workbook.json"))["results"] == [result]
    print("Workbook-fee accounting USDT",turnover_gross,fees,net)
    print("Source report",replay.hash(ROOT / (NAME+".json")))
    print("Companion",replay.hash(ROOT / (NAME+"-workbook.json")))


if __name__ == "__main__":
    main()
