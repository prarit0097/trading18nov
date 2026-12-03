"""Recover every published R6 proposal before inspecting production prices."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from collect import utc
from round6_inputs import BLOCKS,inputs
from round6_rules import SYMBOLS,propose

ROOT=Path(__file__).resolve().parent
REG=ROOT/"positioning_public_registration.json"
FAMILY="large_trader_divergence"


def digest(path):
    return sha256(path.read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def build():
    cache=Path("F:/codex-temp/round6-public")
    delta,features,manifest=inputs(cache)
    assert manifest["delta_sha256"]==sha256((ROOT/"round6-delta.json.gz").read_bytes()).hexdigest()
    past=json.loads((ROOT/"round6-results.json").read_bytes())
    sources=("round6_rules.py","round6-protocol.md","round6-results.json","round6_inputs.py","round6_replay.py",
             "basket_replay.py","replay.py","positioning_public_protocol.md")
    spec=dict(files={f:digest(ROOT/f) for f in sources},original_delta=manifest["delta_sha256"],blocks={})
    for label,a,b in BLOCKS[:2]:
        first,end=utc(a),utc(b)
        original=past["blocks"][label]["rules"][FAMILY]
        settled={r["entry"]:r for r in original["baskets"]}
        index={s:{r["time"]:r for r in delta[label][s]} for s in SYMBOLS}
        events=[]
        for t in range(first,end-600,300):
            if t%3600==0 or t//3600!=(t+600)//3600:continue
            history={s:[index[s].get(u) for u in range(t-7200,t,300)] for s in SYMBOLS}
            inputs_={s:[features[s].get(u) for u in range(t-2400,t-300,300)] for s in SYMBOLS}
            if any(None in series for series in (*history.values(),*inputs_.values())):continue
            if any(h[-1]["volume"]<=0 for h in history.values()):continue
            sides=propose(inputs_,{s:v[-1]["close"] for s,v in history.items()})[FAMILY]
            if sides is None:continue
            old=settled.get(t)
            events.append(dict(t=t,sides=sides,original_settled_net=None if old is None else old["gross"]-old["fee"]-old["drag"]))
        assert len(events)==original["counters"]["signals"] and set(settled)<={r["t"] for r in events}
        spec["blocks"][label]=dict(first=first,end=end,events=events)
    return spec


if __name__=="__main__":
    spec=build()
    if "--freeze" in sys.argv and not REG.exists():
        with REG.open("x",encoding="utf8",newline="\n") as f:f.write(json.dumps(spec,sort_keys=True,separators=(",",":"))+"\n")
    assert spec==json.loads(REG.read_bytes())
    print(digest(REG),{k:len(v["events"]) for k,v in spec["blocks"].items()})
