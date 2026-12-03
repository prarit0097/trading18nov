"""Rerun the frozen basket rule at a single alternative research balance."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
import sys
from unittest.mock import patch

import calendar_impulse as original

ROOT=original.ROOT
OUT=ROOT/"calendar_cash_results.json"
PROTOCOL="c975586650ea347de9aa6ff357ce96566a4238e461a72f3e3e69d3328a2360cb"


def summary(saved,alternative):
    assert len(saved["events"])==len(alternative["events"])
    transitions=Counter()
    added=[]
    for old,new in zip(saved["events"],alternative["events"]):
        assert (old["t"],old["direction"])==(new["t"],new["direction"])
        a,b=(r["standalone"]["candidate"] for r in (old,new))
        transitions[a["status"]+" -> "+b["status"]]+=1
        if a["status"]=="settled":
            # Increasing cash cannot alter a previously feasible standalone price path.
            assert b==a or (b["status"]==a["status"] and b["model"]==a["model"])
        if a["status"]!="settled" and b["status"]=="settled":
            added.append(b)
    return dict(offers=len(saved["events"]),
                standard={k:saved[k] for k in ("standalone","account","paired")},
                increased={k:alternative[k] for k in ("standalone","account","paired")},
                status_changes=transitions,newly_priceable=original.totals(added))


def build():
    protocol=(ROOT/"calendar_cash_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert sha256(protocol).hexdigest()==PROTOCOL
    original.freeze()
    raw,prior=original.PACK.read_bytes(),original.RESULT.read_bytes()
    inputs,old=(json.loads(gzip.decompress(buf)) for buf in (raw,prior))
    assert old["input_sha256"]==sha256(raw).hexdigest()
    out={}
    for name,base in old["blocks"].items():
        signals=[(s["t"],s["side"]) for s in base["signals"]]
        out[name]={}
        for venue in ("demo","production"):
            tape=original.tape(inputs["blocks"][name][venue]["series"])
            with patch.object(original,"CASH",D("1000")):
                higher=original.evaluate(signals,tape,inputs["products"][venue])
            out[name][venue]=summary(base[venue],higher)
    return dict(protocol_sha256=PROTOCOL,source_results_sha256=sha256(prior).hexdigest(),
                source_inputs_sha256=sha256(raw).hexdigest(),cash_usd=["136.80","1000"],orders=0,blocks=out)


if __name__=="__main__":
    result=build()
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    assert json.loads(OUT.read_bytes())==result
    for key,b in result["blocks"].items():
        for v,s in b.items():
            r=s["increased"]["standalone"]["candidate"]
            a=s["increased"]["account"]
            print(key,v,r["n"],r["wins"],r["gross"],r["net"],r["stress"],
                  a["terminal_net"],s["status_changes"])
