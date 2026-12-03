"""Train the fixed development-only response and record its source labels and daily contributions."""
from collections import defaultdict
from statistics import median,mean
from census_forecast_inputs import *
def run():
    hist=read(HERE/"openlot_census_entries.json.gz")["entries"];c=configs()
    tabs,receipts=panel([j for a,b in PERIODS.values() for s in NAMES for j in sliced("production",s,"1m",a,b)])
    observations=[];daily=defaultdict(lambda:defaultdict(list));qualified=0
    for label,(a,b) in PERIODS.items():
        for t in range(a,b,300):
            if t%3600 not in (300,1200,2100):continue
            x=proposals(t,hist,label,c);sign=x["sign"]
            if not sign:continue
            qualified+=1
            ends={s:[tabs["production","1m",s].get(u) for u in (t,t+600)] for s in NAMES}
            if not all(all(q is not None and q["volume"]>=3 for q in rr) for rr in ends.values()):continue
            prices={s:[q["open"] for q in pair] for s,pair in ends.items()}
            for s,(p,q) in prices.items():daily[t//86400][s].append(sign*(q/p-1))
            observations.append(dict(t=t,by=x["by"],sign=sign,prices=prices))
    cells={str(day):{s:mean(val) for s,val in markets.items()} for day,markets in daily.items()}
    weights={s:median(row[s] for row in cells.values()) for s in NAMES} if len(cells)>=4 else None
    d=dict(protocol=h((HERE/"census_forecast_protocol.md").read_bytes().replace(b"\r\n",b"\n")),
           native_entry_file=h((HERE/"openlot_census_entries.json.gz").read_bytes()),qualified=qualified,usable=len(observations),days=cells,weights=weights,
           observations=observations,receipts=receipts)
    save(HERE/"census_forecast_fit.json.gz",d)
    print(qualified,len(observations),len(daily),weights)
if __name__=="__main__":run()
