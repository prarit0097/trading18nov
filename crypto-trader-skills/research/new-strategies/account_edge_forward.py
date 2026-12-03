"""Bounded public pre-clock observer for the 03:35 UTC transfer check."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json
import time

from account_edge_signal import ROOT,COINS,PROTOCOL,sealed,signal
from basket_replay import PRODUCTS
from crosslead_v2_capture import fetch
from crosslead_v2_forward import wait,seal

FOLDER=Path("F:/Trade-research-scratch/account_edge")
SLOT=1796268900


def capture():
    sealed();FOLDER.mkdir(exist_ok=True,parents=True)
    reg=FOLDER/"registration.json"
    seal(reg,dict(protocol=PROTOCOL,slot=SLOT,created=time.time(),files={p:sha256((ROOT/p).read_bytes().replace(b"\r\n",b"\n")).hexdigest()
        for p in ("account_edge_signal.py","account_edge_forward.py")}))
    if json.loads(reg.read_bytes())["created"]>=SLOT-40:raise ValueError("Missed registration")
    target=FOLDER/"prediction.json"
    if target.exists():return
    wait(SLOT-40)
    def one(s):
        stamp=time.time();_,rows=fetch((s,SLOT-1860,SLOT-60))
        return s, dict(request=stamp,receipt=time.time(),rows=rows)
    with ThreadPoolExecutor(4) as pool:
        evidence=dict(pool.map(one,COINS))
    px={s:{r[0]:dict(close=r[4],volume=r[5]) for r in v["rows"]} for s,v in evidence.items()}
    products=json.loads(PRODUCTS.read_bytes())["products"];units={s:3*D(products[s]["contract_value"]) for s in COINS}
    why,sides,feat=signal(px,SLOT,units);finished=time.time()
    if finished>=SLOT or any(not SLOT-60<=v["request"]<=v["receipt"]<=finished for v in evidence.values()):
        why,sides="late",None
    seal(target,dict(slot=SLOT,completed=finished,reason=why,sides=sides,features=feat,receipts=evidence,orders=0))


if __name__=="__main__":capture()
