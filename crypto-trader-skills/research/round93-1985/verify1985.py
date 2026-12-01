import argparse
import csv
import io
import json
import re
import sys
from collections import Counter
from decimal import Decimal as D, ROUND_HALF_UP
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

ROOT = Path.cwd()
REPORT = "fmz-round93-1985-confirmed-supertrend.json"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes(), parse_float=D)


def walk(item):
    if isinstance(item, dict):
        yield item
        for value in item.values():
            yield from walk(value)
    elif isinstance(item, list):
        for value in item:
            yield from walk(value)


def stats(series, capital):
    total, peak, largest, ratio = D(0), capital, D(0), D(0)
    for pnl in series:
        total += pnl
        equity = capital + total
        peak = max(peak, equity)
        drop = peak - equity
        largest, ratio = max(largest, drop), max(ratio, drop / peak)
    return {"sum": total, "wins": sum(pnl > 0 for pnl in series), "dd": largest, "dd_ratio": ratio}


def author_report():
    html = (ROOT / "author1985.html").read_text(encoding="utf-8")
    blocks = re.findall(r'<script[^>]*type="application/prs.init-data\+json"[^>]*>(.*?)</script>', html, re.S)
    idea, = [n["ssrIdeaData"] for s in blocks for n in walk(json.loads(s)) if "ssrIdeaData" in n]
    chart = json.loads(idea["content"], parse_float=D)
    series, = [item for item in walk(chart) if item.get("type") == "MainSeries"]
    strategy, = [item for item in walk(chart) if item.get("type") == "StudyStrategy"]
    assert idea["name"] == "Super Trend 2 MACD" and idea["user"]["username"] == "kuldeep"
    assert idea["script"]["script_id_part"] == "PUB;DIBq8Eecp1NB1i26AwmhSL9NisieDuxi"
    assert idea["script"]["version_maj"] == 1 and series["state"]["symbol"] == "KRAKEN:ETHUSD"
    assert series["state"]["interval"] == "60"
    inputs = strategy["state"]["inputs"]
    assert [inputs[f"in_{i}"] for i in range(20)] == [
        "close", 12, 26, 9, "120", 1, 1, 500, 400, 100, 1, False, False, 0, "fixed", 100000, "NONE", 0, "percent", 0]
    report = strategy["data"]["reportData"]
    all_ = report["performance"]["all"]
    trade_list, orders = report["trades"], report["filledOrders"]
    assert report["currency"] == "USD" and len(orders) == 708
    assert all_["totalOpenTrades"] == 0 and report["performance"]["openPL"] == 0 and all_["commissionPaid"] == 0
    assert all(t["q"] == 100 and t["e"]["tm"] <= t["x"]["tm"] for t in trade_list)

    # Independently rebuild each closed lot from the author broker's signed order stream.
    inventory, entry, rebuilt = 0, None, []
    for leg in orders:
        sign = 1 if leg["b"] else -1
        qty = leg["q"]
        if inventory and (inventory > 0) != leg["b"]:
            closed = min(abs(inventory), qty)
            assert closed == 100
            rebuilt.append((inventory > 0, entry, D(leg["p"]), D(closed)))
            inventory += sign * closed
            qty -= closed
        if qty:
            assert inventory == 0 and qty == 100 and leg["e"]
            entry = D(leg["p"])
            inventory = sign * qty
    assert inventory == 0
    exact = [(row["e"]["tp"] == "le", D(row["e"]["p"]), D(row["x"]["p"]), D(row["q"])) for row in trade_list]
    assert rebuilt == exact
    gross = [(1 if long else -1) * qty * (exit_ - entry_) for long, entry_, exit_, qty in rebuilt]
    assert gross == [row["pf"] for row in trade_list]
    metrics = stats(gross, D(100000))
    loss = sum(pnl < 0 for pnl in gross)
    assert (len(gross), metrics["wins"], loss, metrics["sum"]) == (386, 208, 176, D(33534))
    assert (all_["totalTrades"], all_["numberOfWiningTrades"], all_["numberOfLosingTrades"]) == (386, 208, 176)
    assert abs(metrics["sum"] - all_["netProfit"]) < D("1e-8")
    equity = D(0)
    for pnl, published in zip(gross, report["equity"], strict=True):
        equity += pnl
        assert equity == published

    chart_open = {int(r["value"][0]): D(r["value"][1]) for r in series["bars"]["data"]}
    sample = {}
    for hour, expected in {
        1483372800: D(trade_list[0]["e"]["p"]),
        1483635600: D(trade_list[0]["x"]["p"]),
        1528858800: chart_open[1528858800],
        1529852400: chart_open[1529852400],
    }.items():
        file = ROOT / f"kraken-{hour}.json"
        response = load(file)
        trade = response["result"]["XETHZUSD"][0]
        assert not response["error"] and hour <= trade[2] < hour + 3600
        opening = D(trade[0]).quantize(D("0.01"), rounding=ROUND_HALF_UP)
        assert opening == expected
        sample[hour] = {"first_exchange_trade_price": trade[0], "seconds": trade[2],
                        "rounded_saved_hour_market_open": expected, "sha256": digest(file)}
    return {"publication": "https://www.tradingview.com/script/Yal3QxFW-Super-Trend-2-MACD/",
            "html_sha256": digest(ROOT / "author1985.html"), "market": "KRAKEN:ETHUSD", "interval": "1h",
            "first_entry_ms": trade_list[0]["e"]["tm"], "last_closed_ms": trade_list[-1]["x"]["tm"],
            "closed": len(gross), "ordinary_orders": len(orders),
            "orders_by_kind": dict(Counter(leg["tp"] for leg in orders)),
            "reversal_orders": sum(leg["q"] == 200 for leg in orders),
            "wins": metrics["wins"], "losses": loss, "flat": len(gross) - loss - metrics["wins"],
            "report_gross_usd": metrics["sum"], "report_fees_usd": 0,
            "closed_drawdown_usd": metrics["dd"], "closed_drawdown_ratio": metrics["dd_ratio"],
            "author_platform_max_drawdown_usd": report["performance"]["maxStrategyDrawDown"],
            "kraken_match": sample,
            "scope": "Published untimed simulated order stream and four official spot opening samples. Pine v2 looks ahead into unoffset higher candles. Historical zero commission, synthetic short handling and rounded prices are settings of the saved publisher chart. Excluded from causal workbook metrics."}


def flow(file, minute, low, high, target_side):
    zpath = ROOT / file
    expected = (ROOT / (file + ".CHECKSUM")).read_text(encoding="utf-8").split()[0]
    assert digest(zpath) == expected
    with ZipFile(zpath) as z, z.open(z.namelist()[0]) as reader:
        rows = csv.DictReader(io.TextIOWrapper(reader, encoding="utf-8"))
        witness = [(int(r["agg_trade_id"]), int(r["transact_time"]), D(r["price"]),
                    D(r["quantity"]), r["is_buyer_maker"] == "true") for r in rows
                   if minute <= int(r["transact_time"]) < minute + 60000]
    assert witness and all((a[1], a[0]) < (b[1], b[0]) for a, b in zip(witness, witness[1:]))
    target = low if target_side == "buy" else high
    adverse = high if target_side == "buy" else low
    at_target = (lambda p: p <= target) if target_side == "buy" else (lambda p: p >= target)
    at_stop = (lambda p: p >= adverse) if target_side == "buy" else (lambda p: p <= adverse)
    first_stop = next((row for row in witness if at_stop(row[2])), None)
    good = [row for row in witness if at_target(row[2]) and row[4] == (target_side == "buy")
            and (first_stop is None or row[0] < first_stop[0])]
    assert good and sum(row[3] for row in good) >= 1
    cumulative = D(0)
    for hit in good:
        cumulative += hit[3]
        if cumulative >= 1:
            break
    p = [x[2] for x in witness]
    return {"zip_sha256": expected, "minute_ms": minute, "n_aggregate_prints": len(witness),
            "ohlc": [p[0], max(p), min(p), p[-1]], "first_signed_touch": good[0],
            "first_signed_cumulative_unit": hit, "signed_size_before_stop_or_minute_end": sum(x[3] for x in good),
            "first_stop_print": first_stop}


def prove_visibility(market, paths, api):
    fast = api.bars(market, "5m")
    state, recent, last_group = None, [], None
    first = api.WARMUP - api.HIGHER
    previous_close = fast[first - api.FIVE][3]
    for stamp in range(first, api.END, api.FIVE):
        recent.append(fast[stamp])
        assert len(recent) <= 24
        if (stamp + api.FIVE) % api.HIGHER == 0:
            assert len(recent) == 24
            _, h, l, c, _ = api.aggregate(recent)
            last_group = api.line_inputs(h, l, c, previous_close)
            previous_close, recent = c, []
            last_group_ready = stamp + api.FIVE
        if stamp < api.WARMUP:
            continue
        assert last_group_ready <= stamp + api.FIVE
        state = api.supertrend(*last_group, state)
        if stamp < api.START:
            continue
        row = paths[(stamp - api.START) // api.FIVE]
        assert row["time"] == stamp and row["confirmed"]["trend"] == state[3] and row["confirmed"]["line"] == state[4]


def causal(api, bracket, source_check, manifest):
    use = {
        "ETHUSDT": flow("ETHUSDT-aggTrades-2024-02-01.zip", 1706762160000, D("2251.12"), D("2260.12"), "buy"),
        "BTCUSDT": flow("BTCUSDT-aggTrades-2024-02-03.zip", 1706918400000, D(0), D("43211.90"), "sell"),
    }
    outputs, evidence = [], {}
    for market in ("BTCUSDT", "ETHUSDT"):
        paths = api.strategy_paths(market)
        assert len(paths) == 2016
        prove_visibility(market, paths, api)
        adverse = bracket.replay(market, paths, "confirmed", "stop_first")
        favorable = bracket.replay(market, paths, "confirmed", "target_first")
        ambiguous = favorable["double_touch"]
        assert ambiguous == adverse["double_touch"] and len(ambiguous) == (market == "ETHUSDT")
        assert adverse["ending_open"] is None and favorable["ending_open"] is None
        tape = use[market]
        minute = api.bars(market, "1m")
        assert tuple(tape["ohlc"]) == minute[tape["minute_ms"]][:4]
        if ambiguous:
            assert ambiguous[0]["time"] == tape["minute_ms"]
            assert tape["first_signed_cumulative_unit"][0] < tape["first_stop_print"][0]
        trades = favorable["trade_open_close_witnesses"]
        funding = source_check.funding_rows(market, manifest)["rows"]
        gross, fees, net, stressed, settlements = [], [], [], [], []
        for trade in trades:
            begin, end = trade["entry_time"], trade["exit_time"]
            # Funding at a coincident entry is before the fill; a sampled exit at
            # the hour qualifies only when the signed tape proves a later fill.
            end_witness = end == tape["minute_ms"] and tape["first_signed_touch"][1] > end
            included = [r for r in funding if begin < r["timestamp_ms"] < end
                        or (r["timestamp_ms"] == end and end_witness)]
            assert all((r["timestamp_ms"] != end or end_witness)
                       for r in funding if begin < r["timestamp_ms"] <= end)
            funding_pnl = sum((-trade["side"] * r["mark"] * r["funding_rate"] for r in included), D(0))
            traded_quote = trade["entry_price"] + trade["exit_price"]
            gross.append(trade["gross"])
            fees.append(trade["fees"])
            net.append(trade["gross"] - trade["fees"] + funding_pnl)
            stressed.append(trade["gross"] - D("0.00089") * traded_quote + funding_pnl)
            settlements.append(dict(trade, funding=funding_pnl, net=net[-1],
                                    funding_timestamps=[r["timestamp_ms"] for r in included]))
        g, f, n, stress = (stats(a, bracket.CAPITAL) for a in (gross,
                          [a-b for a, b in zip(gross, fees, strict=True)], net, stressed))
        assert g["sum"] == favorable["gross_usdt"] and f["sum"] == favorable["after_fee_usdt_without_funding"]
        paid = sum(fees)
        credited = sum(t["funding"] for t in settlements)
        assert f["sum"] == g["sum"] - paid and n["sum"] == f["sum"] + credited
        outputs.append({"id": 1985, "currency": "USDT", "group": "FMZ Pine / confirmed Supertrend and MACD",
                        "market": f"Binance {market} USD-M",
                        "period": "2024-01-27 16:00–2024-02-03 16:00 UTC",
                        "exit": "Original profit/stop bracket, verified dual-touch order",
                        "interval": "5m", "archive_interval": "2h + 5m + 1m + signed tape", "order_family": "Market + bracket",
                        "pine_source_version": 2, "repairs": "Confirmed 120m; fixed 1 base; 1 bp fee; remaining fills modeled",
                        "trades": len(trades), "unsettled": 0, "gross_wins": g["wins"], "fee_wins": f["wins"],
                        "net_wins": n["wins"], "gross": g["sum"], "fees": paid, "after_fees": f["sum"],
                        "execution": 0, "funding": credited, "net": n["sum"], "gross_dd": g["dd"],
                        "fee_dd": f["dd"], "net_dd": n["dd"], "net_dd_pct": n["dd_ratio"],
                        "realized_gross": g["sum"], "realized_after_fees": f["sum"], "realized_net": n["sum"]})
        evidence[market] = {"closed_trade_ledger": settlements, "max_drawdown_basis": "Closed equity against 50,000 USDT",
                            "signed_tape": tape, "funding_inputs": funding, "sensitivity_5_9bps_fee_plus_3bps_execution": stress,
                            "signals_on_5m": sum(bool(x["confirmed"]["entry"]) for x in paths),
                            "total_modeled_order_legs": favorable["modeled_orders"], "stop_first_gross": adverse["gross_usdt"]}
    return outputs, evidence


def main(path):
    sys.path.insert(0, str(path.resolve()))
    import probe_1985 as api
    import bracket_1985 as bracket
    import build_1985_report as source_check

    manifest = load(path / "downloads1985.json")
    lineage = source_check.lineage(manifest)
    archives = {name: row for name, row in manifest.items() if name.endswith(".zip")}
    assert len(archives) == 20
    for name, entry in archives.items():
        pinned = (path / "public" / (name + ".CHECKSUM")).read_text(encoding="utf-8").split()[0]
        assert digest(path / "public" / name) == pinned, (name, entry)
    legacy = author_report()
    result, evidence = causal(api, bracket, source_check, manifest)
    summary = [(r["market"], r["trades"], r["gross_wins"], r["net_wins"], r["net"]) for r in result]
    result = json.loads(json.dumps(result, default=float))
    report = {
        "coverage": [[1985, "Tested · confirmed Supertrend on BTC and ETH",
                      "Verified causal Binance USD-M 5m replay with 120m confirmation, 58 BTC and 51 ETH closed trades, 1 bp per side, official funding and signed data for the ETH double-touch. The TradingView legacy ETH spot report reconciles 386 closes and 708 orders and uses unoffset Pine v2 timing. Exact 2024 native FMZ fills remain unavailable."]],
        "results": result,
        "metrics": evidence,
        "author_saved_report": legacy,
        "lineage": lineage,
        "market_archives": archives,
        "model": {"fee_each_leg_bps": 1, "gross_intrabar_fill": "1m market/open and bracket policy, except signed ambiguous/minute boundary order",
                  "size_per_position_base": 1, "settlement": "Side × mark × public rate and dated funding interval",
                  "separate_stress": "Same fills using 5.9 bp fees and 3 bp execution per leg",
                  "limits": "Historical execution model. No guarantee of maker fill with the partial order-book depth omitted. 2024 FMZ saved activity has not been replicated exactly and its percent should not be compared directly to this model. No Demo order or strategy promotion."},
        "primary_clock_documentation": "https://www.tradingview.com/pine-script-docs/v3/essential/context-switching-the-security-function/",
        "primary_kraken_market_data": "https://support.kraken.com/articles/360000919986-public-endpoint-examples-you-can-try-them-directly-in-a-web-browser-"
    }
    (ROOT / REPORT).write_text(json.dumps(report, ensure_ascii=False, default=str, indent=2)+"\n", encoding="utf-8", newline="\n")
    print("Reconciled archived author orders and 386 closes; causal diagnostics:", summary)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("round88_inputs", type=Path)
    main(p.parse_args().round88_inputs)
