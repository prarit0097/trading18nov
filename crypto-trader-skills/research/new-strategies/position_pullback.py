"""Price a preregistered pullback at original positioning proposals only."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

from positioning_vol import ROOT,public,source
from round6_inputs import inputs as historical_inputs
from round6_rules import SYMBOLS,UNITS
from trend_room import standalone

FEATURES=ROOT/"position_pullback_features.json.gz"
RESULT=ROOT/"position_pullback_results.json.gz"
FEE=D(".00059")
DRAG=D(".00030")


def archive(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def encode(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def quotes(t,series):
    times=[t-n*60 for n in (40,20,10)]
    return {s:[series[s][u]["close"] for u in times] for s in SYMBOLS} if all(
        u in series[s] for s in SYMBOLS for u in times) else None


def capture(reg):
    _,features,manifest=historical_inputs(Path("F:/codex-temp/round6-public"))
    assert manifest["delta_sha256"]==reg["original_delta"]
    early={k:[dict(t=e["t"],sides=e["sides"],closes=quotes(e["t"],features)) for e in v["events"]]
           for k,v in reg["blocks"].items()}
    late=archive(ROOT/"r6_clock_history_inputs.json.gz")
    src=json.loads((ROOT/"r6_clock_history_results.json").read_bytes())
    newer={day:{s:{b["time"]:b for b in vv} for s,vv in obs["binance"].items()} for day,obs in late["dates"].items()}
    early["november"]=[dict(t=e["t"],sides=e["sides"],closes=quotes(e["t"],newer[e["day"]])) for e in src["signals"]]
    payload=dict(blocks=early,early_manifest=manifest["binance"],
                 recent_pack=sha256((ROOT/"r6_clock_history_inputs.json.gz").read_bytes()).hexdigest(),
                 protocol=public.digest(ROOT/"position_pullback_protocol.md"))
    if not FEATURES.exists():
        FEATURES.write_bytes(gzip.compress(encode(payload),mtime=0))
    assert archive(FEATURES)==payload


def decision(row):
    if row["closes"] is None:
        return dict(state="unknown")
    early=late=cost=D(0)
    for s in SYMBOLS:
        p,q,r=map(lambda v:D(str(v)),row["closes"][s])
        unit=D(str(UNITS[s]))
        sign=row["sides"][s]
        early+=unit*sign*(q-p)
        late+=unit*sign*(r-q)
        cost+=unit*(q+r)*(FEE+DRAG)
    return dict(state="selected" if early>0 and late < -cost else "rejected",
                first_usd=str(early),last_usd=str(late),last_cost=str(cost))


def compact(event):
    status=event["status"]
    if status!="settled":
        return dict(status=status)
    if "model" in event:
        v=event["model"]
        return dict(status=status,**{k:v[k] for k in ("gross","fee","drag","net","stress")})
    v=event["outcome"]
    gross,fee,drag=[D(str(v[k])) for k in ("gross","fee","drag")]
    return dict(status=status,gross=float(gross),fee=float(fee),drag=float(drag),
                net=float(gross-fee-drag),stress=float(gross-D("1.5")*(fee+drag)))


def summary(rows):
    known=[r for r in rows if r["status"]=="settled"]
    return dict(statuses=Counter(r["status"] for r in rows),priced=len(known),
                wins=sum(r["net"]>0 for r in known),**{k:sum(r[k] for r in known) if known else None
                for k in ("gross","fee","drag","net","stress")})


def run():
    reg,products,_,_,venues=source()
    if "--capture" in sys.argv:
        capture(reg)
    f=archive(FEATURES)
    assert f["protocol"]==public.digest(ROOT/"position_pullback_protocol.md")
    later_path=ROOT/"r6_session_transport_results.json.gz"
    later=archive(later_path)
    late_registry=json.loads((ROOT/"r6_clock_history_results.json").read_bytes())["signals"]
    original_ids={k:[(e["t"],e["sides"]) for e in v["events"]] for k,v in reg["blocks"].items()}
    original_ids["november"]=[(e["t"],e["sides"]) for e in late_registry]
    prod_terms,_=public.inputs(reg)
    terms=dict(demo=products,production={s:dict(products[s],tick_size=prod_terms[s]["tick_size"]) for s in SYMBOLS})
    result=dict(features_sha256=sha256(FEATURES.read_bytes()).hexdigest(),
                november_transport_sha256=sha256(later_path.read_bytes()).hexdigest(),blocks={},orders=0)
    for label,events in f["blocks"].items():
        assert [(e["t"],e["sides"]) for e in events]==original_ids[label]
        rows=[dict(t=e["t"],sides=e["sides"],**decision(e)) for e in events]
        b=dict(rows=rows,counts=Counter(r["state"] for r in rows),venues={})
        for venue in terms:
            models={}
            for name in ("candidate","long","reverse"):
                if label=="november":
                    observations=later["venues"][venue]["policies"][name]["standalone"]
                else:
                    mode=dict(candidate="candidate",long="all_long",reverse="reversed")[name]
                    observations=standalone(reg["blocks"][label],venues[venue][label],terms[venue],mode)["events"]
                assert len(observations)==len(rows)
                models[name]=list(map(compact,observations))
            cohorts={}
            for state in ("selected","rejected","unknown"):
                group=[i for i,r in enumerate(rows) if r["state"]==state]
                means={m:summary([obs[i] for i in group]) for m,obs in models.items()}
                matched={}
                for m in ("long","reverse"):
                    ids=[i for i in group if models["candidate"][i]["status"]==models[m][i]["status"]=="settled"]
                    matched[m]=dict(n=len(ids),candidate=summary([models["candidate"][i] for i in ids])["net"],
                                    reference=summary([models[m][i] for i in ids])["net"])
                cohorts[state]=dict(dates=sorted({datetime.fromtimestamp(rows[i]["t"],timezone.utc).date().isoformat() for i in group}),
                                    long_legs=sum(v>0 for i in group for v in rows[i]["sides"].values()),
                                    short_legs=sum(v<0 for i in group for v in rows[i]["sides"].values()),models=means,paired=matched)
            b["venues"][venue]=dict(cohorts=cohorts,observations=models)
        result["blocks"][label]=b
    if "--write" in sys.argv and not RESULT.exists():
        RESULT.write_bytes(gzip.compress(encode(result),mtime=0))
    assert result==archive(RESULT)
    for label,b in result["blocks"].items():
        print(label,b["counts"],[(v,c["cohorts"]["selected"]["models"]["candidate"]) for v,c in b["venues"].items()])


if __name__=="__main__":
    run()
