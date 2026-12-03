"""Capture two public band predictions using a complete minute embargo."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import time
import sys

from basket_replay import SYMBOLS,PRODUCTS
from crosslead_v2_capture import fetch
from crosslead_v2_forward import SLOTS, wait, seal
from family_transfer import RAW, ROOT, PROTOCOL, check_freeze, candle_maps, halves, decision

FOLDER=RAW/"blind"


def live(t):
    path=FOLDER/f"{t}.json"
    if path.exists():return
    wait(t-40)
    if time.time()>=t:
        seal(path,dict(t=t,status="missed_prefetch"));return
    def sample(s):
        request=time.time()
        key, rows=fetch(("MARK:"+s,t-8*3600,t-60))
        return key,dict(request=request,receipt=time.time(),rows=rows)
    try:
        with ThreadPoolExecutor(max_workers=4) as pool: evidence=dict(pool.map(sample,SYMBOLS))
        tapes=candle_maps({k:v["rows"] for k,v in evidence.items()})
        status,ds,features=decision(tapes,halves(tapes),json.loads(PRODUCTS.read_bytes())["products"],t)
        done=time.time()
        if done>=t or any(not t-60<=v["request"]<=v["receipt"]<=done for v in evidence.values()):
            status="late_prefetch";ds=None
        seal(path,dict(t=t,status=status,sides=ds,features=features,completed=done,source=evidence,orders=0))
    except (OSError,ValueError,KeyError,IndexError,TypeError) as err:
        seal(path,dict(t=t,status="fetch_error",error_class=type(err).__name__))


def run():
    FOLDER.mkdir(exist_ok=True,parents=True);check_freeze()
    seal(FOLDER/"registration.json",dict(created=time.time(),slots=SLOTS,protocol=PROTOCOL,files={
        n:sha256((ROOT/n).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for n in ("family_transfer.py","family_transfer_forward.py")}))
    for t in SLOTS:live(t)


if __name__=="__main__":
    run()
