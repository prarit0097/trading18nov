"""Original price, risk, quota and cohort binding for the isolated frontier execution study."""
from decimal import Decimal as D
from hashlib import sha256
from math import isfinite
from pathlib import Path
import json
import time

from account_preflight import HOLDS
from frontier_ioc_evidence import SLOT,STUDY,REG_SHA,insist
from ioc_live_study import RegisteredIOC
from ioc_pilot import price_cap
from pilot_lifecycle import SYMBOLS,signed
import pilot_supervisor as common

PRIVATE=common.PRIVATE / STUDY.removeprefix("delta-demo-")


def cohort(account):
    insist(account.startswith("delta-demo-") and len(account)>len("delta-demo-"),"Invalid demo account")
    bind=dict(study=STUDY,registration=REG_SHA,account=account,environment="india_testnet",slot=SLOT)
    key=sha256(json.dumps(bind,sort_keys=True,separators=(",",":")).encode()).hexdigest()[:18]
    return bind,f"fmioc-v1-{SLOT}-{key}"


def quota_and_holds(now):
    insist(all(p.is_file() for p in HOLDS) and not any((p/"ENTRY_HOLD").exists() for p in (common.DIRECTORY,common.IOC_DIRECTORY,PRIVATE)),"Global, older or study hold")
    raw=json.loads((PRIVATE/"lead-attendance.json").read_bytes())
    insist(raw["study"]==STUDY and raw["slot"]==SLOT and raw["registration"]==REG_SHA and
           0<=now-raw["checked_at"]<=60 and now<SLOT+60,"Latest attended quota or study scope unavailable")
    doc=raw["usage"];bucket=(doc.get("rateLimitsByLimitId") or {}).get("codex") or doc.get("rateLimits") or {}
    windows=[v for v in (bucket.get("primary"),bucket.get("secondary")) if v and v["windowDurationMins"] in (300,10080)]
    insist(doc["ordinaryUsageAllowed"] is True and windows and
           all(isfinite(v["usedPercent"]) and 0<=v["usedPercent"]<85 for v in windows),"Quota reserve reached or cannot be verified")
    return True


def original_view(now):
    from frontier_ioc_capture import inspect,initial_observation
    from frontier_ioc_evidence import evidence,native_terms
    insist(SLOT+35<now<SLOT+60,"Outside original enrollment minute")
    proof=inspect();v=proof.get("view",{})
    insist(proof.get("study")==REG_SHA and v.get("status")=="public_review_only" and
           v["public_budget_pass"] and v["capped_budget_pass"] and D(v["capped_stress_room_usd"])>0,
           "No fully witnessed original price-and-risk pass")
    run,rec,rows=initial_observation()
    # Use the last whole UTC second whose complete prefix is demonstrably on hand.
    from mark_frontier_forward import split
    from mark_frontier_checks import Oracle
    base,marks=split(rows,run);oracle=Oracle(base,marks)
    candidate=int(now)
    clockbound=oracle.clock(candidate)[1]
    insist(clockbound is not None,"No causal clock for current market")
    # Convert trusted callback on the host clock to its earliest possible true UTC.
    current=min(candidate,int((rows[-1]["received_ms"]+clockbound[0])/1000))
    if (rows[-1]["received_ms"]+clockbound[0])<=current*1000:current-=1
    insist(proof["attempt"]<=current and 0<=now-current<=3,"Fresh native confirmation unavailable")
    row,native,_,meta=evidence(rows,run,current)
    _,attempted,_,_=evidence(rows,run,proof["attempt"])
    _,original,_,_=evidence(rows,run,proof["first"])
    insist(row["code"]==v["recheck"]["code"] and row["room"] is not None and D(row["room"])>0,"Current native signal or costs changed")
    caps,why,room=native_terms(original,native,row["code"],meta)
    insist(not why and room>0,"Fresh native cap, bracket, spread or cost veto")
    immutable=sha256((proof["decision_sha"]+proof["attempt_sha"]+REG_SHA).encode()).hexdigest()
    return dict(digest=immutable,slot=SLOT,code=row["code"],caps=v["terms"],current=caps,markets=native,
                product_specs={s:{k:meta[s][k] for k in ("id","tick_size","contract_value")} for s in SYMBOLS},
                marketable_at={s:[(q["bid"],q["ask"]) for snap in (original,attempted,native) for q in snap[s]["books"]] for s in SYMBOLS},
                bracket_marks={s:[m["price"] for snap in (original,attempted,native) for m in snap[s]["marks"]] for s in SYMBOLS},
                fresh_epoch=current,phase_time=proof["attempt"],
                host_deadline=float(min(SLOT+60,current+3)-clockbound[1]/1000))


def bounded_quotes(signal,view,now,fixed=None,pending=None):
    insist(view["environment"]=="india_testnet" and view["complete"] is True and
           view["daily_postings_linked"] is True and not view["foreign_activity"] and
           0<=now-view["asof"]<=3 and 0<=now-signal["fresh_epoch"]<=3 and
           signal["phase_time"]<=now<min(SLOT+60,signal["host_deadline"]),"Stale public/private/account evidence")
    insist(len(signal["code"])==len(SYMBOLS) and set(signal["code"])<={"S","L"},"Missing signed basket")
    quotes={};terms={};cost_reserve=D(0)
    for s,letter in zip(SYMBOLS,signal["code"]):
        direction=1 if letter=="L" else -1;side="buy" if direction==1 else "sell"
        m=view["markets"][s];orig=signal["caps"][s];ongoing=signal["current"][s]
        insist(orig["side"]==ongoing["side"]==side,"Conflicting market sides")
        current=price_cap(direction,m["bid"],m["ask"],m["tick"])
        ceilings=list(map(D,(orig["cap"],ongoing["cap"],current)))
        limit=min(ceilings) if direction>0 else max(ceilings)
        if fixed is not None:
            locked=D(fixed[s]["limit"])
            insist(direction*(locked-limit)<=0,"Fixed order would chase beyond a fresh price cap")
            limit=locked
        pairs=signal["marketable_at"][s]
        insist(pairs and all(D(str(ask))<=limit if direction>0 else D(str(bid))>=limit for bid,ask in pairs),
               "Final cap cannot execute across feasible native quotes")
        quote=dict(symbol=s,side=side,limit=str(limit),contracts=3,scheduled_slot=SLOT,asof=int(view["asof"]))
        term=RegisteredIOC.terms(quote,m,now)
        low,high=sorted((D(term["stop"]),D(term["target"])))
        spec=signal["product_specs"][s]
        insist(type(spec["id"]) is int and spec["id"]==m["product_id"] and
               D(str(spec["tick_size"]))==D(str(m["tick"])) and
               D(str(spec["contract_value"]))==D(str(m["contract_value"])),"Native/private product mismatch")
        marks=signal["bracket_marks"][s]
        insist(marks and all(low<D(str(mark))<high for mark in marks),"Native mark crosses private bracket")
        insist(min(D(str(m["bid_size"])),D(str(m["ask_size"])))>=3,"Thin two-sided private book")
        # Tighter limit cannot turn the cost estimate into a loss. Independently
        # evaluate the full bound at the actual latest private bid/ask and mark.
        bid,ask,mark=map(D,(m["bid"],m["ask"],m["mark"]))
        dist=mark-(ask+bid)/2
        insist(direction*dist>0,"Fresh private mark direction differs")
        terminal=mark-direction*(ask-bid)/2
        cost_reserve+=3*D(str(m["contract_value"]))*(direction*(terminal-limit)-D(".001335")*(terminal+limit))
        terms[s]=term;quotes[s]=quote
    insist(len({v["product_id"] for v in terms.values()})==4 and cost_reserve>0,"Duplicate product or private stress hurdle veto")
    cash,loss=D(str(view["available"])),D(str(view["daily_loss"]))
    risk=sum(D(t["risk"]) for t in terms.values())
    margin=sum(D(terms[s]["margin"]) for s in (SYMBOLS if pending is None else pending))
    insist(cash>0 and loss>=0 and risk+loss<=30 and margin<=cash*D(".8"),"Actual combined margin or daily risk veto")
    return quotes,terms
