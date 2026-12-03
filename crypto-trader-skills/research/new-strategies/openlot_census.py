"""Price all prespecified original source entries with the same causal ten-minute convention."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from math import comb
import gzip,json
from urllib.parse import urlencode

from openlot_census_source import FOLDER,HERE,BASE,PERIODS,SYMS,get,saved
from basket_replay import reserve,CASH
REG=HERE/"openlot_census_protocol.md"

def price_pack():
    jobs=[]
    for venue,base in BASE.items():
        for s in SYMS:
            jobs.append((venue,s,"meta",base+"products/"+s))
            for a,b in PERIODS.values():
                for t in range(a,b,86400):jobs.append((venue,s,t,base+"history/candles?"+urlencode(dict(symbol=s,resolution="1m",start=t,end=t+86399))))
    def fetch(job):
        v,s,t,url=job;raw=get(url);record=json.loads(raw);assert record["success"]
        return (v,s,t,url,sha256(raw).hexdigest(),record["result"])
    prices={v:{s:{} for s in SYMS} for v in BASE};products=defaultdict(dict);receipt=[]
    with ThreadPoolExecutor(6) as pool:
        for v,s,t,url,h,data in pool.map(fetch,jobs):
            receipt.append(dict(v=v,s=s,start=t,url=url,sha256=h,n=1 if t=="meta" else len(data)))
            if t=="meta":
                assert data["symbol"]==s and data["notional_type"]=="vanilla" and data["contract_type"]=="perpetual_futures" and not data["is_quanto"]
                products[v][s]={k:data[k] for k in ("id","symbol","contract_value","tick_size","taker_commission_rate","contract_type","notional_type","contract_unit_currency")}
            else:
                for r in data:
                    assert t<=r["time"]<t+86400 and r["time"]%60==0 and r["time"] not in prices[v][s] and r["open"]>0 and r["volume"]>=0
                    prices[v][s][r["time"]]=(r["open"],r["volume"])
    saved(HERE/"openlot_census_prices.json.gz",dict(receipts=receipt,products=products,prices=prices))
    return products,prices

def configs():
    row=json.loads(gzip.decompress((HERE/"openlot_results.json.gz").read_bytes()))
    out={}
    for v in row["configs"]:
        if not v["adverse_both_positive"] or not any(w["unsettled"] for w in v["windows"]):continue
        currency=SYMS if " + " in v["market"] else (v["market"],)
        entry=out.setdefault(v["id"],dict(assets=set(),minutes=v["minutes"],rule=v["rule"]))
        entry["assets"].update(currency)
    assert len(out)==15
    return out
def assemble(source,cfg):
    out={};periods=source.get("results",[])
    for label,(a,b) in PERIODS.items():
        group=[r for r in periods if r["period"]==label and r["s"] in cfg["assets"]]
        errors={r["s"]:r["error"] for r in group if r.get("error")}
        for s in cfg["assets"]-{r["s"] for r in group}:errors[s]=source.get("reason","missing source market")
        cand=defaultdict(set);raw=Counter();warm=Counter()
        for r in group:
            if r.get("error"):continue
            assert len(r["entries"])==r["closes"]+r["unsettled"]
            for ms,side in r["entries"]:
                assert int(ms)==ms and ms%60000==0 and side in (-1,1)
                ts=ms//1000; symbol=r["s"].replace("USDT","USD");entry=ts+60*(cfg["minutes"]+1)
                if not (a<=ts and entry+600<b):
                    warm["outside_sample"]+=1;continue
                raw["in_sample_lot_rows"]+=1;cand[entry,symbol].add(side)
        events=[]
        for (t,s),signs in sorted(cand.items()):
            if len(signs)!=1:raw["opposite_at_clock"]+=1;continue
            if t//3600!=(t+600)//3600:raw["funding_crossing"]+=1;continue
            events.append(dict(t=t,s=s,side=next(iter(signs))))
        raw["distinct_in_sample_clocks"]=len(cand);raw["eligible_after_clock_checks"]=len(events)
        out[label]=dict(source_errors=errors,source_complete=not errors,source_counts=dict(raw,**warm),events=events)
    return out
def outcome(p,serie,e):
    t,s,side=e["t"],e["s"],e["side"]
    def price(u):
        q=serie.get(u)
        return D(str(q[0])) if q and q[1]>=3 else None
    a,b=price(t),price(t+600)
    if a is None:return dict(status="entry_volume_or_price_missing")
    qty=3*D(str(p["contract_value"]));o=[dict(symbol=s,quantity=str(qty),leverage=5)]
    if not all(reserve(o,{s:a},{s:k},{s:p},CASH,D(0)) for k in (1,-1)):return dict(status="paired_risk_veto")
    if b is None:return dict(status="deadline_volume_or_price_missing")
    gross=side*qty*(b-a);turn=qty*(a+b);fee=turn*D(".00059");drag=turn*D(".00030");cost=fee+drag
    return dict(status="priced",a=float(a),b=float(b),gross=float(gross),fee=float(fee),drag=float(drag),net=float(gross-cost),stress=float(gross-cost*D("1.5")),reverse_net=float(-gross-cost),reverse_stress=float(-gross-cost*D("1.5")))
def signtest(vals):
    nonzero=[i for i in vals if abs(i)>1e-10];n=len(nonzero);wins=sum(v>0 for v in nonzero)
    return dict(days=n,positive= wins,p=sum(comb(n,k) for k in range(wins,n+1))/2**n if n else 1.)
def run():
    specs=configs();products,prices=price_pack()
    tape=json.loads(gzip.decompress((HERE/"openlot_census_entries.json.gz").read_bytes()))
    result={};tests={}
    for src in sorted(tape["entries"],key=lambda r:r["id"]):
        i=src["id"];cfg=specs[i];blocks=assemble(src,cfg);daily={v:defaultdict(float) for v in BASE}
        for name,block in blocks.items():
            block["venues"]={}
            for venue in BASE:
                rows=[]
                for e in block["events"]:
                    q=outcome(products[venue][e["s"]],prices[venue][e["s"]],e);rows.append(q)
                    if q["status"]=="priced":daily[venue][e["t"]//86400]+=2*q["gross"]
                kept=[r for r in rows if r["status"]=="priced"]
                block["venues"][venue]=dict(rows=rows,counts=Counter(r["status"] for r in rows),n=len(kept),wins=sum(r["net"]>0 for r in kept),
                      metrics={k:sum(r[k] for r in kept) if kept else None for k in ("gross","fee","drag","net","stress","reverse_net","reverse_stress")})
        result[i]=dict(assets=sorted(cfg["assets"]),minutes=cfg["minutes"],source=cfg["rule"],blocks=blocks,daily={v:dict(q) for v,q in daily.items()})
        complete=all(z["source_complete"] for z in blocks.values())
        for venue in BASE:
            test=signtest(list(daily[venue].values()))
            if not complete:test["p"]=1.
            tests[venue,i]=test
        result[i]["native_model_pass"]=complete and all((q:=v["venues"]["demo"])["n"]>=10 and q["metrics"]["stress"]>0 and q["metrics"]["net"]>q["metrics"]["reverse_net"] for v in blocks.values())
    for venue in BASE:
        ordered=sorted(result,key=lambda i:tests[venue,i]["p"]);running=0
        for rank,i in enumerate(ordered):
            tst=tests[venue,i];running=max(running,(len(result)-rank)*tst["p"]);tst["holm"]=min(1.,running)
            result[i].setdefault("sign_test",{})[venue]=tst
    saved(HERE/"openlot_census_results.json.gz",dict(protocol_sha256=sha256(REG.read_bytes().replace(b"\r\n",b"\n")).hexdigest(),sources=result,private_orders=0,account_pnl=None))
    for i,v in result.items():
        print(i,[(b['source_errors'],b['venues']['demo']['n'],b['venues']['demo']['metrics']['stress']) for b in v['blocks'].values()],v['native_model_pass'])
if __name__=="__main__":run()
