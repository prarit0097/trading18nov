"""Reconstruct one-offer R6 policies using only information known at selection."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from itertools import groupby
from pathlib import Path
import gzip
import json
import sys

from basket_replay import CASH, SYMBOLS, plan

ROOT=Path(__file__).resolve().parent
PUBLISHED=ROOT/"r6_first_offer_results.json"
EVIDENCE="85bd0c9c824c80bc32a96f6e797de049382e29875ec0fc97a288d448531cba6e"


def preflight(t,sides,history,products):
    prior={}
    for symbol in SYMBOLS:
        bar=history[symbol].get(t-60)
        if bar is None or not bar[5]:
            return "inactive_prior"
        prior[symbol]=[dict(close=bar[4],volume=bar[5])]
    return "eligible" if plan(prior,sides,t,products,CASH,D(0)) else "planning_veto"


def summarize(events):
    known=[e for e in events if e["status"]=="settled"]
    unknown=sum(e["status"]=="unknown_exit" for e in events)
    denom=len(known)+unknown
    wins=sum(e["net"]>0 for e in known)
    net=sum((D(str(e["net"])) for e in known),D(0))
    return dict(offers=len(events),statuses=dict(Counter(e["status"] for e in events)),
                known_wins=wins,admitted=denom,known_net=float(net) if known else None,
                win_fraction_bounds=[wins/denom,(wins+unknown)/denom] if denom else None,
                unknown_mean_to_break_even=float(-net/unknown) if known and unknown else None)


def eligible_picks(records):
    return dict(first_public=records[:1],
                first_preflight=[r for r in records if r["preflight"]=="eligible"][:1],
                first_london=[r for r in records if r["session"]=="london"][:1],
                first_newyork=[r for r in records if r["session"]=="newyork"][:1])


def study():
    raw=(ROOT/"r6_clock_history_inputs.json.gz").read_bytes()
    assert sha256(raw).hexdigest()==EVIDENCE
    evidence=json.loads(gzip.decompress(raw))
    archive=(ROOT/"r6_clock_history_results.json").read_text(encoding="utf8").encode()
    original=json.loads(archive)
    assert original["inputs_sha256"]==EVIDENCE
    history={}
    for day,source in evidence["dates"].items():
        history[day]={s:{row[0]:row for row in source["minute"].get(s,[])} for s in SYMBOLS}
    signals=sorted(original["signals"],key=lambda r:r["t"])
    assert len({r["t"] for r in signals})==len(signals)
    inputs=[]
    by_t={}
    for r in signals:
        t=r["t"]
        check=preflight(t,r["sides"],history[r["day"]],evidence["products"])
        # No outcome field enters eligible_picks.
        inputs.append(dict(t=t,day=r["day"],session=r["session"],preflight=check))
        outcome=r["standalone"]
        assert (check=="eligible") == (outcome["status"] not in ("inactive_prior","planning_veto"))
        by_t[t]=dict(status=outcome["status"],net=outcome["models"]["candidate"]["net"] if outcome["status"]=="settled" else None)
    by_day={day:list(rows) for day,rows in groupby(inputs,key=lambda r:r["day"])}
    selected={day:eligible_picks(by_day.get(day,[])) for day in sorted(original["dates"])}
    def outcomes(rows):
        return [dict(row,**by_t[row["t"]]) for row in rows]
    summary={}
    for name in eligible_picks([]):
        picks=outcomes([x for value in selected.values() for x in value[name]])
        summary[name]=dict(dates=len(selected),unselected_dates=len(selected)-len(picks),
                           picked=picks,metrics=summarize(picks),one_across_all_dates=picks[:1])
    return dict(inputs_sha256=EVIDENCE,source_results_sha256=sha256(archive).hexdigest(),
                all_original=summarize(outcomes(inputs)),policies=summary,orders=0)


if __name__=="__main__":
    result=study()
    if "--write" in sys.argv:
        PUBLISHED.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    assert result==json.loads(PUBLISHED.read_bytes())
    for k,p in result["policies"].items():
        print(k,p["metrics"],p["one_across_all_dates"])
