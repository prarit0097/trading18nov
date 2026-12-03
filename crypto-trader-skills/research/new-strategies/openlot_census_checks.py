"""Independent fixed-horizon chronology, turnover and multiple-testing audit."""
from collections import Counter,defaultdict
from decimal import Decimal
from hashlib import sha256
from math import isclose,comb
from pathlib import Path
import gzip,json

ROOT=Path(__file__).resolve().parent
def read(n):return json.loads(gzip.decompress((ROOT/n).read_bytes()))
def near(a,b):assert isclose(float(a),float(b),abs_tol=1e-7,rel_tol=1e-9),(a,b)
def run():
    d=read("openlot_census_results.json.gz");p=read("openlot_census_prices.json.gz");src=read("openlot_census_entries.json.gz")["entries"]
    assert d["protocol_sha256"]==sha256((ROOT/"openlot_census_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    old=read("openlot_results.json.gz")["configs"]
    expected=defaultdict(set)
    for r in old:
        if r["adverse_both_positive"] and sum(x["unsettled"] for x in r["windows"]):
            expected[str(r["id"])].update(["ETHUSD","BTCUSD"] if r["market"]=="BTC + ETH" else [r["market"]])
    assert len(expected)==15 and expected.keys()==d["sources"].keys()
    blocks={"nov12_18":(1794441600,1795046400),"nov28_dec02":(1795824000,1796256000)}
    from datetime import datetime,timezone
    for k,(a,b) in blocks.items():
        assert datetime.fromtimestamp(a,timezone.utc).day in (12,28) and datetime.fromtimestamp(b,timezone.utc).day in (19,3)
    actual=Counter();portfolio=defaultdict(lambda:defaultdict(float));venue_unique=defaultdict(set)
    for s in src:
        i=str(s["id"]);q=d["sources"][i];assert set(q["assets"])==expected[i]
        for k,(first,end) in blocks.items():
            observations=defaultdict(set)
            by=[g for g in s["results"] if g["period"]==k and g["s"] in expected[i]]
            assert len(by)==len(expected[i]) and all("error" not in g for g in by)
            for g in by:
                assert len(g["entries"])==g["closes"]+g["unsettled"]
                for ms,side in g["entries"]:
                    ts=ms//1000;clock=ts+(q["minutes"]+1)*60
                    if ts<first or clock+600>=end or (clock+600)//3600!=clock//3600:continue
                    observations[clock,g["s"].replace("USDT","USD")].add(side)
            frozen=q["blocks"][k];allrows=frozen["events"]
            verify={(t,symbol):list(sides)[0] for (t,symbol),sides in observations.items() if len(sides)==1}
            assert verify=={(x["t"],x["s"]):x["side"] for x in allrows}
            actual["opportunities"]+=len(verify)
            for venue,model in frozen["venues"].items():
                local=Counter()
                for e,res in zip(allrows,model["rows"],strict=True):
                    symbol=e["s"];t=e["t"];tape=p["prices"][venue][symbol];m=p["products"][venue][symbol]
                    en=tape.get(str(t));ex=tape.get(str(t+600))
                    status="entry_volume_or_price_missing" if en is None or en[1]<3 else "deadline_volume_or_price_missing" if ex is None or ex[1]<3 else "priced"
                    assert status==res["status"];local[status]+=1
                    if status!="priced":continue
                    entry,exit,qty=map(Decimal,(str(en[0]),str(ex[0]),str(m["contract_value"])))
                    qty*=3;g=qty*e["side"]*(exit-entry);turn=(entry+exit)*qty
                    fee=turn*Decimal(".00059");drag=turn*Decimal(".00030")
                    # Independent candidate and reverse risk check using original tick and padding.
                    tick=Decimal(m["tick_size"]);unit=Decimal(1);fee_cap=max(Decimal(".001"),Decimal(m["taker_commission_rate"])*Decimal("1.18")+Decimal(".0001"))
                    for side in (-1,1):
                        from decimal import ROUND_FLOOR,ROUND_CEILING
                        stop=((entry*(1-side*Decimal(".01")))/tick).to_integral_value(rounding=ROUND_FLOOR if side>0 else ROUND_CEILING)*tick
                        tar=((entry*(1+side*Decimal(".02")))/tick).to_integral_value(rounding=ROUND_CEILING if side>0 else ROUND_FLOOR)*tick
                        turnover=(entry+max(stop,tar))*qty
                        assert abs(stop-entry)*qty+turnover*(fee_cap+Decimal(".00030"))+Decimal(".5")<=10
                        assert entry*qty/5+turnover*fee_cap<=Decimal("136.80")*Decimal(".8")
                    for field,val in (("gross",g),("fee",fee),("drag",drag),("net",g-fee-drag),("stress",g-Decimal("1.5")*(fee+drag)),
                                       ("reverse_net",-g-fee-drag),("reverse_stress",-g-Decimal("1.5")*(fee+drag))):near(res[field],val)
                    portfolio[venue,i][t//86400]+=2*float(g);venue_unique[venue].add((t,symbol))
                    actual[venue]+=1
                assert dict(local)==model["counts"]
    for venue in ("demo","production"):
        raw=[]
        for i in expected:
            pops=[x for x in portfolio[venue,i].values() if abs(x)>1e-10];n=len(pops);k=sum(v>0 for v in pops)
            vals=[1 for _ in range(n)]
            prob=sum(comb(n,j) for j in range(k,n+1))/2**len(vals)
            near(prob,d["sources"][i]["sign_test"][venue]["p"]);raw.append((prob,i))
        ordered=sorted(raw)
        for j,(v,i) in enumerate(ordered):
            adjusted=min(1,max((len(raw)-k)*ordered[k][0] for k in range(j+1)))
            near(adjusted,d["sources"][i]["sign_test"][venue]["holm"])
    print(dict(actual),{v:len(x) for v,x in venue_unique.items()},"15 source and Holm checks")
if __name__=="__main__":run()
