"""Select first times on the full calendar, then independently join observed outcomes."""
from collections import Counter
from datetime import date,timedelta
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
import gzip
import json
from pathlib import Path

from basket_replay import SYMBOLS,plan
from btc_print_check_replay import match

ROOT=Path(__file__).resolve().parent


def summary(times,signals,stored):
    rows=[signals[t]["standalone"] for t in times]
    labels=Counter(x["status"] for x in rows)
    measured=[r["models"]["candidate"]["net"] for r in rows if r["status"]=="settled"]
    n=len(measured)+labels["unknown_exit"];win=sum(x>0 for x in measured)
    assert stored["statuses"]==labels and stored["admitted"]==n and stored["offers"]==len(times) and stored["known_wins"]==win
    match(stored["known_net"],sum(measured) if measured else None)
    bounds=stored["win_fraction_bounds"]
    if n:
        for actual,expected in zip(bounds,(F(win,n),F(win+labels["unknown_exit"],n))):match(actual,float(expected))
    else:assert bounds is None
    match(stored["unknown_mean_to_break_even"],-sum(measured)/labels["unknown_exit"] if measured and labels["unknown_exit"] else None)


def main():
    source=ROOT/"r6_clock_history_inputs.json.gz";saved=ROOT/"r6_clock_history_results.json"
    docs=json.loads(gzip.decompress(source.read_bytes()));old=json.loads(saved.read_bytes());result=json.loads((ROOT/"r6_first_offer_results.json").read_bytes())
    assert result["source_results_sha256"]==sha256(saved.read_text(encoding="utf8").encode()).hexdigest()
    assert result["inputs_sha256"]==sha256(source.read_bytes()).hexdigest() and result["orders"]==0
    dates=[str(date(2026,11,19)+timedelta(days=n)) for n in range(14)]
    signals={r["t"]:r for r in old["signals"]};firsts={k:[] for k in result["policies"]}
    no_signal=[];seen=set()
    for day in dates:
        possible={k:[] for k in firsts}
        day_tape={s:{row[0]:row for row in docs["dates"][day]["minute"].get(s,[])} for s in SYMBOLS}
        for session,qs in old["dates"][day].items():
            for q in qs["clocks"]:
                if q["state"]!="signal":continue
                t=q["t"];assert signals[t]["sides"]==q["side"] and signals[t]["session"]==session and t not in seen
                seen.add(t);possible["first_"+session].append(t);possible["first_public"].append(t)
                cut={s:day_tape[s].get(t-60) for s in SYMBOLS}
                if any(not bar or bar[5]<=0 for bar in cut.values()):continue
                pre={s:[dict(close=r[4],volume=r[5])] for s,r in cut.items()}
                if plan(pre,q["side"],t,docs["products"],D("136.80"),D(0)):possible["first_preflight"].append(t)
        if not possible["first_public"]:no_signal.append(day)
        for k,opts in possible.items():
            if opts:firsts[k].append(min(opts))
    assert seen==set(signals) and len(seen)==62 and len(no_signal)==2
    summary(seen,signals,result["all_original"])
    for k,ts in firsts.items():
        p=result["policies"][k];selection=p["picked"]
        assert 14==p["dates"] and p["unselected_dates"]==14-len(ts)
        assert ts==[r["t"] for r in selection] and [r["t"] for r in p["one_across_all_dates"]]==ts[:1]
        for r in selection:
            s=signals[r["t"]];obs=s["standalone"]
            assert s["day"]==r["day"] and s["session"]==r["session"] and obs["status"]==r["status"]
            match(r["net"],obs["models"]["candidate"]["net"] if obs["status"]=="settled" else None)
        summary(ts,signals,p["metrics"])
    print("Four earliest-offer policies verified across 14 dates. No public signal dates:",", ".join(no_signal))
    for k,p in result["policies"].items():print(k,p["metrics"])


if __name__=="__main__":main()
