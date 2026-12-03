"""Check realized candle paths, signed fees and unavailable four-altcoin outcomes."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import gzip
import json
import sys

from btc_print_check_replay import leg, match
from lending_alt import COINS, COST_FIELDS, DOGE, MARKET, META, OUT, REGISTRY, digest, load


def check(originals):
    result=load(OUT);control=load(REGISTRY)
    assert result["orders"]==0 and all(result["inputs"][p.name]==digest(p) for p in (DOGE,MARKET,META,REGISTRY))
    metadata=load(META)["products"]
    for venue in ("production","demo"):
        tape=defaultdict(dict)
        for name,root in ((DOGE,"lending-alt"),(MARKET,"event-lending-market")):
            pages=load(name)["venues"][venue]
            for page in pages:
                url=page["url"];query=parse_qs(urlparse(url).query)
                assert page["symbol"]==query["symbol"][0] and query["resolution"]==["1m"]
                start,end=(int(query[k][0]) for k in ("start","end"))
                idx={r[0]:r for r in page["rows"]}
                assert len(idx)==len(page["rows"]) and not tape[page["symbol"]].keys() & idx.keys()
                tape[page["symbol"]].update(idx)
                if originals:
                    loc=Path("F:/Trade-research-scratch")/root/venue/(sha256(url.encode()).hexdigest()+".gz")
                    bytes_=gzip.decompress(loc.read_bytes())
                    assert sha256(bytes_).hexdigest()==page["response_sha256"]
                    full=json.loads(bytes_)["result"]
                    assert idx=={r["time"]:[r[k] for k in ("time","open","high","low","close")]+[r.get("volume") or 0]
                                for r in full if start<=r["time"]<=end}
        for month,block in result["blocks"].items():
            for arm,sign in (("short",-1),("long",1)):
                for mode,obs in block[venue][arm].items():
                    blocked=False;cash=peak=136.80;dd=0;day_losses=defaultdict(float);known=[]
                    for t,r in zip(control["blocks"][month]["tradable"],obs["rows"],strict=True):
                        assert t==r["t"]
                        if mode=="chronological" and blocked:
                            assert r["status"]=="suspended"
                            continue
                        if any(t-60 not in tape[s] or tape[s][t-60][5]<=0 for s in COINS):
                            assert r["status"]=="inactive_planning_minute"
                            continue
                        if any(t not in tape[s] or tape[s][t][5]<3 for s in COINS):
                            assert r["status"]=="insufficient_entry_minute"
                            continue
                        cap=cash if mode=="chronological" else 136.80
                        assert r["reserve"]["margin"]<=.8*cap and r["reserve"]["planned_loss"]+day_losses[(t+19800)//86400]<=30
                        independent=[]
                        for s in COINS:
                            state,values=leg(tape,metadata[venue][s],s,t,sign)
                            got=r["model"]["legs"][s]
                            assert got["status"]==state
                            if values is None:
                                continue
                            for k in ("entry","exit","gross","fee","drag","net"): match(got[k],values[k])
                            assert got["reason"]==values["reason"] and got["exit_evidence_clock"]==values["exit_evidence_clock"]
                            independent.append(values)
                        if len(independent)<4:
                            assert r["status"]=="unresolved_exit" and r["model"]["net"] is None
                            blocked=True
                            continue
                        assert r["status"]=="modeled"
                        sums={k:sum(a[k] for a in independent) for k in ("gross","fee","drag","net")}
                        sums["stress"]=sums["gross"]-1.5*(sums["fee"]+sums["drag"])
                        for k in COST_FIELDS:match(r["model"][k],sums[k])
                        known.append(sums)
                        if mode=="chronological":
                            cash+=sums["net"];peak=max(peak,cash);dd=max(dd,peak-cash)
                            for a in independent:
                                day_losses[(a["exit_evidence_clock"]+19800)//86400]+=max(0,-a["net"])
                    assert obs["wins"]==sum(a["net"]>0 for a in known) and obs["settled"]==len(known)
                    for k in COST_FIELDS:match(obs["totals"][k],sum(a[k] for a in known) if known else None)
                    if mode=="chronological":
                        if blocked:
                            assert obs["terminal_dd"] is None and obs["terminal_net"] is None
                        else:
                            match(float(obs["terminal_dd"]),dd);match(float(obs["terminal_net"]),cash-136.80)
    print("Checked source, both venues, original signed cost paths, unknown exits, and chronological accounts")


if __name__=="__main__":
    check("--raw" in sys.argv)
