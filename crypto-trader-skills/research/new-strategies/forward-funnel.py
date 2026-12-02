"""Audit sealed-in-time public Delta R3 and R5 decisions, using read-only SQLite."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

import basket_rules
import passive_quotes
import passive_replay

SYMS=tuple(basket_rules.SYMBOLS)
VENUE="https://cdn-ind.testnet.deltaex.org/v2"
PUBLIC=Path("F:/Trade-research-scratch/triad-forward")
SUCCESSOR=int(datetime(2026,12,2,20,40,tzinfo=timezone.utc).timestamp())


def stamp(t):
    return datetime.fromtimestamp(t,timezone.utc).isoformat()


def require(ok):
    if not ok:raise ValueError("Public receipt disagrees with its declared clock, source, or frozen rule")


def source_hash(path):
    return sha256(Path(path).read_bytes().replace(b"\r\n",b"\n")).hexdigest()


def load(root,asof):
    retained={};sources={};duplicate=Counter()
    for path,study in [(p,"R3") for p in sorted((root/"round3").glob("passive-forward-v*.sqlite"))]+[
            (p,"R5") for p in sorted(root.glob("basket-*/basket-forward.sqlite"))]:
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            db.execute("BEGIN")
            ident=json.loads(db.execute("SELECT identity FROM metadata").fetchone()[0])
            require(ident.get("venue",ident.get("endpoint"))==VENUE)
            if study=="R3":
                require(ident["hashes"]["passive_quotes"]==source_hash(passive_quotes.__file__) and
                        ident["hashes"]["passive_replay"]==source_hash(passive_replay.__file__))
            else:require(ident["rule"]==source_hash(basket_rules.__file__))
            rows={};placed={}
            for t,b in db.execute("SELECT slot,payload FROM observations WHERE slot<=? ORDER BY slot",(int(asof),)):
                r=json.loads(b)
                when=r["seen_at"] if study=="R3" else r["observed_at"]
                if when<=asof:
                    require(r["slot"]==t and t%300==0 and when>=t)
                    rows[t]=(r,b)
            if study=="R3":
                for t,b in db.execute("SELECT slot,payload FROM placements WHERE slot<=? ORDER BY slot",(int(asof),)):
                    p=json.loads(b)
                    if p.get("seen_at",float("inf"))<=asof:placed[t]=(p,b)
            dig=sha256();key=path.relative_to(root).as_posix()
            for t,(d,raw) in rows.items():
                p,pr=placed.get(t,(None,""));dig.update(f"{t}/{raw}/{pr}\n".encode())
                sample=(key,d,p)
                if (study,t) in retained:
                    duplicate[study]+=1
                    old=retained[study,t]
                    # A revised version may collect the same clock with a different
                    # policy. Reject conflicting duplicate inputs instead of hindsight selection.
                    require(old[1:]==sample[1:])
                else:retained[study,t]=sample
            sources[key]=dict(identity=ident,decisions=len(rows),placement_receipts=len(placed),
                              receipt_sha256=dig.hexdigest())
    return retained,sources,dict(duplicate)


def analyze_r3(t,d,p):
    bars=d["five_minute_bars"]
    expected=list(range(t-7200,t,300))
    clean={s:[v["time"] for v in bars.get(s,[])]==expected for s in SYMS}
    ready={s:clean[s] and clean[passive_replay.PAIRS[s]] and d["fresh"] for s in SYMS}
    missing=[s for s in SYMS if not clean[s]]
    terms={}
    for name in passive_quotes.NAMES:
        saved=d["proposals"][name]
        for s in SYMS:
            signal=passive_quotes.quotes(bars[s],bars[passive_replay.PAIRS[s]])[name] if ready[s] else None
            previous=saved.get(s)
            require(bool(signal)==bool(previous))
            if signal:require(tuple(signal)==(previous["side"],previous["raw"]))
        four=set(saved)==set(SYMS)
        qualified=four and all(x["price_and_risk_eligible"] for x in saved.values()) and sum(x["estimated_risk"] for x in saved.values())<=30
        decision=qualified and all(x["passive_on_decision_book"] for x in saved.values())
        require(decision==(name in d["four_price_and_book_candidates"]))
        placement=(name in p["four_resting_quotes"]) if p is not None else None
        terms[name]=dict(raw_legs=len(saved),raw_four=four,price_risk_funding_four=qualified,
            price_risk_eligible_legs=sum(r["price_and_risk_eligible"] for r in saved.values()),
            stale_eligible_decision_legs=sum(r["price_and_risk_eligible"] and not r["decision_book_fresh"]
                                             for r in saved.values()),
            decision_fresh_and_resting_four=decision,placement_four=placement,
            both_stages=placement and decision if placement is not None else None)
    return dict(slot=stamp(t),on_time=d["fresh"],funding=d["funding_clear"],missing_history_symbols=missing,
                complete_timely=all(ready.values()),placement_observed=bool(p and p["status"]=="observed"),
                seconds_to_decision=round(d["seen_at"]-t,3),rules=terms)


def analyze_r5(t,d):
    history={s:d["bars"].get(s,[]) for s in SYMS}
    marks={s:d["bars"].get("MARK:"+s,[]) for s in SYMS}
    expected=list(range(t-7200,t,300))
    complete=all([r["time"] for r in a]==expected for a in [*history.values(),*marks.values()])
    on_time=d["status"]!="late"
    eligible=bool(complete and on_time and basket_rules._arrays(history,marks))
    proposals=basket_rules.propose(history,marks) if complete and on_time else None
    require(proposals==d["candidates"])
    observed=d["observed_at"]
    own_fresh={s for s,b in d["books"].items() if t<=b["received_at"]<=observed and
        0<=observed-b["exchange_at"]<=3 and 0<=observed-b["received_at"]<=3 and b["bid"]<b["ask"]}
    require(own_fresh==set(d["fresh_book_symbols"]))
    inactive=[s for s in SYMS if complete and history[s][-1]["volume"]==0]
    wide=[s for s in SYMS if complete and abs(history[s][-1]["close"]/marks[s][-1]["close"]-1)>.01]
    return dict(slot=stamp(t),on_time=on_time,funding=d["funding_clear"],complete_history=complete,
                signal_evaluable=eligible,latest_zero_volume_symbols=inactive,over_one_pct_basis=wide,
                fresh_book_count=len(own_fresh),future_clock_symbols=[s for s,b in d["books"].items()
                    if b["exchange_at"]>b["received_at"]],seconds_to_decision=round(observed-t,3),
                rules={k:dict(raw_four=bool(proposals and proposals[k]),status=d["checks"].get(k,{}).get("status"))
                       for k in basket_rules.NAMES})


def summary(rows,study):
    if not rows:return {"decision_clocks":0}
    result=dict(decision_clocks=len(rows),on_time=sum(r["on_time"] for r in rows),funding_clear=sum(r["funding"] for r in rows),
                any_rule_raw_four=sum(any(a["raw_four"] for a in r["rules"].values()) for r in rows),
                raw_four_rule_clocks=sum(sum(a["raw_four"] for a in r["rules"].values()) for r in rows))
    if study=="R3":
        result.update(complete_timely=sum(r["complete_timely"] for r in rows),
            fully_evaluable_funding_clear=sum(r["complete_timely"] and r["funding"] for r in rows),
            placement_observed=sum(r["placement_observed"] for r in rows),
            missing_history_by_symbol=dict(Counter(s for r in rows for s in r["missing_history_symbols"])),
            any_both_stages=sum(any(a["both_stages"] for a in r["rules"].values()) for r in rows))
        result["by_rule"]={name:{k:sum((r["rules"][name][k] or 0) for r in rows)
                                 for k in rows[0]["rules"][name]} for name in passive_quotes.NAMES}
    else:
        result.update(complete_history=sum(r["complete_history"] for r in rows),
            signal_evaluable=sum(r["signal_evaluable"] for r in rows),
            evaluable_funding_clear=sum(r["signal_evaluable"] and r["funding"] for r in rows),
            fresh_all_four=sum(r["fresh_book_count"]==4 for r in rows),
            funding_and_four_fresh=sum(r["funding"] and r["fresh_book_count"]==4 for r in rows),
            stale_book_veto_of_actual_signal=sum(r["fresh_book_count"]<4 and
                any(a["raw_four"] for a in r["rules"].values()) for r in rows),
            inactive_by_symbol=dict(Counter(s for r in rows for s in r["latest_zero_volume_symbols"])))
    return result


def audit(root,asof):
    records,sources,duplicates=load(root,asof)
    out={};series=defaultdict(list);clocks=defaultdict(set)
    for (study,t),(file,d,p) in sorted(records.items()):
        r=analyze_r3(t,d,p) if study=="R3" else analyze_r5(t,d)
        r["source"]=file;r["successor"]=t>=SUCCESSOR
        series[study].append(r);clocks[study].add(t)
    for study,rows in series.items():
        out[study]=dict(all=summary(rows,study),original=summary([r for r in rows if not r["successor"]],study),
                        successor=summary([r for r in rows if r["successor"]],study),clocks=rows)
    return dict(asof_utc=stamp(asof),successor_first_slot=stamp(SUCCESSOR),sources=sources,
                exact_duplicate_clocks=duplicates,union_decision_clocks=len(clocks["R3"]|clocks["R5"]),
                coincident_decision_clocks=len(clocks["R3"]&clocks["R5"]),studies=out,
                inference="Adjacent decisions share 24 bars and one market session. No independent rate or expected waiting time estimated.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,default=PUBLIC)
    p.add_argument("--asof",type=str,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args();dt=datetime.fromisoformat(a.asof);require(dt.utcoffset() is not None)
    a.out.write_text(json.dumps(audit(a.root,dt.timestamp()),indent=2,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
