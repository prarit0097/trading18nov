"""Rebuild the pre-entry basket selector only from already committed workbook versions."""
import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from random import Random
import subprocess
from openpyxl import load_workbook
from external_fee_effect import BOOK

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PATH = BOOK.relative_to(REPO).as_posix()
TIP = "1e6031b236d0be7f2bce551d5445a8eeeb39f969"
PROTOCOL = "b740b1df900b7065065f85d01551f18cf685ed07f9711b119cd70601af091572"
OUTPUT = HERE / "frontier_predict_results.json"


def git(*args):
    return subprocess.check_output(["git", "-C", str(REPO), *args])


def ns(stamp):
    elapsed = stamp.replace(tzinfo=timezone.utc) - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (elapsed.days * 86400 + elapsed.seconds) * 10**9 + elapsed.microseconds * 1000


def workbook(blob):
    data = load_workbook(BytesIO(blob), read_only=True, data_only=True)
    try:
        rows = data["Trades"].values
        for row in rows:
            if "Net P&L $" in row and "Verified" in row:
                headers = row
                break
        else:
            raise ValueError("Unrecognized archived trade header")
        records = []
        for row in rows:
            r = dict(zip(headers, row))
            if r["Verified"] != "Yes":
                continue
            assert r["Side"] == "long" and r["Filled"] == r["Exited"] == 3
            gross, fee, funding, risk, net = [D(str(r[key])) for key in (
                "Gross P&L $", "Fees $", "Funding $", "Planned risk incl. fees $", "Net P&L $")]
            assert abs(gross - fee + funding - net) < D(".000001") and risk > 0
            t = int(r["Batch ID"].removeprefix("demo-"))
            entered, end = ns(r["First fill UTC"]), ns(r["Last exit fill UTC"])
            assert t < entered < end
            records.append(dict(t=t, symbol=r["Coin"], end=end, risk=risk, gross=gross,
                                fee=fee, funding=funding, net=net, room=abs(gross+funding)>fee))
        assert len({(r["t"],r["symbol"]) for r in records}) == len(records)
        return records
    finally:
        data.close()


def snapshots(final):
    lineages = git("log","--format=%ct %H",TIP,"--",PATH).decode().splitlines()
    out = []
    populated_after_commit = 0
    for line in lineages:
        time, commit = line.split()
        time = int(time) * 10**9
        rows = workbook(git("show",commit+":"+PATH))
        valid = defaultdict(list)
        for row in rows:
            key = (row["t"], row["symbol"])
            assert key in final and row["room"] == final[key]["room"]
            if row["end"] >= time:
                populated_after_commit += 1
                continue
            valid[row["symbol"]].append(row)
        out.append((time,valid))
    out.sort(key=lambda x:x[0])
    assert populated_after_commit==0
    return out


def score(history, symbols, t, committed):
    differences = []
    latest = []
    for sym in sorted(symbols):
        past = sorted(history.get(sym,()), key=lambda x:x["end"])
        if len(past) < 4:
            return None, "insufficient_history", None
        if past[-4]["end"] == past[-3]["end"]:
            return None, "lookback_boundary_tie", None
        assert all(r["t"] < r["end"] < committed < t for r in past)
        recent = Fraction(sum(r["room"] for r in past[-3:]), 3)
        expanding = Fraction(sum(r["room"] for r in past),len(past))
        differences.append(recent-expanding)
        latest.append(past[-1]["end"])
    return sum(differences)/len(differences), "scored", t-max(latest)


def totals(group,key):
    return sum((r[key] for r in group),D(0))


def confmat(scored):
    return {name:sum((r["score"]>0)==forecast and (r["ceiling"]>0)==covered for r in scored)
            for name,forecast,covered in (("high_cover",True,True),("high_no_cover",True,False),
                                          ("low_cover",False,True),("low_no_cover",False,False))}


def rate_diff(rows):
    mat=confmat(rows)
    hi=mat["high_cover"]+mat["high_no_cover"]
    lo=mat["low_cover"]+mat["low_no_cover"]
    return mat["high_cover"]/hi-mat["low_cover"]/lo if hi and lo else None


def block_interval(group):
    rng=Random(20261203)
    counts=Counter()
    for _ in range(4000):
        sample=[]
        while len(sample)<len(group):
            start=rng.randrange(len(group))
            sample.extend(group[(start+i)%len(group)] for i in range(4))
        val=rate_diff([r for r in sample[:len(group)] if r["score"] is not None])
        if val is not None:
            counts[val]+=1
    draws=sorted(counts.elements())
    return dict(valid_draws=len(draws),interval=[draws[int((len(draws)-1)*f)] for f in (.025,.975)] if draws else None)


def evaluate(group):
    scored=[r for r in group if r["score"] is not None]
    selected=[r for r in scored if r["score"]>0]
    pos=[r["score"] for r in scored if r["ceiling"]>0]
    neg=[r["score"] for r in scored if r["ceiling"]<=0]
    auc=sum((p>n)+.5*(p==n) for p in pos for n in neg)/(len(pos)*len(neg)) if pos and neg else None
    strata=defaultdict(list)
    for r in scored:
        strata[r["half"],r["coins"]].append(r)
    mixed=0
    matched=defaultdict(D)
    for stratum in strata.values():
        keep=[r for r in stratum if r["score"]>0]
        share=totals(keep,"risk")/totals(stratum,"risk")
        mixed+=0<share<1
        for k in ("ceiling","actual","independent","risk"):
            matched[k]+=share*totals(stratum,k)
    measures={}
    for k in ("ceiling","actual","independent","risk"):
        measured=totals(selected,k)
        measures[k]=dict(all_scored=float(totals(scored,k)),selected=float(measured),
                         matched_risk=float(matched[k]),improvement=float(measured-matched[k]))
    return dict(decisions=len(group),reasons=dict(Counter(r["status"] for r in group)),selected=len(selected),
        zero_scores=sum(r["score"]==0 for r in scored),confusion=confmat(scored),auc=auc,
        high_minus_low=rate_diff(scored),block95=block_interval(group),strata=len(strata),
        mixed_strata=mixed,dollars=measures)


def build():
    protocol = (HERE/"frontier_predict_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert sha256(protocol).hexdigest()==PROTOCOL
    final=workbook(BOOK.read_bytes())
    history=snapshots({(r["t"],r["symbol"]):r for r in final})
    times=[t for t,_ in history]
    potential=defaultdict(list)
    for r in final:
        potential[r["t"]].append(r)
    scored=[]
    for i,(t,rows) in enumerate(sorted(potential.items())):
        coins=tuple(sorted(r["symbol"] for r in rows))
        j=bisect_left(times,t)-1
        s,reason,age=None,"no_committed_workbook",None
        if j>=0 and times.count(times[j])>1:reason="simultaneous_snapshots"
        elif j>=0:s,reason,age=score(history[j][1],coins,t,times[j])
        scored.append(dict(score=s,status=reason,half=i>=32,coins=coins,age=age,
            commit_lag=(t-times[j])/1e9 if s is not None else None,
            ceiling=abs(totals(rows,"gross")+totals(rows,"funding"))-totals(rows,"fee"),
            actual=totals(rows,"net"),independent=sum(abs(r["gross"]+r["funding"])-r["fee"] for r in rows),
            risk=totals(rows,"risk")))
    baseline=json.loads((HERE/"payoff_frontier_results.json").read_bytes())
    for key,measure in (("best_common_baskets","ceiling"),("long_baskets","actual"),("best_leg_specific_baskets","independent")):
        saved=baseline["groups"]["all"]["gross"]["opposite_funding"][key]
        assert sum(r[measure]>0 for r in scored)==saved["wins"] and len(scored)==saved["n"]
        assert abs(totals(scored,measure)-D(saved["net_usd"]))<D(".000001")
    assert len(final)==209 and len(scored)==65
    known=[r for r in scored if r["score"] is not None]
    return dict(workbook_sha256=sha256(BOOK.read_bytes()).hexdigest(),protocol_sha256=PROTOCOL,
        snapshot_tip=TIP,versions=len(history),first_snapshot_utc=datetime.fromtimestamp(times[0]/1e9,timezone.utc).isoformat(),
        last_snapshot_utc=datetime.fromtimestamp(times[-1]/1e9,timezone.utc).isoformat(),
        source_verified_legs=len(final),minimum_score_to_prior_exit_seconds=min(r["age"] for r in known)/1e9 if known else None,
        minimum_score_to_snapshot_seconds=min(r["commit_lag"] for r in known) if known else None,
        new_orders=0,all=evaluate(scored),first_32=evaluate(scored[:32]),last_33=evaluate(scored[32:]))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    result=build()
    if args.write: OUTPUT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    assert result==json.loads(OUTPUT.read_bytes())
    for k in ("all","first_32","last_33"):
        r=result[k]
        print(k,r["reasons"],r["confusion"],r["auc"],r["dollars"]["actual"])

