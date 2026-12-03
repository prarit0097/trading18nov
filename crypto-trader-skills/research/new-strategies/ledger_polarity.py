"""Replay one pre-staged coin inversion per original account basket. Export aggregates only."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

from basket_replay import CASH, DRAG, reserve
from fill_reference_checks import ACCOUNT, BOOK, load_legs, micros

HERE = Path(__file__).resolve().parent
SPEC = "96c50eb7088bbed7ff3cdfdb8c07692da9ed0ea38d1bc06e8892dad139998bd4"
OUTPUT = HERE / "ledger_polarity_results.json"
MODELS = ("same_fill_prices","retained_mark_difference","switched_leg_3bp_each_side")
FIELDS = ("gross","fees","funding","extra_drag","net")


def rank(entries,t):
    scores = {}
    clocks = set()
    for e in entries:
        plan = e["plan"]
        assert e["signal"]==plan["signal"] and plan["contracts"]==3 and plan["side"]=="buy"
        s = e["signal"]
        if s.get("version")!="delta-5m-breakout20-v1":
            return None,"unavailable_signal"
        closed = s["closed_at"]
        if not 0 < t-closed*10**9 <= 300*10**9:
            return None,"stale_or_unclosed"
        clocks.add(closed)
        close,high = Fraction(s["entry"]),Fraction(s["breakout_level"])
        assert min(close,high)>0
        scores[plan["symbol"]] = close/high
    if len(clocks)!=1:
        return None,"asynchronous_bar"
    asc=sorted(scores, key=scores.get)
    if scores[asc[0]]==scores[asc[1]] or scores[asc[-1]]==scores[asc[-2]]:
        return None,"tied_extreme"
    # Independent rank by signed distance from prior high, ignoring sort direction.
    loss={e["plan"]["symbol"]:1-Fraction(e["signal"]["entry"])/Fraction(e["signal"]["breakout_level"]) for e in entries}
    assert (max(loss,key=loss.get),min(loss,key=loss.get))==(asc[0],asc[-1])
    return (asc[0],asc[-1]),"valid"


def outcomes(legs,short,model):
    vals={k:D(0) for k in FIELDS}
    leg_wins=0
    for r in legs:
        v=r["expected"]
        gross, fees, funding = (v[k] for k in ("gross","fees","funding"))
        drag=D(0)
        if r["s"]==short:
            funding=-funding
            if model=="retained_mark_difference":
                gross=gross-2*v["mark_move"]
                assert gross == -v["mark_move"]+v["entry_vs_mark"]+v["exit_vs_mark"]
            else:
                gross=-gross
                if model=="switched_leg_3bp_each_side":
                    drag=DRAG*r["q"]*(r["px0"]+r["px1"])
        net=gross-fees+funding-drag
        if short is None:
            assert net==v["net"]
        for k,x in zip(FIELDS,(gross,fees,funding,drag,net)):
            vals[k]+=x
        leg_wins+=net>0
    return dict(vals,leg_wins=leg_wins,basket_win=int(vals["net"]>0))


def roll(rows):
    out={k: sum((r[k] for r in rows),D(0)) for k in FIELDS}
    return dict(out,baskets=len(rows),legs=4*len(rows),leg_wins=sum(r["leg_wins"] for r in rows),
                basket_wins=sum(r["basket_win"] for r in rows))


def summarize(rows):
    return {m:{label:roll([r["all"][m][r[label]] for r in rows]) for label in ("long","weak","strong")} for m in MODELS}


def randomization(rows):
    strata=defaultdict(list)
    for r in rows:
        strata[(r["half"],r["roster"])].append(r)
    expected=D(0)
    measured=sum((r["all"][MODELS[0]][r["weak"]]["net"] for r in rows),D(0))
    groups=[]
    for rr in strata.values():
        syms=[r["weak"] for r in rr]
        exposure=Counter(syms)
        expected+=sum((sum(r["all"][MODELS[0]][s]["net"]*n for s,n in exposure.items()) for r in rr),D(0))/len(rr)
        groups.append((rr,syms))
    rng=random.Random(20261203)
    extreme=0
    for _ in range(4000):
        total=D(0)
        for rr,syms in groups:
            perm=syms.copy()
            rng.shuffle(perm)
            total+=sum(r["all"][MODELS[0]][s]["net"] for r,s in zip(rr,perm))
        extreme+=abs(total-expected)>=abs(measured-expected)
    return dict(n=len(rows),strata=len(groups),varying_strata=sum(len(set(s))>1 for _,s in groups),
                expected=expected,observed=measured,lift=measured-expected,
                exchangeability_p=(extreme+1)/4001 if rows else None)


def build():
    protocol=(HERE/"ledger_polarity_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert sha256(protocol).hexdigest()==SPEC
    market=json.loads((ACCOUNT/"candidate-input-products.json").read_bytes())
    assert market["environment"]=="india_testnet"
    entries=json.loads((ACCOUNT/"entries.json").read_bytes())
    batches=defaultdict(list)
    for e in entries:
        batches[int(e["batch_id"].split("-")[1])].append(e)
    loaded,receipt=load_legs()
    by_batch=defaultdict(dict)
    for r in loaded:
        by_batch[r["batch"]][r["s"]]=r
    assert len(loaded)==209 and len(by_batch)==65 and set(by_batch)<=set(batches)
    coverage=defaultdict(Counter)
    priced=[]
    max_stagger=D(0)
    first_end=last_end=None
    for i,(t,rows) in enumerate(sorted(batches.items())):
        h="earlier" if i<len(batches)//2 else "later"
        c=coverage[h]
        c["attempts"]+=1
        rows.sort(key=lambda e:e["batch_slot"])
        four=[e["plan"] for e in rows]
        names=tuple(sorted(e["symbol"] for e in four))
        assert len(set(names))==4 and len(four)==4 and {e["batch_slot"] for e in rows}=={1,2,3,4}
        staged={micros(e["entry_observed_at"]) for e in rows}
        assert len(staged)==1 and max(staged)*1000>t
        ledger=by_batch[t]
        assert set(ledger)=={e["plan"]["symbol"] for e in rows if e["state"]=="filled"}
        assert all(next(iter(staged))<r["begin"]<r["end"] for r in ledger.values())
        c[f"filled_{len(ledger)}"]+=1
        ranks,why=rank(rows,t)
        c["signal_"+why]+=1
        if not ranks:continue
        all_reserves={}
        prices={e["symbol"]:D(e["limit"]) for e in four}
        for inv in (None,*names):
            sides={s: -1 if s==inv else 1 for s in names}
            all_reserves[inv]=reserve(four,prices,sides,market["products"],CASH,D(0))
        passes=all(v is not None for v in all_reserves.values())
        c["all_reserves_pass" if passes else "reserve_veto"]+=1
        if len(ledger)!=4:continue
        c["ranked_fully_filled"]+=1
        legs=list(ledger.values())
        first_end=min([r["begin"] for r in legs]+([first_end] if first_end else []))
        last_end=max([r["end"] for r in legs]+([last_end] if last_end else []))
        max_stagger=max(max_stagger,D(max(r["begin"] for r in legs)-min(r["begin"] for r in legs))/10**6)
        payoff={m:{s:outcomes(legs,s,m) for s in (None,*names)} for m in MODELS}
        # Independent whole basket difference vs actual equals minus twice the chosen long's gross plus funding.
        for s in names:
            delta=payoff[MODELS[0]][s]["net"]-payoff[MODELS[0]][None]["net"]
            raw=ledger[s]["expected"]
            assert delta==-2*(raw["gross"]+raw["funding"])
        priced.append(dict(half=h,roster=names,weak=ranks[0],strong=ranks[1],long=None,
                           passed=passes,all=payoff))
    report={}
    for typ,rr in [("all_complete",priced),("common_reserve",[r for r in priced if r["passed"]])]:
        report[typ]={}
        for which in ("all","earlier","later"):
            rset=[r for r in rr if which=="all" or r["half"]==which]
            coins={}
            for r in rset:
                s=r["weak"]
                o=coins.setdefault(s,dict(weak_inversions=0,change_vs_long=D(0)))
                o["weak_inversions"]+=1
                o["change_vs_long"]+=r["all"][MODELS[0]][s]["net"]-r["all"][MODELS[0]][None]["net"]
            report[typ][which]=dict(policies=summarize(rset),exposure_matched=randomization(rset),weak_by_coin=coins)
    return dict(protocol=SPEC,workbook_sha256=sha256(BOOK.read_bytes()).hexdigest(),
                verified_original_legs=receipt["verified_legs"],intents=len(entries),filled_baskets=65,
                coverage=coverage,full_baskets_max_first_to_last_entry_seconds=max_stagger,results=report,
                actual_short_fills=0,attainable_short_pnl=None)


if __name__=="__main__":
    result=json.loads(json.dumps(build(),default=str))
    if "--write" in sys.argv:
        OUTPUT.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n",encoding="utf8")
    else:
        assert result==json.loads(OUTPUT.read_bytes())
    print(json.dumps(result["coverage"],sort_keys=True))
    for group in result["results"]:
        for half,q in result["results"][group].items():
            print(group,half,[(k,v["basket_wins"],v["baskets"],v["net"]) for k,v in q["policies"]["same_fill_prices"].items()],q["exposure_matched"])

