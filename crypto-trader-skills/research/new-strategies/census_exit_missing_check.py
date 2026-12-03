"""Retrospective sensitivity on the prior census: two observed endpoints, no imputation."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path
import gzip
import json
import sys

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "census_exit_missing_results.json.gz"
VENUES = ("demo","production")


def amount(q):
    return str(Decimal(q.numerator)/Decimal(q.denominator))


def study():
    original=json.loads((ROOT/"census_exit_room_results.json").read_bytes())
    hashes={}
    def read(name,k):
        src=(ROOT/name).read_bytes()
        hashes[name]=sha256(src).hexdigest()
        assert hashes[name]==original["sha256"][k]
        return json.loads(gzip.decompress(src))
    census=read("openlot_census_results.json.gz","census")
    market=read("openlot_census_prices.json.gz","prices")
    opportunities={}
    for source in census["sources"].values():
        for period,b in source["blocks"].items():
            for e,d,p in zip(b["events"],b["venues"]["demo"]["rows"],b["venues"]["production"]["rows"],strict=True):
                key=(period,e["s"],e["t"],e["side"])
                admitted=d["status"]==p["status"]=="priced"
                assert opportunities.setdefault(key,admitted)==admitted
    counts=Counter();totals=defaultdict(Counter);missing=[];dates=defaultdict(set);possible_only=[]
    for (period,s,t,side),admitted in sorted(opportunities.items()):
        if not admitted:continue
        day=datetime.fromtimestamp(t,timezone.utc).date().isoformat()
        paths={};volumes={}
        for v in VENUES:
            assert (t+600)//3600==t//3600
            vals=market["prices"][v][s];qty=3*Q(str(market["products"][v][s]["contract_value"]))
            entry=vals[str(t)];assert entry[1]>=3 and entry[0]>0
            a=Q(str(entry[0]));out={};volumes[v]={}
            for m in range(1,11):
                bar=vals.get(str(t+60*m))
                volumes[v][m]=bar[1] if bar is not None else None
                if bar is None or bar[1]<3 or bar[0]<=0:continue
                b=Q(str(bar[0]));g=side*qty*(b-a);n=qty*(a+b)
                fee=n*Q(59,100000);drag=n*Q(3,10000)
                out[m]=(g,fee,drag,g-fee-drag,g-Q(3,2)*(fee+drag))
            paths[v]=out
        common=set(paths["demo"])&set(paths["production"])
        assert 10 in common
        complete=len(common)==10
        band="complete" if complete else "incomplete"
        counts[band]+=1
        if 5 in common:
            for label in ("all_endpoint_matched",band):
                dates[label].add(day)
                for v,values in paths.items():
                    for minute in (5,10):
                        group=totals[label,v,minute];g,f,d,n,stress=values[minute]
                        group.update(count=1,wins=int(n>0),stress_wins=int(stress>0))
                        for name,val in (("gross",g),("fee",f),("drag",d),("net",n),("stress",stress)):
                            group[name]+=val
            if not complete:
                missing.append(dict(period=period,symbol=s,t=t,side=side,shared_valid_minutes=sorted(common),
                                    outcomes={v:{str(m):[amount(z) for z in p[m]] for m in (5,10)}
                                              for v,p in paths.items()}))
        if complete:continue
        observed=any(all(paths[v][m][4]>0 for v in VENUES) for m in common if m<10)
        deadline_fails=any(paths[v][10][4]<=0 for v in VENUES)
        conceivable=[m for m in range(1,10) if all(m not in p or p[m][4]>0 for p in paths.values())]
        counts["earlier_joint_stressed_winner_observed"]+=observed
        counts["deadline_failure_and_observed_earlier_winner"]+=observed and deadline_fails
        if conceivable and not observed:
            possible_only.append(dict(period=period,symbol=s,t=t,side=side,deadline_fails=deadline_fails,
                                      theoretical_minutes=conceivable,
                                      unavailable=[dict(venue=v,minute=m,volume=volumes[v][m]) for m in conceivable
                                                   for v in VENUES if m not in paths[v]]))
    assert counts["complete"]==sum(x["coverage"]["complete_both"] for x in original["groups"])
    assert counts["complete"]+counts["incomplete"]==sum(x["coverage"]["matched_deadline"] for x in original["groups"])
    return dict(source_hashes=hashes,original_result_sha256=sha256((ROOT/"census_exit_room_results.json").read_bytes()).hexdigest(),
                distinct_offers=len(opportunities),coverage=dict(counts),observed_dates={k:sorted(v) for k,v in dates.items()},
                dollar_fields=["gross","fees","execution_allowance","net","stress_net"],
                additional_endpoint_pairs=missing,unpriced_optimistic_only=possible_only,
                per_venue=[dict(subset=label,venue=v,hold_minutes=m,
                                metrics={k:val if type(val) is int else amount(val) for k,val in group.items()})
                           for (label,v,m),group in sorted(totals.items())],orders=0,account_pnl=None)


if __name__=="__main__":
    raw=json.dumps(study(),sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if "--write" in sys.argv and not OUT.exists():
        with OUT.open("xb") as f:f.write(gzip.compress(raw,mtime=0))
    assert gzip.decompress(OUT.read_bytes())==raw
    print("Original source hashes and partial fixed-exit results reproduced.")
