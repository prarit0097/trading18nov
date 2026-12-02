from bisect import bisect_right
from pathlib import Path
import json,runpy,sys
r=Path(sys.argv[1]); v=runpy.run_path(str(r/'independent.py'))
quotes, receipts, bars, symbols = (v[k] for k in ('quotes','rows','all_bars','symbols'))
start,end,warm,hour,step = (v[k] for k in ('first','end','warmup','hour','step'))
clocks=range(start,end,step)
threshold = .02
max_age={s:0 for s in symbols}
freshness={n:{'polls':0,'directional_checks':0,'max_ratio':None,'hits':0} for n in (5,10)}
publish_bounds={}
for s in symbols:
 for h in range(50,len(bars[s])):
  lane=bars[s]; current=lane[h]; completed=sum(x['Close'] for x in lane[h-30:h])/30; partial=sum(x['Close'] for x in lane[h-29:h]); low=(partial+current['Low'])/30; high=(partial+current['High'])/30
  publish_bounds[s,h]=(min(completed,low),max(completed,high))
loose={'polls':0,'max_ratio':None,'hits_upper_bound':0}
for t in clocks:
 h=(t-warm)//hour
 mark=[quotes[s][bisect_right(receipts[s],t*1000)-1] for s in symbols]
 ages=[max(t*1000-q[0],t*1000-q[1]) for q in mark]
 for s,age in zip(symbols,ages): max_age[s]=max(max_age[s],age)
 means=[sum(x['Close'] for x in bars[s][h-30:h])/30 for s in symbols]
 offsets=[m-means[0] for m in means]; bids=[q[2]-b for q,b in zip(mark,offsets)]; asks=[q[3]-b for q,b in zip(mark,offsets)]
 state=max((bids[v]-asks[u])/asks[u] for v in range(3) for u in range(3) if u!=v)
 for seconds,stats in freshness.items():
  if max(ages)>seconds*1_000_000: continue
  stats['polls']+=1; stats['directional_checks']+=6; stats['hits']+=sum((bids[v]-asks[u])/asks[u]>threshold for v in range(3) for u in range(3) if u!=v)
  stats['max_ratio']=state if stats['max_ratio'] is None else max(state,stats['max_ratio'])
 # Per-lane predecessor and all received changes between poll-5s and poll+5s. Future inputs widen the bound only and never supply historical fills or decisions.
 earliest=max(start,t-5000); latest=min(t+5000,end-1); h_low=(earliest-warm)//hour; h_high=(latest-warm)//hour
 min_mean=[]; max_mean=[]; raw_min_ask=[]; raw_max_bid=[]
 for s in symbols:
  lo=max(0,bisect_right(receipts[s],earliest*1000)-1); hi=bisect_right(receipts[s],latest*1000)
  band=quotes[s][lo:hi]; raw_min_ask.append(min(x[3] for x in band));raw_max_bid.append(max(x[2] for x in band)); meanset=[publish_bounds[s,j] for j in range(h_low,h_high+1)]; min_mean.append(min(x[0] for x in meanset));max_mean.append(max(x[1] for x in meanset))
 upper_bid=[raw_max_bid[i]-(0 if i==0 else min_mean[i]-max_mean[0]) for i in range(3)]; lower_ask=[raw_min_ask[i]-(0 if i==0 else max_mean[i]-min_mean[0]) for i in range(3)]
 assert min(lower_ask)>0
 upper=max(upper_bid[i]/lower_ask[j]-1 for i in range(3) for j in range(3) if i!=j)
 loose['polls']+=1; loose['hits_upper_bound']+=upper>threshold
 loose['max_ratio']=upper if loose['max_ratio'] is None else max(loose['max_ratio'],upper)
report={'max_latest_change_age_us_by_expiry':max_age,'subset_by_max_allowed_native_and_receipt_age_seconds':freshness,'independent_quote_timing_bound_pm5s_and_optional_forming_hour':loose,'bounded_scope':'A recorded valid BBO remains the most recent changed state until a later update. The stricter subsets independently require both native event and receipt age. The separate conservative bound allows each expiry quote to be selected independently within five seconds of a modeled poll, using the predecessor quote, and either a completed hour or forming hour close anywhere in that hour’s observed high-low. Later states enter this bound only as adverse possibilities. No claim is made about actual GetDepth latency.'}
assert all(x['hits']==0 and x['polls']>0 for x in freshness.values()); assert loose['hits_upper_bound']==0
(r/'clock-sensitivity.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf8'); print(json.dumps(report,ensure_ascii=False,indent=2))
