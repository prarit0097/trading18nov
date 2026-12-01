from decimal import Decimal
from fractions import Fraction
from pathlib import Path
import hashlib
import json

R="nonpine-round75-gammaswap-full-range-6171.json"
W="nonpine-round75-gammaswap-full-range-6171-workbook.json"
E="gamma-lp-near-match-6171-compact.json"
ETH=10**18
USDC=10**6

def doc(p):
 return json.loads(Path(p).read_bytes())

def digest(p):
 return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def close(a,b):
 assert abs(a-Fraction(Decimal(b)))<Fraction(1,10**28),(a,b)

def check():
 report,spread,proof=map(doc,(R,W,E))
 assert report["evidence"]=={"path":E,"sha256":digest(E)}
 assert spread["source_report"]=={"path":R,"sha256":digest(R)}
 S=proof["full_direct_or_staked_shares_unit_boundaries"]
 x=proof["gamma_pool_identity_constraints"]["open_lp_share"]
 assert list(S.values())==[[0,0],[x,0],[x,0],[0,x],[0,x],[0,x],[x,0],[x,0],[0,0]]
 assert proof["gamma_pool_identity_constraints"]["wallet_opened_count_in_prior_exact_pool_census"]==[259,268]
 assert abs(Decimal(proof["initial_lp_covered_to_straddle_notional_ratio"])-Decimal("0.9865606536631217"))<Decimal("0.000000000000001")
 f=proof["input_refund_receipt_reconciliation"]
 assert f["outer_tx_value_wei"]==20_000_000_000_000_000 and f["router_spent_native_wei"]==19_999_999_827_542_806
 assert sum([f["router_spent_native_wei"],f["refunded_unused_native_wei"]])==f["outer_tx_value_wei"]
 assert f["actual_pool_input_token_amounts"]==[f["router_spent_native_wei"],58_951_519]
 assert proof["reward_index_change_blocks"]==[32881173,50637916,50637924]
 assert proof["reward_fact"]["mark_block"]==proof["reward_index_change_blocks"][1]-1
 rs=proof["reward_fact"]["pairs"][1]["reserves"]
 by_event={}
 loans=set()
 check_ids=set()
 for o in proof["observed_lifecycle"]:
  assert o["tx"].startswith("0x") and len(o["tx"])==66 and o["tx"] not in check_ids
  check_ids.add(o["tx"])
  assert o["block"]-1==o["valuation_block"]
  assert len(set(o["archive_witnesses"]))==2
  by_event[o["kind"]]=o
  loans.add(o["such_loan"])
 assert loans=={259,268}
 pre=by_event["LP mint from native ETH and USDC"]
 end=by_event["Full LP burn for WETH and USDC"]
 assert f["tx"]==pre["tx"] and pre["weth_equivalent_and_usdc_delta_raw"]==[-v for v in f["actual_pool_input_token_amounts"]]
 assert pre["owner_paid_gas_wei"]+f["router_spent_native_wei"]==f["native_delta_wei_including_gas"]
 assert end["weth_equivalent_and_usdc_delta_raw"]==[21_979_359_962_825_110,54_065_510]
 borrow=by_event["matched straddle borrow"]
 liquidation=by_event["matched straddle liquidated"]
 assert borrow["utc_unix"]-pre["utc_unix"]==6*60+20
 assert end["utc_unix"]-by_event["All LP shares unstaked"]["utc_unix"]==58
 assert borrow["weth_equivalent_and_usdc_delta_raw"]==[0,-3_000_000]
 assert liquidation["weth_equivalent_and_usdc_delta_raw"]==[0,0] and liquidation["owner_paid_gas_wei"]==0 and liquidation["other_sender_gas_wei"]>0
 assert liquidation["gamma_modes"]==[11] and by_event["separately identified directional loan fully repaid"]["gamma_modes"]==[15,8]
 assert by_event["Gauge reward claimed in AERO"]["aero_delta_atoms"]==19_832_100_969_092_840_309
 assert proof["unpaid_claimable_loan_collateral_atoms"]==[270327646395360,1161215]
 assert proof["unpaid_unstaked_claimable_lp_fee_atoms"]==[9284697157,0]
 assert proof["unpaid_claimable_aero_atoms"]==9143764892376
 assert len(spread["results"])==1
 for all_legs in (False,True):
  h=report["same_wallet_directional_loan_268_included_sensitivity" if all_legs else "closed_outcome_primary_same_actor_LP_and_loan_259"]
  g=Fraction()
  cost=Fraction()
  nwei=0
  funding=Fraction()
  count=0
  grouped=[e for e in proof["observed_lifecycle"] if all_legs or e["such_loan"]==259]
  for row in grouped:
   token0,token1=row["weth_usdc_volatile_reserves_at_mark"]
   weth,usdc=row["weth_equivalent_and_usdc_delta_raw"]
   delta=(Fraction(weth*token1,token0)+usdc)/USDC
   if row["kind"].endswith(" borrow") or row is pre:funding-=delta
   payout=Fraction(row["aero_delta_atoms"]*rs[0],rs[1]*USDC)
   tx_fee=Fraction(row["owner_paid_gas_wei"]*token1,token0*USDC)
   nwei+=row["owner_paid_gas_wei"]
   count+=int(row["owner_paid_gas_wei"]>0)
   cost+=tx_fee
   g+=delta+payout
  n=g-cost
  rw,ru=end["weth_usdc_volatile_reserves_at_mark"]
  u0,u1=proof["unpaid_claimable_loan_collateral_atoms"]
  y0,y1=proof["unpaid_unstaked_claimable_lp_fee_atoms"]
  residual=Fraction((u0+y0)*ru,rw*USDC)+Fraction(u1+y1,USDC)+Fraction(proof["unpaid_claimable_aero_atoms"]*rs[0],USDC*rs[1])
  for value,key in [(funding,"entry_marked_capital_usdc"),(g,"reported_gross_before_gas_usdc"),(cost,"owner_gas_fee_usdc"),(n,"reported_net_from_paid_flows_usdc"),(n+residual,"indicative_mark_total_including_uncollected_assets_before_new_claim_gas_usdc"),(max(Fraction(),-n)/funding,"closed_drawdown_fraction_of_initial_capital")]:
   close(value,h[key])
  assert nwei==h["total_owner_fee_wei"] and count==h["owner_cost_transaction_count"]==(13 if all_legs else 10)
  if not all_legs:
   assert n<0 and n+residual<0
   row=spread["results"][0]
   assert row["trades"]==1 and row["net_wins"]==0 and row["unsettled"]==0
   assert abs(row["net"]-float(n))<1e-13 and abs(row["fees"]-float(cost))<1e-13
   assert abs(row["net_dd_pct"]-float(-n/funding))<1e-13

 print("Verified two observed paths, near-matched LP and straddle paid flows plus separate directional overlay. Matched 13 actor-cost receipts, exact shares, rewards, closure, outstanding balances, and workbook math.")

if __name__=="__main__":check()
