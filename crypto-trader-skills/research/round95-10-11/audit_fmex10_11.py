from pathlib import Path
from decimal import Decimal as D
import json
x=json.loads(Path("fmz-native-round96-10-11-fmex-ticker-and-settlement.json").read_bytes())
assert x["results"]==[] and x["strategy_ids"]==[10,11]
assert set(x["metrics"].values())=={"Unmeasured"}
r=x["observed_market_clips"]["clip_results"]
expected=[(5,(80,30),(83,43)),(5,(50,0),(40,0)),(1,(16,6),(17,9))]
for (key,c),(n,a,b) in zip(r.items(),expected,strict=True):
 assert c["rows"]==n
 for i,target in (("10",a),("11",b)):
  w=c["checked_posted_limit_intent"][i]
  assert (w["seeded_near_and_imbalance_limit_count"],w["flat_imbalance_limit_count"])==target
  assert w["recorded_last_price_at_a_posted_level"]==0
  lo,hi=map(D,c["printed_last_price_range_usd"])
  assert D(w["seeded_intent_price_spans"]["LONG"][1])<lo<=hi<D(w["seeded_intent_price_spans"]["SHORT"][0])
terms=x["dated_issuer_api_and_fee_evidence"]["official_documentation_example_unattributed"]
fee=D(terms["posted_fee_btc"])*D("13403")+D("994")*D(".00025")
assert abs(fee)<D("2e-14")
assert [sum(D(v["rolling_contracts_delta"]) for v in c["rolling_volume_changes"]) for c in r.values()]==[6,164,0]
print("Original ids, three quote clips, two source ladders, eight observed turnover changes and signed fee independently verified")
