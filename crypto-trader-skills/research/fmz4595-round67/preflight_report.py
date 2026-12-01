from datetime import datetime,timezone
from decimal import Decimal
from pathlib import Path
from hashlib import sha256
import gzip,json
root=Path(__file__).resolve().parent
read=lambda p:json.loads((root/p).read_bytes())
hashfile=lambda p:sha256((root/p).read_bytes()).hexdigest()
source=read("stage-receipt.json")
original=source["original_range"]
assert original["february_1_exact_rows"]==274095
assert all(x["code"]=="51001" for x in original["v5_history_expired_errors"]) and original["no_key_non_boundary_response"]["code"]==10
case=json.loads(gzip.decompress((root/"first4595.json.gz").read_bytes()))
assert len(case["results"])==4
diag=[]
for r in case["results"]:
    summary=r["terminal"]
    orders=[e for e in r["events"] if e[0]=="order"]
    fills=[e for e in r["events"] if e[0]=="fill"]
    assert not r["closed"] and not r["required"] and len(orders)==1 and sum(row[5] for row in fills)==8
    assert len(summary["position"])==1 and summary["position"][0]["qty"]==8 and not summary["pending"]
    assert abs(sum(row[9] for row in fills)-summary["fees"])<1e-12
    assert all(row[2]==1 and row[3]==1 and row[4]==0 and row[6]<=orders[0][5] for row in fills)
    diag.append({"latency":r["latency_ms"],"daily_phase_ms":r["day_phase_ms"],"order":orders[0],"fills":fills,
                 "terminal_marked_only":summary,"native_cmi_count":len(r["regimes"]),"scope":"open 8-contract long and no strategy exit before cutoff"})
catalog=read("pinned-catalog.json")
entry=next(x for x in catalog if x["id"]==4595)
checkpoint={
   "coverage":[[4595,"Pending - original 2021 quarter archive and alternate exit","Exact public source and all overrides verified. Same-venue later dated ETH contract native replay confirms an eight-contract long entry on dated official books. The alternate lifecycle was still open at the original observation cutoff and the Jan 1 to Feb 13 2021 authored sample remains incomplete."]],
   "results":[],
   "metrics":dict.fromkeys(("completedTrades","winRate","grossPnl","netPnl","maxDrawdown")),
   "source":entry,
   "market_evidence":source,
   "source_samples":diag,
   "source_archive_receipts":{"preflight_sha256":hashfile("first4595.json.gz"),"stage_sha256":hashfile("stage.py"),
                              "source_body_sha256":source["source"]["body_sha256"],"replay_sha256":hashfile("replay.cjs")},
   "remaining_exact_dependency":"Complete 2021 ETH-USD-210326 dated quote/trade/calibrated FMZ engine feed with ≥31 trading days of daily CMI warmup. The two observed monthly-boundary samples are insufficient and cannot be replaced by the generic quarter alias.",
   "alternate_settings":"ETH-USD-260925 Sep10–11 2026. Start .1 ETH, 10x original leverage, original parameter overrides, modeled 50/100/200ms exchange latency, 100ms signed tape decision visibility, maker .02% taker .05%. Scope shows modeled entries only; all mark and realized metrics for settled score remain null.",
}
output=root/"receipts"/"fmz-native-round67-4595-eth-quarter-entry.json"
output.write_text(json.dumps(checkpoint,indent=2,allow_nan=False)+"\n",encoding="utf8")
print(output.name,hashfile(output))
