"""Reconcile frozen forward signal with the shared public book receipts."""
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json

from account_edge_forward import FOLDER,ROOT,SLOT
from account_edge_signal import COINS,PROTOCOL,remaining,sealed,signal
from basket_replay import CASH,FEE,DRAG,PRODUCTS,reserve
from crosslead_v2_forward import DIRECTORY


def inspect():
    sealed()
    reg=json.loads((ROOT/"account_edge_registration.json").read_bytes())
    assert reg["protocol"]==PROTOCOL and reg["slot"]==SLOT and reg["created"]<SLOT-40
    for name,digest in reg["files"].items():
        assert sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==digest
    raw=(FOLDER/"prediction.json").read_bytes();data=json.loads(raw)
    evidence={"prediction":raw.decode()};sources=data["receipts"]
    assert all(SLOT-60<=v["request"]<=v["receipt"]<=data["completed"]<SLOT for v in sources.values())
    assert all(all(SLOT-1860<=row[0]<SLOT-60 for row in v["rows"]) for v in sources.values())
    products=json.loads(PRODUCTS.read_bytes())["products"];units={s:3*D(products[s]["contract_value"]) for s in COINS}
    series={s:{row[0]:dict(close=row[4],volume=row[5]) for row in v["rows"]} for s,v in sources.items()}
    status,sides,features=signal(series,SLOT,units)
    assert status==data["reason"] and sides==data["sides"] and features==data["features"]
    report=dict(t=SLOT,completed=data["completed"],decision=status,sides=sides,features=features,public_endpoint=None,
                account_net=None,orders=0,book={})
    q={}
    for k,when in (("entry",SLOT),("deadline",SLOT+600)):
        path=DIRECTORY/f"{SLOT}-{k}.json"
        if not path.exists():report["book"][k]=None;continue
        packet=path.read_bytes();evidence[k]=packet.decode()
        subset=json.loads(packet)
        assert subset["t"]==SLOT and subset["phase"]==k
        good=False
        if subset.get("books"):
            books=subset["books"];assert set(books)==set(COINS)
            good=all("error" not in b and when<=b["received_at"]<=subset["asof"]<=when+3
                     and 0<=subset["asof"]-b["exchange_at"]<=3 and b["exchange_at"]<=b["received_at"]
                     and 0<b["bid"]<b["ask"] and min(b["bid_contracts"],b["ask_contracts"])>=3 for b in books.values())
            assert good==subset["four_fresh_deep"]
            if good:q[k]=books
        report["book"][k]=dict(state=subset["status"],four_fresh_deep=good,sha256=sha256(packet).hexdigest())
    if sides and "entry" in q:
        prices={s:D(str(q["entry"][s]["ask" if sides[s]>0 else "bid"])) for s in COINS}
        eligible,reprice=remaining({s:D(p) for s,p in features["anchors"].items()},prices,sides,units)
        orders=[dict(symbol=s,quantity=str(units[s]),leverage=5) for s in COINS]
        margin=reserve(orders,prices,sides,products,CASH,D(0))
        report.update(repriced=eligible,edge=reprice,modeled_reserve=margin)
        if eligible and margin and "deadline" in q:
            gross=cost=D(0)
            for s in COINS:
                out=D(str(q["deadline"][s]["bid" if sides[s]>0 else "ask"]))
                gross+=sides[s]*(out-prices[s])*units[s]
                cost+=(out+prices[s])*units[s]*(FEE+DRAG)
            report["public_endpoint"]=dict(net=float(gross-cost),stress=float(gross-D("1.5")*cost),
                                           basis="conditional ten-minute quote endpoints; no bracket or account execution")
    buf=gzip.compress(json.dumps(evidence,sort_keys=True,separators=(",",":")).encode(),mtime=0)
    (ROOT/"account_edge_forward_evidence.json.gz").write_bytes(buf)
    report["sha256"]=sha256(buf).hexdigest()
    (ROOT/"account_edge_forward_results.json").write_text(json.dumps(report,sort_keys=True,separators=(",",":"))+"\n",encoding="utf8")
    print(report)


if __name__=="__main__":inspect()
