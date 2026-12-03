"""Separate observed forecasts, ungated controls and their later ten-minute modeled outcomes."""
from census_forecast_inputs import *
from decimal import Decimal as D
from collections import Counter
from openlot_802_transfer import evaluate

FIT=HERE/"census_forecast_fit.json.gz"
HISTFILE=HERE/"census_forecast_holdout.json.gz"
PROTOCOL=h((HERE/"census_forecast_protocol.md").read_bytes().replace(b"\r\n",b"\n"))
def terms():
    fixed=read(HERE/"openlot_802_market.json.gz")["products"]
    return fixed
def classify(clocks,ref,products,w):
    for x in clocks:
        if x["missing"]:x["status"]="unverified_source";continue
        if not x["sign"]:x["status"]="no_consensus";continue
        if w is None:x["status"]="insufficient_development_days";continue
        t=x["t"];anchors={s:ref.get(s,{}).get(t-600) for s in NAMES}
        if any(not q or q["volume"]<=0 for q in anchors.values()):x["status"]="missing_prior_active_price";continue
        scores={};sides={};px={}
        for s in NAMES:
            eps=D(str(w[s]))*x["sign"];mid=D(str(anchors[s]["close"]));units=3*D(str(products[s]["contract_value"]))
            gross=units*mid*abs(eps);cost=units*mid*(2+eps)*D(".001335")
            scores[s]=gross-cost;sides[s]=(eps>0)-(eps<0);px[s]=float(mid)
        selected=sorted(NAMES,key=lambda s:(-scores[s],s))[:4]
        room=sum(scores[s] for s in selected)
        x.update(status="selected" if room>0 and all(sides[s] for s in selected) else "forecast_cost_veto",
                 sides={s:sides[s] for s in selected},scores={s:float(z) for s,z in scores.items()},room=float(room),reference_closes=px)
    return clocks
def forecast(end,book,times):
    begin=time.time();fit=read(FIT);assert fit["protocol"]==PROTOCOL
    c,source_receipts=plansource(end,times)
    ref,rr=panel([j for s in NAMES for j in sliced("production",s,"5m",min(times)-600,max(times)-300)])
    rows=classify(c,{s:ref["production","5m",s] for s in NAMES},terms()["production"],fit["weights"])
    done=time.time();return dict(protocol=PROTOCOL,book=book,fit_sha256=h(FIT.read_bytes()),begin=begin,finished=done,
      supplied_through=end,returned_before_slot=(done<min(times)),clocks=rows,source_receipts=source_receipts,price_receipts=rr)
def performance(v,meta,maps,events):
    models={m:evaluate(events,meta,maps,v,m) for m in ("candidate","reversed","all_long")}
    return models
def final(window):
    times=[r["t"] for r in window["clocks"]];assert time.time()>=max(times)+660
    events=[row for row in window["clocks"] if "sides" in row]
    selected=[row for row in events if row["status"]=="selected"]
    docs=[];maps=defaultdict(dict)
    if events:
        a,b=min(row["t"] for row in events)-60,max(row["t"] for row in events)+660
        names=sorted({s for row in events for s in row["sides"]})
        maps,docs=panel([j for v in BASE for s in names for sym in (s,"MARK:"+s) for j in sliced(v,sym,"1m",a,b)])
    products=terms()
    results={};prices={}
    for venue in BASE:
        results[venue]={mode:performance(venue,products[venue],maps,arr) for mode,arr in (("candidate",selected),("hurdle_removed",events))}
        prices[venue]={}
        for e in events:
            t=e["t"]
            for s in e["sides"]:
                for sym in (s,"MARK:"+s):
                    p=prices[venue].setdefault(sym,{})
                    for u in range(t-60,t+601,60):
                        q=maps[venue,"1m",sym].get(u)
                        if q:p[str(u)]=[q[k] for k in ("open","high","low","close","volume")]
    return dict(protocol=PROTOCOL,window=window,counts=Counter(row["status"] for row in window["clocks"]),
                pricing_receipts=docs,prices=prices,venues=results,account_orders=0,actual_account_pnl=None)
def historical():
    times=[t for t in range(DAY,HIST,300) if t%3600 in (300,1200,2100)]
    window=forecast(max(times)-300,"retrospective",times)
    result=final(window);save(HISTFILE,result);print("Historical",result["counts"])
def future(t,mode):
    assert t in FUTURE;now=time.time();p=HERE/f"census_forecast_{t}_witness.json.gz";z=HERE/f"census_forecast_{t}_result.json.gz"
    if mode=="witness":
        if now<t-300 or now>=t or p.exists():raise ValueError("Outside fresh source window or receipt already exists")
        doc=forecast(t-300,"prospective", [t])
        assert doc["begin"]>=t-300
        save(p,doc)
        saved=time.time();save(R/f"witness-saved-{t}.json",dict(t=t,saved=saved,digest=h(p.read_bytes())))
        from census_forecast_pack import clock
        clock(str(t),doc)
        print(t,doc["clocks"][0]["status"],"before entry",saved<t)
    else:
        assert now>=t+660
        if not p.exists():
            doc=forecast(t-300,"post-clock reconstruction; no on-time witness",[t])
            from census_forecast_pack import clock
            clock(str(t),doc)
        else:doc=read(p)
        receipt=R/f"witness-saved-{t}.json"
        res=final(doc);attest=read(receipt) if receipt.exists() else None
        res["attended_before_entry"]=bool(attest and p.exists() and attest["digest"]==h(p.read_bytes()) and doc["finished"]<=attest["saved"]<t)
        res["saved_source"]=attest;save(z,res);print(t,res["counts"],res["attended_before_entry"])
if __name__=="__main__":
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument("mode",choices=["historical","witness","outcome"]);ap.add_argument("slot",nargs="?",type=int)
    q=ap.parse_args()
    if q.mode=="historical":historical()
    else:future(q.slot,q.mode)
