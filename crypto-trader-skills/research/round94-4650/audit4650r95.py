from collections import Counter
from decimal import Decimal as D, localcontext
from pathlib import Path
import json

p=Path("fmz-native-round95-4650-feed-and-cost-basis.json")
o=json.loads(p.read_bytes())
assert o["results"]==[] and o["status"]=="pending"
variant=o["current_FMZ_data_diagnostics"]["scenarios"]
assert len(variant)==32 and o["current_FMZ_data_diagnostics"]["exact_native_event_realized_fee_joint_matches"]==[]
matched=[]
changed=Counter()
with localcontext() as dec:
 dec.prec=55
 for k,v in variant.items():
  rows=v["complete_closed_diagnostic_ledger"]
  eq=peak=D(50000)
  gross=after_fee=dd=D(0)
  wins=0
  for row in rows:
   g=(D(row["exit_price"])-D(row["entry_price"]))*row["side"]*D(row["qty"])
   f=(D(row["exit_price"])+D(row["entry_price"]))*D(row["qty"])*D(".0001")
   net=g-f+D(row["cash_funding"])
   for a,b in ((g,row["gross"]),(f,row["costs"]),(net,row["net"])):
    assert abs(a-D(b))<D("1e-18")
   eq+=net
   gross+=g
   after_fee+=g-f
   peak=max(eq,peak)
   dd=max(dd,(peak-eq)*100/peak)
   wins+=net>0
  assert v["close_count"]==len(rows) and v["close_wins_after_fees_and_funding"]==wins
  assert abs(D(v["gross"])-gross)<D("1e-18")
  assert abs(D(v["closed_after_fees"])-after_fee)<D("1e-18")
  assert abs(D(v["closed_net"])-(eq-D(50000)))<D("1e-18")
  assert abs(D(v["closed_dd_pct"])-dd)<D("1e-18")
  if "basis_fee_0_" in k:
   w=variant[k.replace("basis_fee_0_","basis_fee_0.0001_")]
   if D(v["gross"])!=D(w["gross"]) and abs(D(v["gross"])-D(w["gross"]))>D("1e-18"):
    changed["gross"]+=1
   if v["fill_events"]!=w["fill_events"]:
    changed["count"]+=1
   if v["terminal_price"]!=w["terminal_price"]:
    changed["terminal_entry"]+=1
  if v["terminal_price"]=="24961.199":
   matched.append(k)
 f=o["current_response_feed_and_market_receipts"]
 assert f["BTC"]["fmz_vs_official_binance_hourly"]["equal_ohlc"]==7632
 assert f["BTC"]["fmz_vs_official_binance_hourly"]["equal_volume"]==7632
 assert f["ETH"]["fmz_vs_official_binance_hourly_February"]["equal_ohlc"]==672
 s=o["signed_market_paths_under_disclosed_limit_clock"]["witnesses"]
 for j,k in (("0","stop"),("16","take")):
  assert s[j]["conflict_count"]==0
  assert D(s[j][k+"_cumulative_size_witness"]["cumulative_crossing_size"])>D(s[j]["buy_input"]["entry_full_qty_assuming_conservative_limit_price"])
print("Cash, drawdown, 32 variants, market crossings verified",changed,matched)
