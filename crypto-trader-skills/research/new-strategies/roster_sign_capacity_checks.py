"""Independent signed-cap, reserve and endpoint audit for the five-market capacity census."""
from decimal import Decimal as D,ROUND_FLOOR,ROUND_CEILING
from itertools import combinations,product
from argparse import ArgumentParser
from roster_books import FIVE,ROOT,read
from roster_books_checks import verify_budget
from lead_roster_socket import F,T
from roster_sign_capacity import calculations


def allowed(direction,snapshots,spec):
    tick=D(spec["tick_size"])
    caps=[]
    for data in snapshots:
        symbol=spec["symbol"]
        snap=data["books"][symbol]
        marks=data["marks"][symbol]
        if snap["reasons"] or not marks or not snap["books"]:return None
        bounds=[]
        for q in snap["books"]:
            bid,ask=D(q["bid"]),D(q["ask"])
            if bid<=0 or bid>=ask or ask-bid>bid*D(".003") or ask%tick or bid%tick:return None
            px=ask*D("1.0003") if direction==1 else bid*D(".9997")
            bounds.append((px/tick).to_integral_value(rounding=ROUND_FLOOR if direction==1 else ROUND_CEILING)*tick)
        caps.append(bounds)
    if any((a-b)*direction>0 for a in caps[1] for b in caps[0]):return None
    limit=(min if direction==1 else max)(caps[0]+caps[1])
    def rounded(factor,mode):
        return (limit*factor/tick).to_integral_value(rounding=mode)*tick
    bracket=sorted([rounded(1-direction*D(".01"),ROUND_FLOOR if direction==1 else ROUND_CEILING),
                    rounded(1+direction*D(".02"),ROUND_CEILING if direction==1 else ROUND_FLOOR)])
    for data in snapshots:
        if any(not bracket[0]<D(r["price"])<bracket[1] for r in data["marks"][symbol]):return None
        if any((direction==1 and D(q["ask"])>limit) or (direction==-1 and D(q["bid"])<limit)
               for q in data["books"][symbol]["books"]):return None
    return limit


def audit(snapshots,specs,out):
    found=set()
    for opt in out["options"]:
        dirs=opt["sides"];roster=sorted(dirs);key=tuple(sorted(dirs.items()))
        assert key not in found;found.add(key)
        caps={s:allowed(dirs[s],snapshots,{**specs[s],"symbol":s}) for s in roster}
        if any(x is None for x in caps.values()):
            assert opt["state"]=="entry_gate_failed"
        else:
            account=verify_budget(roster,dirs,{s:[x] for s,x in caps.items()},specs)
            assert (account is not None)==(opt["state"]=="compatible")
            if account is not None:
                assert all(abs(account[k]-opt["reserve"][k])<1e-7 for k in account)
    assert found=={tuple(zip(r,d)) for r in combinations(sorted(FIVE),4) for d in product((-1,1),repeat=4)}


def fixture():
    p=read(F/"products.json")["products"]
    mids=dict(zip(("BTCUSD","ETHUSD","SOLUSD","XRPUSD","DOGEUSD"),map(D,("62000","1500","65","1",".065"))))
    ph={"books":{},"marks":{}}
    for s,m in mids.items():
        tick=D(p[s]["tick_size"])
        ph["books"][s]=dict(books=[dict(bid=str(m),ask=str(m+tick))],reasons=[])
        ph["marks"][s]=[dict(price=str(m))]
    for flag in ("normal","wide","missing","bracket"):
        if flag=="wide":ph["books"]["BTCUSD"]["books"][0]["ask"]="62500"
        if flag=="missing":ph["books"]["ETHUSD"]["reasons"]=["clock_unverified"]
        if flag=="bracket":ph["marks"]["DOGEUSD"]=[dict(price="1000")]
        actual=calculations(ph,ph,p);audit([ph,ph],p,actual)
        n=sum(r["state"]=="compatible" for r in actual["options"])
        if flag=="normal":assert n>16
        if flag=="wide":assert n==16
        if flag in ("missing","bracket"):assert n==0


if __name__=="__main__":
    cli=ArgumentParser();cli.add_argument("--slot",type=int,choices=T)
    t=cli.parse_args().slot
    if t:
        audit([read(F/f"phase-{u}.json") for u in (t-10,t)],read(F/"products.json")["products"],
              read(F/f"capacity-entry-{t}.json"))
        print("All 80 entry configurations independently checked",t)
    else:
        fixture();print("Four fixtures including cost, widened spread, missing and bracket gates passed.")
