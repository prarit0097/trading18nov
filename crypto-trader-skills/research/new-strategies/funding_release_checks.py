"""Independent recount of funding directions, timing controls and portfolio cash eligibility."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json

from funding_release import BARS, TAPE, OUT, DATES, SYMBOLS, slots, utc, PRODUCTS
from round7_replay import deserialize, index

def main():
    reports=json.loads(OUT.read_bytes())
    archive=json.loads(gzip.decompress(TAPE.read_bytes()))
    assert reports["delta_reference_sha256"]==sha256(BARS.read_bytes()).hexdigest()
    assert reports["tape_sha256"]==sha256(TAPE.read_bytes()).hexdigest()
    candles=deserialize(BARS)
    products=json.loads(PRODUCTS.read_bytes())["products"]
    units={s:3*D(products[s]["contract_value"]) for s in SYMBOLS}
    for month,start in DATES.items():
        ref=reports["blocks"][month]
        quotes=index(candles[month])
        ranked={}
        for s,receipt in archive[month]["rates"].items():
            body=json.loads(receipt["body"])
            rates={}
            scaled=[]
            for prev,item in zip(body,body[1:]):
                span=(item["fundingTime"]-prev["fundingTime"])/3600000
                h=round(span)
                if not 1<=h<=24 or abs(span-h)>1/60:
                    scaled=[]
                    continue
                value=D(item["fundingRate"])*8/h
                if len(scaled)>=6:
                    ordered=sorted(scaled[-6:])
                    rates[item["fundingTime"]]=value-(ordered[2]+ordered[3])/2
                scaled.append(value)
            ranked[s]=rates
        expected={}
        for t in slots(utc(start)):
            values={}
            for s in SYMBOLS:
                events=[v for k,v in ranked[s].items() if (t-300)*1000<=k<(t-240)*1000]
                if len(events)==1:values[s]=events[0]
            if len(values)!=4:continue
            sorted_values=sorted(values.values())
            if sorted_values[-1]-sorted_values[0]<D(".0001") or sorted_values[1]==sorted_values[2]:continue
            expected[t]={s:(1 if v>=sorted_values[2] else -1) for s,v in values.items()}
        assert len(expected)==ref["counts"]["signal"]==len(ref["signals"])
        floor_min=None
        matches=Counter()
        for row in ref["signals"]:
            t=row["t"]
            assert expected.pop(t)==row["sides"]
            for name,check_time in (("candidate",t),("long",t),("reverse",t),("later",t+3600)):
                observed=row["later"] if name=="later" else row["marks"][name]
                exact=D(0)
                for s in SYMBOLS:
                    a,b=(quotes["MARK:"+s].get(k) for k in (check_time,check_time+600))
                    if not a or not b:
                        assert observed is None
                        break
                    a,b=D(str(a["open"])),D(str(b["open"]))
                    direction=1 if name=="long" else row["sides"][s]*(-1 if name=="reverse" else 1)
                    exact+=units[s]*(direction*(b-a)-(a+b)*D(".00089"))
                else:
                    assert abs(exact-D(str(observed)))<D("0.00000001")
                    matches[name]+=1
            bars={}
            for s in SYMBOLS:
                rec=archive[month]["minutes"][f"{t}/{s}"]
                assert sha256(rec["body"].encode()).hexdigest()==rec["body_sha256"]
                bars[s]=next((x for x in json.loads(rec["body"])["result"] if x["time"]==t-60),None)
            if any(not r or r["volume"]<=0 for r in bars.values()):
                assert row["status"]=="inactive_prior"
            elif row["status"]=="planning_veto":
                floor=sum(units[s]*D(str(bars[s]["close"]))/5 for s in SYMBOLS)
                floor_min=floor if floor_min is None else min(floor_min,floor)
        assert not expected
        print(month, dict(matches),"minimum margin floor on planning vetoes:",floor_min)
if __name__=="__main__":
    main()
