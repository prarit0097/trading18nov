from datetime import date
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import runpy
import sys

prior_script, prior_data, output = map(Path,sys.argv[1:])
sys.argv=[str(prior_script),str(prior_data)]
scope=runpy.run_path(str(prior_script),run_name="__main__")
rows=scope["native"]
shelf=scope["shelves"]
begin,end=date(2023,6,1),date(2024,3,31)
cl=shelf[3,"closed"]
legacy=shelf[3,"legacy"]
tick=D(".1")
cases={}
threshold_checks=0
for i,(d, o, h, lo, c) in enumerate(rows):
    if not begin<=d<=end: continue
    threshold_checks+=1
    up, low=cl[d]
    other_up, other_low=legacy[d]
    if None in (up,low,other_up,other_low) or up!=other_up:
        continue
    buy=up+tick
    if not (o<buy<=h and lo>max(low,other_low)-tick): continue
    exits=[]
    for model in (cl,legacy):
        hit=next(((k,model[k][1]-tick) for k,_,_,bottom,_ in rows[i+1:] if k<=end and bottom<=model[k][1]-tick),None)
        exits.append(hit)
    if not exits[0] or exits[0]!=exits[1]: continue
    exit_d, stop = exits[0]
    if exit_d in cases: continue
    cases[exit_d]={"entry_day":str(d),"entry_trigger":str(buy),"entry_day_open":str(o),
                  "exit_day":str(exit_d),"exit_trigger":str(stop),
                  "earliest_prior_causal_sell_distance":str(min(l-(cl[k][1]-tick) for k,_,_,l,_ in rows if d<=k<exit_d))}
results=sorted(cases.values(),key=lambda k:k["entry_day"])
p=prior_data/"round122-2954-first-day-screen.json"
report={"strategy_id":2954,"date_bound":[str(begin),str(end)],"candidate_days_considered":threshold_checks,
        "inclusive_candidate_exits":len(results),"candidates":results,"prior_daily_data_sha256":hashlib.sha256(p.read_bytes()).hexdigest()}
output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
print(json.dumps(report,indent=1))
