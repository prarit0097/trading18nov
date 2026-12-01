import hashlib
import json
import re
from collections import Counter, defaultdict
from decimal import Decimal as D
from html import unescape
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent
FMZ = "https://www.fmz.com/lang/en/strategy/436221"
AUTHOR1 = "https://www.tradingview.com/script/X4Ix7Tbw-Customizable-Non-Repainting-HTF-MACD-MFI-Scalper-Bot-Strategy/"
AUTHOR2 = "https://www.tradingview.com/script/GOvvlTUT-Customizable-Non-Repainting-HTF-MACD-MFI-Scalper-Bot-Strategy-v2/"
PINE = "https://www.tradingview.com/pine-script-docs/v5/concepts/strategies/"
FIGURE = "https://www.fmz.com/upload/asset/1efde492e2934cff8e9.png"
ANCESTOR = "https://help.wundertrading.com/en/articles/5246468-macd-mfi-crypto-trading-bot"
PAGE_DATA = r'<script\b[^>]*type="application/prs.init-data\+json"[^>]*>(.*?)</script>'
DAY = 86_400_000


def read_page(path):
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    init_blocks = re.findall(PAGE_DATA, text, re.DOTALL)
    ideas = [entry["ssrIdeaData"] for block in init_blocks for entry in json.loads(block).values()
             if isinstance(entry, dict) and "ssrIdeaData" in entry]
    assert len(ideas) == 1
    assert ideas[0]["is_script"] and ideas[0]["script"]["script_type"] == "strategy"
    canonical = re.search(r'<link rel="canonical" href="([^"]+)"', text)
    assert canonical
    return ideas[0], unescape(canonical.group(1)), hashlib.sha256(raw).hexdigest()


def closed_drawdown(initial, net_trades):
    equity = peak = initial
    dd_ratio = dd_cash = D(0)
    for pnl in net_trades:
        equity += pnl
        peak = max(peak, equity)
        dd_cash = max(dd_cash, peak - equity)
        dd_ratio = max(dd_ratio, (peak - equity) / peak)
    return dd_cash, dd_ratio


def inspect(path, expected, name, title, allowed_exits, expected_count):
    page, url, digest = read_page(path)
    assert url == expected
    chart = json.loads(page["content"], parse_float=D)
    sources = [source for pane in chart["panes"] for source in pane["sources"]]
    principal, = [source for source in sources if source["type"] == "MainSeries"]
    study, = [source for source in sources if source.get("metaInfo", {}).get("description") == title]
    state = study["state"]["inputs"]
    inputs = {spec["name"]: state.get(spec["id"], spec["defval"]) for spec in study["metaInfo"]["inputs"]
              if spec["id"] not in {"text", "pineId", "pineVersion", "__user_pro_plan"}}
    market = principal["state"]["symbol"]
    quote = principal["symbolInfo"]["currency_code"]
    native = study["data"]["reportData"]
    fills, trades, performance = native["filledOrders"], native["trades"], native["performance"]["all"]
    assert market == name and quote == "USDT" and native["currency"] == inputs["Base Currency"] == "USD"
    assert len(trades) == performance["totalTrades"] == expected_count
    assert performance["totalOpenTrades"] == 0 and performance["marginCalls"] == 0
    assert len(fills) == len(trades) * 2
    assert inputs["Commission Type"] == "percent"
    rate = D(str(inputs["Commission Value"])) / 100
    initial = D(inputs["Initial Capital"])
    costs = []
    raws = []
    net = [D(trade["pf"]) for trade in trades]
    exit_counts = Counter()
    end = 0
    implied_sum = defaultdict(list)
    close_same_bar = 0
    for i, trade in enumerate(trades):
        entry, exit_order = fills[i * 2:i * 2 + 2]
        assert entry["e"] and entry["b"] and entry["id"] == "long" and entry["tp"] == "MARKET"
        assert not exit_order["e"] and not exit_order["b"]
        assert exit_order["id"] in allowed_exits
        assert entry["q"] == exit_order["q"] == trade["q"] > 0
        assert entry["p"] == trade["e"]["p"] > 0 and exit_order["p"] == trade["x"]["p"] > 0
        assert entry["tp"] == "MARKET"
        assert end <= trade["e"]["tm"] <= trade["x"]["tm"]
        end = trade["x"]["tm"]
        close_same_bar += trade["e"]["tm"] == trade["x"]["tm"]
        exit_counts[exit_order["id"]] += 1
        raw_pnl = trade["q"] * (exit_order["p"] - entry["p"])
        commission = trade["q"] * (exit_order["p"] + entry["p"]) * rate
        raws.append(raw_pnl)
        costs.append(commission)
        open_day, close_day = trade["e"]["tm"] // DAY, trade["x"]["tm"] // DAY
        if open_day == close_day and abs(raw_pnl - commission) > 1:
            implied_sum[open_day].append(net[i] / (raw_pnl - commission))
    assert len(native["equity"]) == 1 + len(trades) and native["equity"][0] == initial
    assert sum(x > 0 for x in net) == performance["numberOfWiningTrades"]
    assert sum(x < 0 for x in net) == performance["numberOfLosingTrades"]
    assert abs(sum(net) - performance["netProfit"]) < 1
    assert abs(sum(x for x in net if x > 0) - performance["grossProfit"]) < 1
    assert abs(-sum(x for x in net if x < 0) - performance["grossLoss"]) < 1
    assert abs(native["equity"][-1] - initial - sum(net)) < 1
    assert abs(D(performance["percentProfitable"]) - D(sum(x > 0 for x in net)) / D(len(net))) < D("0.00000001")
    assert abs(performance["grossProfit"] - performance["grossLoss"] - performance["netProfit"]) < D("0.000001")
    dd_cash, dd_ratio = closed_drawdown(initial, net)
    mark_ratio = D(native["performance"]["maxStrategyDrawDownPercent"])
    assert mark_ratio >= dd_ratio
    intervals = [(day, median(factors), min(factors), max(factors)) for day, factors in implied_sum.items()]
    bar_data = principal["bars"]["data"]
    capture_bars = {x["value"][0] * 1000: x["value"][1:5] for x in bar_data}
    tick = D(1) / D(principal["symbolInfo"]["pricescale"])
    witnessed, outside = 0, 0
    for trade in trades:
        for leg in (trade["e"], trade["x"]):
            ohlc = capture_bars.get(leg["tm"])
            if ohlc is not None:
                assert len(ohlc) == 4 and all(x >= 0 for x in ohlc)
                witnessed += 1
                outside += not (ohlc[2] - tick <= leg["p"] <= ohlc[1] + tick)
    return {
        "public_page": url, "captured_html_sha256": digest,
        "saved_chart_market": market, "chart_period_minutes": int(principal["state"]["interval"]),
        "quote_currency": quote, "strategy_report_currency": native["currency"],
        "published_script_version": page["script"]["version_maj"],
        "saved_study": title, "saved_build_pine": study["metaInfo"]["pine"],
        "first_closed_entry_utc_ms": trades[0]["e"]["tm"], "last_closed_exit_utc_ms": trades[-1]["x"]["tm"],
        "backtest_window": native["settings"]["dateRange"]["backtest"],
        "order_ids": dict(exit_counts), "fill_count": len(fills), "same_entry_exit_bar_count": close_same_bar,
        "trade_count": len(trades), "winners": performance["numberOfWiningTrades"],
        "losers": performance["numberOfLosingTrades"], "net_win_rate": performance["percentProfitable"],
        "initial_account_value_usd": initial, "net_pnl_reported_usd": performance["netProfit"],
        "commission_reported_usd": performance["commissionPaid"],
        "before_fee_pnl_from_reported_usd_components": performance["netProfit"] + performance["commissionPaid"],
        "net_pnl_independent_saved_trade_sum_usd": sum(net),
        "closed_equity_dd_usd_from_trade_series": dd_cash, "closed_equity_dd_ratio_from_trade_series": dd_ratio,
        "native_open_equity_max_drawdown_usd": native["performance"]["maxStrategyDrawDown"],
        "native_open_equity_max_drawdown_ratio": mark_ratio,
        "raw_quote_arithmetic": {
            "gross_price_pnl_usdt": sum(raws), "notional_commission_usdt": sum(costs),
            "net_price_and_fee_pnl_usdt": sum(raws) - sum(costs),
            "same_day_per_trade_implied_fx_low_median": min(x[1] for x in intervals),
            "same_day_per_trade_implied_fx_high_median": max(x[1] for x in intervals),
            "same_day_utc_days_with_usable_fx_inversion": len(intervals),
            "currency_note": "Chart prices are USDT and strategy reports USD. Raw USDT totals and native USD totals use different accounting denominators. Inverting native net figures identifies an implied factor rather than externally verifying the platform conversion series."
        },
        "saved_bars_ohlc_check": {"chart_bars": len(capture_bars), "fills_with_matching_cached_bar_time": witnessed,
                                  "fills_outside_within_one_tick_tolerance": outside},
        "key_inputs": {k: inputs[k] for k in inputs if k in {
            "Use TPI", "Long TP 1 %", "Long TP 1 Qty", "Trailing Stop", "Enable Trailing", "Long TP (%)",
            "TTP Dev %%", "Fixed SL (%)", "Commission Value", "Resolution", "Period",
            "Fast Length", "Slow Length", "Signal Smoothing", "Use Trend", "Use RSI", "Buy Below RSI",
            "Buy Below RSI Filter", "Default entry/order Qty Value", "Calculate Strategy on every Tick(s)",
            "Backtesting slippage for market orders", "Initial Capital"}},
    }


def main():
    ensure_v1 = inspect(ROOT / "author5211-v1.html", AUTHOR1, "KUCOIN:FTM3SUSDT",
                        "Customizable HTF MACD Strategy v1.2",
                        {"Trail stop", "Close entry(s) order long"}, 421)
    ensure_v2 = inspect(ROOT / "author5211-v2.html", AUTHOR2, "KUCOIN:ETH3SUSDT",
                        "Customizable HTF MACD Strategy v2.0",
                        {"Long Trailing Profit", "Close entry(s) order long"}, 79)
    assert ensure_v1["key_inputs"]["Use TPI"] is False and ensure_v1["chart_period_minutes"] == 15
    assert ensure_v2["key_inputs"]["Enable Trailing"] is True and ensure_v2["chart_period_minutes"] == 1
    assert ensure_v1["order_ids"] == {"Trail stop": 400, "Close entry(s) order long": 21}
    assert ensure_v2["order_ids"] == {"Long Trailing Profit": 68, "Close entry(s) order long": 11}
    compiled = {
        "schema_version": 1, "strategy_id": 5211,
        "coverage": [[5211, "Pending · native related ledgers found, original BTC and ETH reservations unresolved",
                      "The upstream v1.2 TradingView ledger has TP1 disabled and runs on FTM3SUSDT. The v2.0 ledger is an altered fixed-stop system on ETH3SUSDT. Native FMZ Binance BTCUSDT per-fill order amendments, fees and equity are still unverified."]],
        "results": [], "publisher": FMZ,
        "publisher_figure": FIGURE,
        "first_party_author_ledgers": [ensure_v1, ensure_v2],
        "published_ancestor": {
            "page": ANCESTOR,
            "market_profile": "Binance BTC perpetual 1 hour",
            "settings_distinct_from_fmz": {"fixed_tp1_fraction": 0.5, "trail_fraction": 0.025,
                                           "ribbon_period": 20, "atr_period": 15},
            "context": "The attached migrated Pine source uses native chart bars and the official profile uses altered moving-average lengths. It has no operator fill ledger for the FMZ daily code."
        },
        "fmz_sibling": {
            "page": "https://www.fmz.com/strategy/426493",
            "scope": "ChaoZhang's distinct Pine v1.5 includes a different long trailing-profit policy, different 2022–2023 date range and 0.08% in-code commission. It cannot verify FMZ #5211 order reservations."
        },
        "notes": [
            "Validate only the exact active strategy object on each author page. The charts embed unrelated study objects and their reports as well.",
            "v1.2 and v2.0 saved TradingView simulations are independent of FMZ item 436221. ETH3SUSDT is a KuCoin inverse leveraged token related to ETH and does not represent ETHUSDT spot or perpetual.",
            "The v1.2 source settings and observed fills show disabled TP1. They cannot resolve whether FMZ or TradingView reserves quantity when both distinct TP1 and trailing orders are enabled simultaneously.",
            "The reports assume modeled full fills and zero configured slippage. Large simulated fills are not evidence that venue liquidity could absorb those orders or that these profits could be realized.",
            "The FMZ original remains Pending until its native saved order/cash ledger or author-approved settings and a broker reproducing the joint exit and cost semantics can be verified."
        ],
        "semantics_docs": [PINE, "https://www.tradingview.com/pine-script-docs/v4/essential/strategies/",
                          "https://www.fmz.com/doc/9293", "https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving"],
    }
    output = ROOT / "fmz-native-round93-5211-author-ledgers.json"
    def encode_decimal(value):
        if isinstance(value, D):
            return str(value)
        raise TypeError(type(value).__name__)
    output.write_text(json.dumps(compiled, ensure_ascii=False, indent=2, default=encode_decimal) + "\n",
                      encoding="utf-8", newline="\n")
    for result in (ensure_v1, ensure_v2):
        print(result["saved_chart_market"], result["trade_count"], result["winners"], result["fill_count"],
              "net", result["net_pnl_reported_usd"], "commissions", result["commission_reported_usd"],
              "closed DD", result["closed_equity_dd_ratio_from_trade_series"])
        print(result["saved_bars_ohlc_check"], result["raw_quote_arithmetic"])
    print("Two author report ledgers reconciled. FMZ scope retains Pending with no scored rows.")


if __name__ == "__main__":
    main()
