"""Assemble the sealed Hummingbot Hedge inventory sensitivity report."""

from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = ("preregistration.md", "run_5994_scale.py", "scaled-source-replay.json", "scaled-independent-replay.json")
replay = json.loads((ROOT / "scaled-source-replay.json").read_bytes())
verified = json.loads((ROOT / "scaled-independent-replay.json").read_bytes())
cases = replay["cases"]
assert len(cases) == len(verified) == 6
assert [(r["date"],r["inventory_factor"]) for r in cases] == [
    (day,factor) for day in ("2026-06-01","2026-07-01","2026-08-01") for factor in (2,3)
]
summaries = []
for record, check in zip(cases,verified,strict=True):
    closed = record["closed_adjustments"]
    net_series = [D(c["net_usdt"]) for c in closed]
    assert (record["date"],record["inventory_factor"],len(record["modeled_fills"]),len(closed)) == (
        check["date"], check["inventory_factor"], check["verified_fills"], check["verified_closed_adjustments"]
    )
    overlay, peak, drawdown = D(0), D(0), D(0)
    for net in net_series:
        overlay += net
        peak = max(peak,overlay)
        drawdown = max(drawdown,peak-overlay)
    summaries.append({
        "date_utc": record["date"], "inventory_factor": record["inventory_factor"],
        "usable_tick_count":record["usable_tick_count"],"eligible_tick_count":record["eligible_tick_count"],
        "admitted_modeled_fills":len(record["modeled_fills"]),
        "buy_fills":sum(r["side"]=="BUY" for r in record["modeled_fills"]),
        "sell_fills":sum(r["side"]=="SELL" for r in record["modeled_fills"]),
        "closed_adjustments":len(closed),"closed_adjustment_wins_net":sum(x>0 for x in net_series),
        "closed_overlay_gross_usdt":sum((D(c["gross_usdt"]) for c in closed),D(0)) if closed else None,
        "closed_overlay_fees_usdt":sum((D(c["fee_usdt"]) for c in closed),D(0)) if closed else None,
        "closed_overlay_funding_usdt":sum((D(c["funding_usdt"]) for c in closed),D(0)) if closed else None,
        "closed_overlay_net_usdt":overlay if closed else None,
        "closed_value_series_max_drawdown_usdt":drawdown if closed else None,
        "max_cycle_bbo_mark_drawdown_usdt":max((D(c["max_bbo_drawdown_usdt"]) for c in closed),default=None),
        "terminal_open_adjustment_fill_count":len(record["terminal_open_adjustment_fill_indexes"]),
        "censored":record["censored"],"starting_position_btc":record["initial_perpetual_position_btc"],
        "anchor_btc":record["initialization_anchor"],"terminal_position_btc":record["terminal_position"],
    })

count = sum(item["closed_adjustments"] for item in summaries)
fills = sum(item["admitted_modeled_fills"] for item in summaries)
funding = sum(item["verified_funding_events"] for item in verified)
assert count>0
description = (
    f"The unchanged source admitted {fills} public-quote-modeled fills and closed {count} post-anchor BTC adjustments "
    "across the preregistered 2× and 3× sensitivity on three previously examined dates. A separate raw-archive verifier "
    "matched the orders, modeled costs, dated funding and closed-cycle drawdown. The one-unit publisher fixture remains unclosed. "
    "The known-day sensitivity reports incremental futures cash and exposure without claiming a historical Bybit deployment."
)
report={
    "coverage":[[5994,"Pending baseline · scaled BTC inventory produced verified modeled closes",description]],
    "results":[],
    "source_replay":replay,
    "independent_replay":verified,
    "case_summaries":summaries,
    "inputs_sha256":{name:sha256((ROOT/name).read_bytes()).hexdigest() for name in FILES},
    "unchanged_replay_and_audit": {
        "source_replay_sha256":"08841c909977f12d072d77db6500764cc8d2d71f0bf642143f707b0e8c2ad06e",
        "independent_replay_sha256":"901c0297bc23cba619e8ace8f133cfe05fca9e143c7a247b6d380e3c91c681f0",
        "prior_evidence":"nonpine-round100-hummingbot-hedge-5994-btc-rebalance-boundary.json"
     },
    "limitations":[
        "The market dates were selected for the earlier publisher fixture and their first-run results were known before this sensitivity. The two scales were fixed before these replays. Independent days start with newly scaled publisher holdings and collateral.",
        "Order arrival, full BBO quantity at arrival and regular taker fees are explicit assumptions of the sealed previous engine. Public market quotes and funding records cannot identify historical account execution, fees or settlement.",
        "Initialization and any open terminal adjustment are outside closure P&L. Net settlement accumulates only subsequent return-to-anchor increments. BBO marks use the archived decision and fill samples. Overall equity, actual cash movement and risk on the initial hedge were outside scoring.",
        "The Binance October 31 precision witness is a later snapshot. The minimum notional was reduced to 50 USDT on 2026-04-14 according to the dated Binance notice.",
    ],
    "dated_binance_50_usdt_notional":"https://www.binance.com/en/support/announcement/detail/10999fd17dc045de801c0c78ab29e6fc",
    "independently_reconciled_funding_rows":funding,
}
output=ROOT/"nonpine-round103-hummingbot-hedge-5994-scaled-inventory.json"
output.write_text(json.dumps(report,default=str,ensure_ascii=False,sort_keys=True,indent=2)+"\n",encoding="utf-8",newline="\n")
print(sha256(output.read_bytes()).hexdigest(),output.name)
for row in summaries:
    print(row)

