"""Frozen volume benchmark and independent remaining-edge gate."""
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

ROOT=Path(__file__).resolve().parent
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
PROTOCOL="6e7d829b2056ff72ff264ecd07b3cbbfacf1d913eddb9cd2ebad63a52171154b"


def sealed():
    assert sha256((ROOT/"account_edge_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==PROTOCOL


def remaining(anchors,prices,side,units):
    gross=sum((anchors[s]-prices[s])*side[s]*units[s]/2 for s in COINS)
    hurdle=sum(prices[s]*units[s]*D(".00178") for s in COINS)
    return gross>hurdle,dict(half_gap=float(gross),cost=float(hurdle))


def signal(series,t,units):
    anchors={};prices={};sides={};counts={}
    for s in COINS:
        data=[series[s].get(k) for k in range(t-1860,t-60,60)]
        active=[(D(str(v["close"])),D(str(v["volume"]))) for v in data if v is not None and v["volume"]>0]
        if not active or data[-1] is None or data[-1]["volume"]<=0:return "last_inactive",None,None
        counts[s]=len(active)
        mass=sum(v for _,v in active)
        if mass<3:return "insufficient_mass",None,None
        count=D(0)
        for anchor,v in sorted(active):
            count+=v
            if 2*count>=mass:break
        anchors[s]=anchor;prices[s]=active[-1][0];direction=anchor-prices[s]
        if not direction and len(active)>1:direction=anchor-active[-2][0]
        if not direction:return "equal_reference",None,None
        sides[s]=1 if direction>0 else -1
    ok,stats=remaining(anchors,prices,sides,units)
    info=dict(anchors={s:str(p) for s,p in anchors.items()},last_close={s:str(p) for s,p in prices.items()},
              projected=stats,active_minutes=counts,feature_last=t-120)
    return ("signal",sides,info) if ok else ("projected_below_cost",None,info)
