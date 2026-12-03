"""Apply the frozen transaction benchmark to verified displayed entry and exit quotes."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import json

from account_edge_replay import alternatives,units_of
from account_edge_signal import COINS,ROOT,PROTOCOL,remaining,sealed,signal
from basket_replay import CASH,DRAG,FEE,PRODUCTS,levels,plan,reserve
from family_transfer import merged
from family_transfer_books import ARCHIVE,RUNS,quotes
from liquidation_joint import index_delta,rows


def native():
    sealed()
    source=(ROOT/"family_transfer_books.json").read_bytes()
    original=json.loads(source);series=merged("books");products=json.loads(PRODUCTS.read_bytes())["products"]
    units=units_of(products);counts=Counter(); holdings={};result=[]
    def quote(name,t):
        if name not in holdings:
            folder=ARCHIVE/dict((v,k) for k,v in RUNS)[name]/name
            meta=json.loads((folder/"status.json").read_bytes())
            assert original["sources"][name]["hashes"]=={c["file"]:c["sha256"] for c in meta["chunks"]}
            holdings[name]=index_delta(rows(folder,meta,meta["chunks"]))
        return quotes(holdings[name],t)
    for v in original["events"]:
        t=v["t"]
        if t%3600 not in (300,1200,2100):continue
        counts["clocks"]+=1
        why,ds,info=signal(series,t,units);counts[why]+=1
        r=dict(t=t,signal=why,features=info,sides=ds,entry=v["entry_books"],deadline=v["deadline_books"])
        result.append(r)
        complete={key:all(x["reason"] is None for x in r[key].values()) for key in ("entry","deadline")}
        for key,available in complete.items():counts["full_"+key]+=available
        counts["full_pair"]+=all(complete.values())
        if not ds:continue
        if not complete["entry"]:r["gate"]="entry_book_failure";continue
        history={s:[series[s].get(t-60)] for s in COINS}
        if any(not prior[0] or prior[0]["volume"]<=0 for prior in history.values()):
            r["gate"]="inactive_planning_minute";continue
        placement=plan(history,ds,t,products,CASH,D(0))
        if placement is None:r["gate"]="planning_veto";continue
        px={s:D(str(r["entry"][s]["ask" if ds[s]>0 else "bid"])) for s in COINS}
        if not reserve(placement[0],px,ds,products,CASH,D(0)):r["gate"]="opening_reserve_veto";continue
        ok,reprice=remaining({s:D(x) for s,x in info["anchors"].items()},px,ds,units)
        r["available_edge"]=reprice
        if not ok:r["gate"]="entry_price_erased_edge";continue
        r["gate"]="admitted"
        legs={}
        for s in COINS:
            side=ds[s];stop,target=levels(px[s],D(products[s]["tick_size"]),side)
            when=t+600;kind="deadline"
            for u in range(t,t+600,60):
                mark=series["MARK:"+s].get(u)
                if mark is None:kind="missing_mark";break
                adverse=D(str(mark["low" if side>0 else "high"]));favorable=D(str(mark["high" if side>0 else "low"]))
                if side*(adverse-stop)<=0:when,kind=u+60,"stop";break
                if side*(favorable-target)>=0:when,kind=u+60,"target";break
            if kind=="missing_mark":
                legs[s]=dict(status=kind);continue
            book=r["deadline"][s] if when==t+600 else quote(v["run"],when)[s]
            if book["reason"]:
                legs[s]=dict(status=book["reason"]);continue
            out=D(str(book["bid" if side>0 else "ask"]))
            if kind=="target":out=min(out,target) if side>0 else max(out,target)
            gross=side*(out-px[s])*units[s];cost=(px[s]+out)*units[s]*(FEE+DRAG)
            legs[s]=dict(status=kind,entry=float(px[s]),exit=float(out),t=when,net=float(gross-cost),stress=float(gross-D("1.5")*cost))
        r["legs"]=legs
        if all("net" in x for x in legs.values()):
            r["net"]=sum(x["net"] for x in legs.values());counts["priced"]+=1
    return dict(protocol=PROTOCOL,archive_sha256=sha256(source).hexdigest(),counts=counts,events=result,orders=0)


if __name__=="__main__":
    result=native()
    (ROOT/"account_edge_books.json").write_text(json.dumps(result,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    print(result["counts"]);print([(r["t"],r.get("gate")) for r in result["events"] if r["sides"]])
