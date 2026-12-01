from decimal import Decimal as D
from pathlib import Path
from hashlib import file_digest
import json

from verify_tape_5004_r90 import R89, bars, END, H, START, iso

ROOT = Path(__file__).resolve().parent
ID = 5004
CAPITAL = D(50000)
UNMODIFIED_REPORT = "https://www.fmz.com/strategy/433004"
AUTHOR = "https://www.tradingview.com/script/QVIOQozI-hatiko-envelopes/"
PINE_V4 = "https://www.tradingview.com/pine-script-docs/v4/essential/strategies/"
BINANCE_FEE = "https://www.binance.com/en-AU/support/faq/detail/360033544231"
BINANCE_TRADE = "https://github.com/binance/binance-public-data"
BINANCE_BOOK = "https://developers.binance.com/docs/derivatives/usds-margined-futures/websocket-market-streams/Individual-Symbol-Book-Ticker-Streams"
BINANCE_FUNDING = "https://developers.binance.com/docs/derivatives/usds-margined-futures/market-data/rest-api/Get-Funding-Rate-History"
OUTPUT = ROOT / "fmz-native-round90-5004-author-signed-matching.json"


def load(p):
    return json.loads(p.read_bytes())


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def margin_stress_guard(market, study):
    mark_bars = bars("mark-"+market+"-1h")
    lots = study["trade_lots"]
    fills = study["execution_evidence"]
    funding = study["funding_records"]
    spot_events = sorted(set(r["when"] for r in [*fills,*funding]))
    minimum = D("Infinity")
    maximum_notional = D(0)
    for hour in range(START, END, H):
        mark = mark_bars[hour]
        clocks = [hour-1,*[x for x in spot_events if hour <= x < hour+H]]
        for stamp in clocks:
            closed = [x for x in lots if x["exit_time"] <= stamp]
            opened = [x for x in lots if x["enter_time"] <= stamp < x["exit_time"]]
            settled = CAPITAL + sum(D(x["gross_price_pnl"]) for x in closed)
            settled -= sum(D(x["fee"]) for x in fills if x["when"] <= stamp)
            settled += sum(D(x["amount"]) for x in funding if x["when"] <= stamp)
            for candidate in mark[1:3]:
                unrealized = sum(x["side"]*D(x["qty"])*(candidate-D(x["entry_price"])) for x in opened)
                notional = sum((D(x["qty"])*candidate for x in opened), D(0))
                maximum_notional = max(maximum_notional,notional)
                minimum = min(minimum, settled + unrealized - notional/4)
    assert minimum > 0
    return {"maximum_notional_at_hourly_mark_extrema_usdt":str(maximum_notional),
            "minimum_surplus_using_4x_initial_margin_across_extrema_usdt":str(minimum),
            "boundary": "Each economically distinct state in each hour was checked at both hourly mark extremes. This fills-free bound overweights adverse marks. It is not a venue liquidation engine test."}


def main():
    candidate = load(ROOT / "r90-5004-independent-witness-audit.json")
    manifests = load(ROOT / "tape_manifest.json")
    native_report_name = "fmz-native-round89-5004-lineage-broker.json"
    native = load(R89 / native_report_name)
    archive = native["checksum_manifest"]
    results, independent = [], {}
    for market in ("BTCUSDT", "ETHUSDT"):
        p = ROOT/f"{market}-r90-offline5004.json"
        study = load(p)
        audit = candidate[market]
        assert digest(p) == audit["replay_sha256"]
        assert study["trades"] >= 5 and audit["verified_marked_equity_rows"] == 720
        result = {
            "id": ID,
            "source": native["public_native_evidence"]["pinned_source"].replace("raw.githubusercontent.com/fmzquant/strategies/", "github.com/fmzquant/strategies/blob/"),
            "source_sha256": native["public_native_evidence"]["sha256"]["source5004.md"],
            "group": "FMZ Pine · HatiKO v1 author rules with dated signed Binance execution evidence",
            "period": "FMZ saved window · Oct 23–Nov 22 2023 UTC+08",
            "market": market,
            "interval": "1h",
            "archive_interval": "1h plus dated aggregate trades and top-of-book updates",
            "currency": "USDT",
            "quote_currency": "USDT",
            "market_data": "Official Binance USDⓈ-M data, signed maker flag and executable displayed size",
            "exit": "Original linked SMA limits plus source market closes at first full displayed capacity",
            "trades": study["trades"],
            "unsettled": 0,
            "execution": 0.0,
            "gross_wins": study["wins_gross"],
            "fee_wins": study["wins_after_fees"],
            "net_wins": study["wins_all_in"],
        }
        result.update({key:float(D(study[key])) for key in ("gross","after_fees","fees","funding","net")})
        result.update({k:float(D(study[v])) for k,v in {
            "gross_dd":"maximum_closed_gross_drawdown_amount",
            "fee_dd":"maximum_closed_after_fee_drawdown_amount",
            "net_dd":"maximum_closed_net_drawdown_amount",
            "net_dd_pct":"maximum_closed_net_drawdown_ratio",
        }.items()})
        results.append(result)
        independent[market] = {k:v for k,v in study.items() if k != "equity_history"}
        independent[market]["execution_evidence"] = [
            dict(row, time_utc=iso(row["when"])) for row in study["execution_evidence"]
        ]
        independent[market]["trade_lots"] = [
            dict(row, enter_time_utc=iso(row["enter_time"]), exit_time_utc=iso(row["exit_time"]))
            for row in study["trade_lots"]
        ]
        independent[market]["audit"] = audit
        independent[market]["margin_extrema_guard"] = margin_stress_guard(market,study)
    j = {
        "id": ID,
        "title": "Moving Average Envelop Channel Trend Following Strategy",
        "coverage": [[5004,
                      "Tested · Independent HatiKO v1 signed Binance replay",
                      "Original HatiKO v1 logic and publisher 50,000-USDT starting capital, replayed over the preset native dates with observed signed trade-through and displayed top-of-book size. Six BTC and five ETH lots close flat, with fees, funding, and independently verified drawdown. The original FMZ simulation ledger remains unreproduced."]],
        "results": results,
        "source_provenance": {
            "pinned_author_facade_revision": native["author_lineage"]["revisions"][0],
            "official_author": AUTHOR,
            "fmz_source_public": UNMODIFIED_REPORT,
            "native_snapshot_reconstruction": native_report_name,
            "native_snapshot_reconstruction_sha256": digest(R89 / native_report_name),
            "capital": "Native screenshot observes 50,000 USDT. The exact converted Pine body sizes from 50,000 plus strategy.netprofit. The independent replay gives each market its own 50,000 starting equity and funds the authored amounts through its modeled futures margin.",
            "asset_scope": "Binance USDⓈ-M perpetual BTC/USDT matches the FMZ preset. The original author explicitly allowed any crypto pair on any exchange or timeframe. The ETH/USDT run applies the unchanged same author parameters on the other contract.",
        },
        "replay_policy": {
            "window": [iso(START),iso(END)],
            "signal": "Three closed 1h OHLC4 candles, rounded SMA, ±4/7/10 percent grid and default size adjustment, source trade gates. 1h clock confirmed to the exchange. Distinct entry IDs and linked exit limits follow documented Pine v4 intent. Use closed P&L less closed fees in sizing while keeping funding in the wallet. Parameters fixed across BTC and ETH.",
            "resting_model": "A modeled resting order fills in full at its specified price only after one recorded aggregate trade of sufficient unused quantity goes strictly through it in the aggressor direction. Order presence must precede the raw timestamp. Opposite directions and price equality receive no witness.",
            "market_model": "Source strategy.close follows the prior closed hourly condition. The model waits for the first uncrossed recorded top-of-book update with enough displayed size after both venue quote timestamps exceed the hourly evaluation boundary, bounded at 30 seconds. Concurrent same-side exits share one quote cap. The available size applies to the combined close, and exact bid/ask prices already include the spread.",
            "fees": "Fixed 0.02% maker and 0.05% taker modeling based on Binance's published regular-user example. Historical personal tier, subsidies and queue priority are unknown.",
            "funding": "Exact official USD-M funding timestamps and per-asset rates, and direct REST mark price if present. Missing October settlement reference uses the official mark candle's hourly open. Allocate signed cash per linked lot and retain source provenance.",
            "drawdown": "Workbook fields show net chronological closed-lot equity drawdown grouping simultaneous exits before updating equity. Hour-end official marked futures equity drawdown includes open positions and paid funding/fees. Intrahour true maximum drawdown remains unmeasured.",
            "leverage": "The modeled feedback loop uses 10x initial margin. An independent mark-extrema bound at all states shows that 4x would also have enough initial margin during the sample. This is modeling of available cash, without native venue maintenance/liquidation, fee-tier attribution, or book self-impact.",
            "archive_filter": "Venue hourly OHLC prevents reading full daily files in hours where neither a resting price nor a market exit is reachable. This only excludes impossible fills; order submission and cancellation use earlier confirmed information. Read every print in selected hours and retain exact discrepancy with hourly OHLC where recorded trade aggregation differs.",
            "remaining_boundary": "Model uses observed exchange records as independent matching witnesses. No historical queue entitlement or original venue account execution is claimed. The native FMZ screenshot is a different broker simulation, with unresolved underlying order log, fee terms and broker-specific rules. These small samples are insufficient for forward qualification.",
        },
        "references": {
            "pine_v4_strategy_semantics":PINE_V4,
            "published_binance_fee_example":BINANCE_FEE,
            "binance_archive_schema":BINANCE_TRADE,
            "binance_best_quote_stream":BINANCE_BOOK,
            "binance_funding_history":BINANCE_FUNDING,
        },
        "official_daily_archives": manifests,
        "official_monthly_archive_checksums": {k:v for k,v in archive.items() if "-1h-" in k or "-fundingRate-" in k},
        "audited_market_details":independent,
    }
    OUTPUT.write_bytes((json.dumps(j,indent=2,ensure_ascii=False,default=str)+"\n").encode("utf-8"))
    print(OUTPUT.name,digest(OUTPUT))
    for market, position in independent.items():
        print(market,position["margin_extrema_guard"])


if __name__ == "__main__":
    main()
