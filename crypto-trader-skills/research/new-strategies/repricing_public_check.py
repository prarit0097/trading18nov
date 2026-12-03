"""Independent March classification, amount reconstruction and monthly risk state audit."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from math import exp,isclose,log
from statistics import median
import gzip
import json

from basket_replay import CASH,PRODUCTS,plan,reserve
from lag_response_check import exit_net
from repricing_public_capture import COINS,PACK,ROOT
from residual_newdays import DEFAULT
from round7_replay import deserialize,index


def same(a,b):
    assert isclose(float(a),float(b),rel_tol=1e-11,abs_tol=1e-8),(a,b)


def main():
    raw=PACK.read_bytes();data=json.loads(gzip.decompress(raw))
    public=json.loads(gzip.decompress((ROOT/"repricing_public_results.json.gz").read_bytes()))
    src=(ROOT/"repricing_transfer_results.json").read_bytes()
    assert sha256(raw).hexdigest()==public["public_capture_sha256"]
    assert sha256(src).hexdigest()==data["source_sha256"]==public["source_sha256"]
    orig=index(deserialize(DEFAULT)["march"])
    products=json.loads(PRODUCTS.read_bytes())["products"]
    market={s:{} for s in (*COINS,*("MARK:"+s for s in COINS))}
    for rec in data["responses"]:
        assert rec["url"].startswith("https://api.india.delta.exchange/v2/history/candles?")
        for r in rec["rows"]:
            assert r[0] not in market[rec["s"]] and r[0]%60==0
            market[rec["s"]][r[0]]=r
    records=public["primary"]["events"];source=json.loads(src)["events"]
    assert [r["t"] for r in records]==[r["t"] for r in source]
    accounts={m:dict(cash=CASH,loss=defaultdict(D),unresolved=False) for m in ("baseline","literal","fractional")}
    models_checked=Counter()
    for r,old in zip(records,source):
        t=r["t"];d=r["side"];assert d==old["sides"]
        terms={}
        for s in COINS:
            assert orig[s][t-300]["close"]==float(r["source_anchor"][s])
            assert market[s][t-60][4]==float(r["production_anchor"][s])
            basis=[log(orig[s][k]["close"]/orig["MARK:"+s][k]["close"]) for k in range(t-3900,t,300) if orig[s][k]["volume"]>0]
            terms[s]=basis[-1]-median(basis[:-1])
        mean=(terms["BTCUSD"]+terms["ETHUSD"])/2
        quantity={s:3*D(products[s]["contract_value"]) for s in COINS}
        forecasts={s:exp(mean-terms[s]) for s in COINS}
        for s in COINS:
            same(float(r["source_anchor"][s])*forecasts[s],old["target"][s])
        available=all(t in market[s] and market[s][t][5]>=3 for s in COINS)
        prices={s:D(str(market[s][t][1])) for s in COINS} if available else {}
        for mode,anchor in (("literal","source_anchor"),("fractional","production_anchor")):
            if not available: assert r["group"][mode]=="unavailable";continue
            expected=sum(float(quantity[s])*d[s]*(float(r[anchor][s])*forecasts[s]-float(prices[s])) for s in COINS)
            hurdle=sum(float(quantity[s]*v) for s,v in prices.items())*.00267
            same(expected-hurdle,r["excess"][mode]);assert (expected>hurdle)==(r["group"][mode]=="retained")
        nets={}
        for name,sides in (("candidate",d),("long",dict.fromkeys(COINS,1)),("mirror",{s:-v for s,v in d.items()})):
            mark=D(0)
            for s in COINS:
                a,b=[D(str(market["MARK:"+s][k][1])) for k in (t,t+600)]
                mark+=quantity[s]*(sides[s]*(b-a)-(a+b)*D(".00089"))
            same(mark,r["mark"][name])
            if not available: continue
            model=r["models"][name];nets[name]=[]
            for s in COINS:
                expected=exit_net(s,t,sides[s],market,products[s])
                obs=model["legs"][s]
                assert (expected is None)==(obs["status"]!="modeled")
                if expected is None: continue
                for k,val in expected.items():same(val,obs[k])
                nets[name].append(expected["net"]);models_checked["leg"]+=1
            assert (len(nets[name])==4)==(model["net"] is not None)
            if len(nets[name])==4: same(sum(nets[name]),model["net"])
        history={}
        for s in COINS:
            history[s]=[dict(time=k,close=market[s][k+240][4],volume=sum(market[s][i][5] for i in range(k,k+300,60))) for k in range(t-3900,t,300)]
        day=datetime.fromtimestamp(t+19800,timezone.utc).date()
        for name,account in accounts.items():
            if account["unresolved"]: why="suspended_after_unknown"
            else:
                p=plan(history,d,t,products,account["cash"],account["loss"][day])
                if p is None: why="planning_veto"
                elif not available: why="missing_or_small_entry"
                elif not reserve(p[0],prices,d,products,account["cash"],account["loss"][day]): why="reserve_veto"
                elif name!="baseline" and r["group"][name]=="rejected": why="entry_repricing_veto"
                elif len(nets["candidate"])<4: why="unresolved_exit";account["unresolved"]=True
                else:
                    why="modeled"
                    account["cash"]+=sum(nets["candidate"])
                    for s in COINS:
                        leg=r["models"]["candidate"]["legs"][s]
                        date=datetime.fromtimestamp(leg["exit_evidence_clock"]+19800,timezone.utc).date()
                        account["loss"][date]+=max(D(0),-D(str(leg["net"])))
            assert why==r["account"][name]
    assert len(records)==140 and len({r["t"]//86400 for r in records})==14
    for name,account in accounts.items():
        total=public["primary"]["accounts"][name]["full_account_net"]
        assert (total is None)==account["unresolved"]
        if total is not None: same(account["cash"]-CASH,total)
    for label in ("retained","rejected","entry_unavailable"):
        selected=[r for r in records if r["original_group"]==label and r["models"] and r["models"]["candidate"]["net"] is not None]
        m=public["original_testnet_label_diagnostic"][label]["public"]
        assert (m["wins"],m["priced"])==(sum(r["models"]["candidate"]["net"]>0 for r in selected),len(selected))
        same(m["net"],sum(r["models"]["candidate"]["net"] for r in selected))
    print("Verified original forecasts on 140 clocks, 280 public veto decisions, 420 account decisions, 420 matched mark endpoints and",models_checked["leg"],"public model leg results.")


if __name__=="__main__": main()
