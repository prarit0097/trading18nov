"""Compact raw training endpoints and broker entries for a portable audit."""
from collections import defaultdict
from urllib.parse import urlparse,parse_qs
from census_forecast_inputs import *
from census_forecast_checks import groups,source_index,vote,compact
def train():
    fit=read(HERE/"census_forecast_fit.json.gz");stored={};sel=groups();hist=read(HERE/"openlot_census_entries.json.gz")["entries"]
    for k,(a,b) in PERIODS.items():
        ix=source_index(hist,k,sel)
        for t in range(a,b,300):
            if t%3600 in (300,1200,2100) and vote(t,ix)[0]:stored[t]=True;stored[t+600]=True
    rows={s:{} for s in NAMES}
    for item in fit["receipts"]:
        url=item["url"];raw=gzip.decompress((R/(h(url.encode())+".gz")).read_bytes());assert h(raw)==item["hash"]
        query=parse_qs(urlparse(url).query);s=query["symbol"][0]
        for z in json.loads(raw)["result"]:
            if z["time"] in stored:rows[s][str(z["time"])]=[z["open"],z["volume"]]
    payload=dict(fit=h((HERE/"census_forecast_fit.json.gz").read_bytes()),rows=rows,clocks=sorted(stored))
    save(HERE/"census_forecast_training_endpoints.json.gz",payload)
def clock(name,doc):
    end=doc["supplied_through"];receipt=compact(end)
    row=dict(fit=doc["fit_sha256"],end=end,entries=receipt)
    save(HERE/("census_forecast_"+name+"_sources.json.gz"),row)
if __name__=="__main__":
    train();window=read(HERE/"census_forecast_holdout.json.gz")["window"];clock("holdout",window)
