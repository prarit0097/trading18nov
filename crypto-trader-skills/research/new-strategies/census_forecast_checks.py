"""Reconstruct development and holdout decisions, price bounds and matched P&L independently."""
from collections import defaultdict,Counter
from decimal import Decimal as D
from pathlib import Path
from statistics import median
from math import isclose
from hashlib import sha256
from urllib.parse import urlsplit, parse_qs
import gzip,json

HERE=Path(__file__).resolve().parent
SCRATCH=Path("F:/Trade-research-scratch/census-forecast")
def read(p):return json.loads(gzip.decompress(p.read_bytes()) if p.suffix==".gz" else p.read_bytes())
def h(p):return sha256(p.read_bytes()).hexdigest()
def near(a,b):assert isclose(float(a),float(b),rel_tol=1e-10,abs_tol=1e-10),(a,b)
def source_index(raw,period,eligible):
    out={}
    for r in raw:
        i=r["id"]
        if i not in eligible:continue
        n,markets=eligible[i]
        for s in markets:
            group=next(x for x in r['results'] if x['s']==s and x['period']==period)
            clocks=defaultdict(set)
            if 'error' in group:out[i,s]=None;continue
            for ms,sign in group["entries"]:clocks[ms//1000+n*60].add(sign)
            out[i,s]=clocks
    assert set(out)=={(i,s) for i,(_,ss) in eligible.items() for s in ss}
    return out
def vote(t,ix):
    data={"BTCUSD":{},"ETHUSD":{}}
    if None in ix.values():return 0,None
    for (i,s),timeline in ix.items():
        valid=[k for k in timeline if t-1200<k<=t-300]
        if valid:
            sides=timeline[max(valid)]
            if len(sides)==1:data[s][str(i)]=list(sides)[0]
    a,b=data.values();x,y=sum(a.values()),sum(b.values())
    return ((1 if x>0 else -1) if x*y>0 and len(set(a)|set(b))>=2 else 0),data
def groups():
    d=read(HERE/"openlot_results.json.gz")["configs"];elig={}
    for r in d:
        if r["id"]==5233 or not r["adverse_both_positive"] or not any(x["unsettled"] for x in r["windows"]):continue
        e=elig.setdefault(r["id"],(r["minutes"],set()))
        e[1].update(["BTCUSD","ETHUSD"] if r["market"]=="BTC + ETH" else [r["market"]])
    return elig
def compact(end):
    src=[]
    for n in (15,30,60):
        src.extend(json.loads(k) for k in (SCRATCH/str(end)/f"{n}-out.jsonl").read_bytes().splitlines())
    return src
def verify_witness(path, eligible, weights):
    window = read(path)
    row, = window["clocks"]
    slot = row["t"]
    cutoff = slot - 300
    assert window["book"] == "prospective"
    assert cutoff == window["supplied_through"]
    assert cutoff <= window["begin"] <= window["finished"] < slot
    assert window["returned_before_slot"] is True
    samples = read(HERE / f"census_forecast_{slot}_sources.json.gz")
    assert samples["end"] == cutoff and samples["fit"] == window["fit_sha256"]
    by_source = source_index(samples["entries"], "period", eligible)
    for timeline in by_source.values():
        if timeline:
            assert max(timeline) <= cutoff
    verify_window(window, by_source, weights)
    for name, host, target in (
        ("source_receipts", "cdn-ind.testnet.deltaex.org", {"BTCUSD", "ETHUSD"}),
        ("price_receipts", "api.india.delta.exchange", set(weights))
    ):
        last = {}
        for receipt in window[name]:
            uri = urlsplit(receipt["url"])
            params = parse_qs(uri.query)
            symbol, = params["symbol"]
            start, end = int(params["start"][0]), int(params["end"][0])
            assert uri.hostname == host and uri.path == "/v2/history/candles"
            assert params["resolution"] == ["5m"] and start <= end < cutoff
            if name == "price_receipts":
                assert start == cutoff - 300 and end == cutoff - 1
            else:
                assert "error" not in receipt and receipt["count"] == (end + 1 - start) // 300
            last[symbol] = max(last.get(symbol, 0), end)
        assert set(last) == target and set(last.values()) == {cutoff - 1}
    return slot
def verify_raw_witness(window):
    """Optional local check against the original archived public HTTP bodies."""
    seen = {}
    for label in ("source_receipts", "price_receipts"):
        for receipt in window[label]:
            url = receipt["url"]
            query = parse_qs(urlsplit(url).query)
            symbol, = query["symbol"]
            begin, end = int(query["start"][0]), int(query["end"][0])
            path = SCRATCH / (sha256(url.encode()).hexdigest() + ".gz")
            raw = gzip.decompress(path.read_bytes())
            assert sha256(raw).hexdigest() == receipt["hash"]
            reply = json.loads(raw)
            by_time = {r["time"]: r for r in reply["result"]}
            assert reply["success"] and len(by_time) == len(reply["result"]) == receipt["count"]
            assert set(by_time) == set(range(begin, end + 1, 300))
            if label == "price_receipts":
                seen[symbol] = by_time[begin]
    for row in window["clocks"]:
        for symbol, value in row.get("reference_closes", {}).items():
            assert seen[symbol]["volume"] > 0
            near(seen[symbol]["close"], value)
def verify_window(doc,index,weights):
    symbols=set(weights)
    for row in doc['clocks']:
        sign,by=vote(row["t"],index);assert sign==row["sign"]
        if by is not None:assert by==row["by"]
        if "sides" in row:
            p=row["reference_closes"];assert len(p)==5
            # Use the original immutable testnet product multiplier for all five contracts.
            meta=read(HERE/"openlot_802_market.json.gz")["products"]["production"]
            costs={}
            for s in symbols:
                notional=3*float(meta[s]["contract_value"])*p[s];forecast=sign*weights[s]*notional
                costs[s]=abs(forecast)-.001335*(2*notional+forecast);near(costs[s],row["scores"][s])
            coins=sorted(symbols,key=lambda s:(-costs[s],s))[:4];near(sum(costs[s] for s in coins),row["room"])
            assert {s:(1 if sign*weights[s]>0 else -1) for s in coins}==row["sides"]
            assert row["status"]=="forecast_cost_veto"
def verify_costs(z):
    n=0
    meta=read(HERE/"openlot_802_market.json.gz")["products"]
    for venue,modes in z["venues"].items():
        for mode,models in modes.items():
            for arm,table in models.items():
                for episode in ("account","standalone"):
                    net=0;wins=0;count=0
                    for rec in table["events"]:
                        chosen=rec[episode]
                        if chosen["status"]!="modeled":continue
                        event=next(y for y in z["window"]["clocks"] if y["t"]==rec["t"])
                        for s,l in chosen["legs"].items():
                            p=z["prices"][venue][s];t=rec["t"];u=l["exit_evidence_clock"]
                            assert t<=u<=t+600 and p[str(t)][4]>=3 and p[str(u)][4]>=3
                            side=event["sides"][s]*(1 if arm=="candidate" else -1) if arm!="all_long" else 1
                            quantity=3*float(meta[venue][s]["contract_value"]);entry=l["entry"];exit_=l["exit"]
                            near(p[str(t)][0],entry);near(quantity*side*(exit_-entry),l["gross"])
                            near(quantity*(entry+exit_)*.00059,l["fee"]);near(quantity*(entry+exit_)*.0003,l["drag"])
                            near(l["gross"]-l["fee"]-l["drag"],l["net"]);n+=1
                        near(sum(l["net"] for l in chosen["legs"].values()),chosen["net"])
                        count+=1;net+=chosen["net"];wins+=chosen["net"]>0
                    assert count==table[episode]["closed"] and wins==table[episode]["wins"]
                    if count:near(net,table[episode]["totals"]["net"])
    return n
def run(raw_witness=False):
    fit=read(HERE/"census_forecast_fit.json.gz");w=fit["weights"];eligible=groups();assert len(eligible)==14
    src=read(HERE/"openlot_census_entries.json.gz")["entries"]
    starts={"nov12_18":(1794441600,1795046400),"nov28_dec02":(1795824000,1796256000)}
    inputs=read(HERE/"census_forecast_training_endpoints.json.gz")
    assert inputs["fit"]==h(HERE/"census_forecast_fit.json.gz")
    record={s:{int(t):dict(open=row[0],volume=row[1]) for t,row in series.items()} for s,series in inputs["rows"].items()}
    allobs=[];qualified=0
    for name,(a,b) in starts.items():
        idx=source_index(src,name,eligible)
        for t in range(a,b,300):
            if t%3600 not in (300,1200,2100):continue
            side,by=vote(t,idx)
            if not side:continue
            qualified+=1
            pairs={s:[record[s].get(u) for u in (t,t+600)] for s in w}
            if not all(all(r and r["volume"]>=3 for r in pair) for pair in pairs.values()):continue
            allobs.append(dict(t=t,sign=side,by=by,prices={s:[r["open"] for r in pair] for s,pair in pairs.items()}))
    assert allobs==fit["observations"] and qualified==fit["qualified"]
    loo={}
    for s,val in w.items():
        day=defaultdict(list)
        for q in allobs:
            a,b=q["prices"][s];day[q["t"]//86400].append(q["sign"]*(b-a)/a)
        means=[sum(x)/len(x) for x in day.values()]
        near(median(means),val)
        jk=[median(means[:i]+means[i+1:])*10000 for i in range(len(means))];loo[s]=[min(jk),max(jk)]
    bounds={s:10000*(abs(val)-.001335*(2-abs(val))) for s,val in w.items()}
    assert all(v<0 for v in bounds.values())
    verified=[]
    for p in [HERE/"census_forecast_holdout.json.gz",*sorted(HERE.glob("census_forecast_*_result.json.gz"))]:
        z=read(p);doc=z["window"]
        name="holdout" if doc["book"]=="retrospective" else str(doc["clocks"][0]["t"])
        raw=read(HERE/("census_forecast_"+name+"_sources.json.gz"))
        assert raw["fit"]==doc["fit_sha256"] and raw["end"]==doc["supplied_through"]
        ix=source_index(raw["entries"],"period",eligible)
        verify_window(doc,ix,w);verified.append((p.name,len(doc["clocks"]),verify_costs(z)))
    witnessed = []
    for path in sorted(HERE.glob("census_forecast_*_witness.json.gz")):
        slot = verify_witness(path,eligible,w)
        if raw_witness:
            verify_raw_witness(read(path))
        final = HERE / f"census_forecast_{slot}_result.json.gz"
        if final.exists():
            outcome = read(final)
            attest = outcome["saved_source"]
            assert outcome["attended_before_entry"] and outcome["window"] == read(path)
            assert attest["digest"] == h(path) and attest["t"] == slot
            assert outcome["window"]["finished"] <= attest["saved"] < slot
        witnessed.append(slot)
    return dict(qualification_events=qualified,usable=len(allobs),days=len(fit["days"]),bounds_bps=bounds,leave_one_day_out_bps=loo,checked=verified,witnessed=witnessed)
if __name__=="__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-witness",action="store_true",help="Also authenticate archived HTTP bodies from the local public data cache.")
    print(json.dumps(run(parser.parse_args().raw_witness),indent=2))
