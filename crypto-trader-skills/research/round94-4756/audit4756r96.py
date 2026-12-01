import json
from pathlib import Path
from decimal import Decimal as D,localcontext
from datetime import datetime
from collections import Counter

p=Path("fmz-native-round96-4756-btc-eth-capacity.json")
o=json.loads(p.read_bytes())
assert o["status"]=="pending" and o["results"]==[]
matrix=o["executable_configuration_matrix"]
assert len(matrix)==8 and not any(r["emits_published_coin_m_subscription"] for r in matrix)
assert not any(r["matches_wallet_asset_lookup"] for r in matrix if r["fmz_currency"].endswith("USDT"))
assert all(r["emits_admissible_USD_M_symbol"]==r["xbtApi"] for r in matrix if r["fmz_currency"].endswith("USDT"))
models=o["market_eligibility_diagnostics"]["models"]
assert len(models)==24
d=Counter()
w=[]
with localcontext() as ctx:
 ctx.prec=65
 for label,m in models.items():
  closes=m["closed_cohorts"]
  d["cohorts"]+=len(closes)
  d["unknown_funding"]+=m["unresolved_funding_overlaps"]
  assert len(closes)==m["counterfactual_reversal_count"]
  val="BTC" if label.startswith("BTC") else "ETH"
  face=D(100 if val=="BTC" else 10)
  s=D(0)
  for row in closes:
   entry,exit=D(row["entry_price"]),D(row["exit_price"])
   q=D(row["contracts"])
   pnl=(exit-entry)/(entry*exit)*face*q*row["long_or_short"]
   fee=(entry+exit)/(entry*exit)*face*q*D("0.0005")
   assert abs(D(row["gross_settlement_asset"])-pnl)<D("1e-37")
   assert abs(D(row["fees_settlement_asset"])-fee)<D("1e-37")
   assert row["entry_ts_utc"]<row["exit_ts_utc"]
   if row["funding_settlement_asset"] is None:
    assert row["funding_window_overlap"] and row["net_settlement_asset"] is None
   else:
    assert not row["funding_window_overlap"] and D(row["funding_settlement_asset"])==0
    net=pnl-fee
    assert abs(D(row["net_settlement_asset"])-net)<D("1e-37")
    s+=net
    if row["entry_signed_market_witness"] and row["exit_signed_market_witness"]:
     w.append((label,str(net),row["entry_ts_utc"],row["exit_ts_utc"]))
  if not m["unresolved_funding_overlaps"]:
   assert abs(D(m["counterfactual_closed_after_fee_funding"])-s)<D("1e-37")
  if closes:
   assert m["final_open_unsettled"] is not None
  for event in m["market_decisions"]:
   assert event["packet_arrival_utc"]<=event["decision_utc"]
   assert event["open_quote_arrival_utc"]<=event["open_order_timestamp_utc"]
   if "close_quote_arrival_utc" in event:
    assert event["close_quote_arrival_utc"]<=event["decision_utc"]
   assert D(event["open_displayed_contracts"])>=D(event["open_required_contracts"])
assert w
print("24 timing/route cases, independent fee/inverse/cash equations",d)
print("Causal cases with two signed-print witnesses, excluding ambiguous funding",w)
