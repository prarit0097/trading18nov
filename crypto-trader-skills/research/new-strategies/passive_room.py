"""After-cost room at two hypothetical passive quotes; no fill assumption enters a count."""
from collections import Counter,defaultdict
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

from basket_replay import PRODUCTS
from depth_replenishment import SYMBOLS, UNITS
from executable_ceiling import HOLD,US,grid
from executable_heartbeat import PUBLIC,REF,load_native,uninterrupted
from quote_path import EVIDENCE,prices

ROOT=Path(__file__).resolve().parent
CAPTURE=ROOT/"passive_room_inputs.json.gz"
RESULT=ROOT/"passive_room_results.json"
RATE=D(".000336")


def observations():
    baseline=json.loads(REF.read_bytes())
    tape,_,cover,manifest,_=load_native(PUBLIC,baseline)
    periods=defaultdict(list)
    for clock in grid(tape,US):
        if clock%(3600*US)==0 or clock//(3600*US)!=(clock+HOLD)//(3600*US) or not uninterrupted(cover,clock):
            continue
        row=tape.at(clock)
        periods["dec02_strict"].append([clock//US,row])
    for ck,slots in json.loads(gzip.decompress(EVIDENCE.read_bytes()))["clocks"].items():
        for i,bucket in enumerate(slots):
            for strict,label in ((True,"dec03_strict"),(False,"dec03_relative")):
                periods[label].append([int(ck)//1000+i,prices(bucket,strict)])
    return {"sources":{"dec02":manifest,"dec03":sha256(EVIDENCE.read_bytes()).hexdigest()},"groups":periods}


def score(quotes,ticks,improve):
    width=cost=D(0)
    for s,pair in quotes.items():
        bid,ask=map(D,pair)
        if bid%ticks[s] or ask%ticks[s] or ask<=bid:return None
        if improve:
            bid+=ticks[s];ask-=ticks[s]
        if ask-bid<ticks[s]:return None
        width+=UNITS[s]*(ask-bid)
        cost+=RATE*UNITS[s]*(ask+bid)
    return dict(gross=width,net=width-cost,stress=width-D("1.5")*cost)


def evaluate(data):
    products=json.loads(PRODUCTS.read_bytes())["products"]
    ticks={s:D(str(products[s]["tick_size"])) for s in SYMBOLS}
    out={}
    for label,obs in data["groups"].items():
        result=dict(scheduled=len(obs),four_books=sum(v is not None for _,v in obs))
        for kind,improve in (("improved",True),("at_touch",False)):
            valid=[(t,score(q,ticks,improve)) for t,q in obs if q is not None]
            valid=[(t,r) for t,r in valid if r is not None]
            wins=[t for t,r in valid if r["net"]>0];distinct=[]
            for t in sorted(wins):
                if not distinct or t-distinct[-1]>=600:distinct.append(t)
            result[kind]=dict(priceable=len(valid),positive_seconds=len(wins),
                positive_stress=sum(r["stress"]>0 for _,r in valid),max_disjoint=len(distinct),
                **{f"best_{k}":str(max(r[k] for _,r in valid)) if valid else None for k in ("gross","net","stress")})
        out[label]=result
    return out


if __name__=="__main__":
    import sys
    if "--write" in sys.argv:
        data=observations()
        CAPTURE.write_bytes(gzip.compress(json.dumps(data,separators=(",",":"),default=str).encode(),mtime=0))
    buf=CAPTURE.read_bytes();out=dict(source_sha256=sha256(buf).hexdigest(),groups=evaluate(json.loads(gzip.decompress(buf))),
                                    actual_fills=None,account_net=None,orders=0)
    if "--write" in sys.argv:RESULT.write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
    assert out==json.loads(RESULT.read_bytes())
    print(out["groups"])
