"""Rebuild the denominator, archived feature test and private-independent economics audit."""
from collections import Counter,defaultdict
from datetime import date,datetime,time,timedelta,timezone
import csv
import gzip
from hashlib import sha256
from io import TextIOWrapper
import json
from math import isfinite, log
from pathlib import Path
from statistics import median
import sys
from urllib.parse import parse_qs,urlsplit
from zipfile import ZipFile

from offer_comparison_checks import S,score,val,match
from btc_print_check_replay import leg
from shock_recovery import indexed

ROOT=Path(__file__).resolve().parent;RAW=Path("F:/Trade-research-scratch/r6_clock_history")
UNITS={"BTCUSD":.003,"ETHUSD":.03,"SOLUSD":3.,"XRPUSD":3.}


def schedule(day):
    return {k:[int((datetime.combine(day,time(h,m),timezone.utc)+timedelta(minutes=5*j)).timestamp())
               for j in range(18)] for k,h,m in (("london",7,55),("newyork",14,25))}


def replay(t,features,delta):
    at=datetime.fromtimestamp(t,timezone.utc)
    if at.minute==0 or (at+timedelta(minutes=10)).hour!=at.hour:return "funding_boundary",None
    seq=[t-m*60 for m in (40,35,30,25,20,15,10)]
    trail=range(t-7200,t,300)
    if any(k not in features[s] for s in S for k in seq):return "missing_binance_features",None
    if any(k not in delta[s] for s in S for k in trail):return "missing_delta_history",None
    if any(delta[s][t-300][5]<=0 for s in S):return "inactive_prior",None
    shares={s:UNITS[s]*delta[s][t-300][4] for s in S};movements={};opposed=0;dir_={}
    for s in S:
        q=[features[s][k] for k in seq]
        assert all(r["time"]==k and all(isfinite(r[f]) and r[f]>0 for f in ("close","oi","top","crowd"))
                   and isfinite(r["volume"]) and 0<=r["buy"]<=r["volume"] for k,r in zip(seq,q))
        if sum(r["volume"] for r in q[1:])<=0:return "no_signal",None
        movements[s]=median(abs(log(q[b]["close"]/q[a]["close"])) for a,b in ((0,2),(2,4),(4,6)))
        first,last=q[0],q[-1]
        change=log((last["top"]/first["top"])/(last["crowd"]/first["crowd"]))
        if abs(change)<.001:return "no_signal",None
        opposed+=(last["top"]-first["top"])*(last["crowd"]-first["crowd"])<0
        dir_[s]=1 if change>0 else -1
    if opposed<2 or sum(shares[s]*movements[s] for s in S)<=.00267*sum(shares.values()):return "no_signal",None
    return "signal",dir_


def verify_feature_sources(receipt,packed,windows):
    wanted={u for slots in windows.values() for t in slots for u in range(t-2400,t-300,300)}
    s=receipt["symbol"];day=receipt["day"]
    for r in receipt["records"]:
        if r.get("status")=="verified":
            file=RAW/r["url"].rsplit("/",1)[1]
            assert sha256(file.read_bytes()).hexdigest()==r["sha256"]==(RAW/(file.name+".CHECKSUM")).read_text().split()[0]
    tables=defaultdict(dict)
    if receipt["kind"]=="verified_archives":
        for r in receipt["records"]:
            name=r["url"].rsplit("/",1)[1]
            with ZipFile(RAW/name) as z:
                assert z.namelist()==[name[:-4]+".csv"]
                with z.open(z.namelist()[0]) as f:
                    for row in csv.DictReader(TextIOWrapper(f,"utf8")):
                        if "create_time" in row:
                            t=int(datetime.fromisoformat(row["create_time"]).replace(tzinfo=timezone.utc).timestamp())
                            if t not in wanted:continue
                            assert row["symbol"]==s+"T"
                            for field,col in (("oi","sum_open_interest"),("top","sum_toptrader_long_short_ratio"),("crowd","count_long_short_ratio")):
                                try:v=float(row[col])
                                except ValueError:continue
                                if isfinite(v) and v>0:tables[t][field]=v
                        else:
                            t=int(row["open_time"])//1000
                            if t not in wanted:continue
                            assert int(row["close_time"])==(t+300)*1000-1
                            tables[t].update(close=float(row["close"]),volume=float(row["volume"]),buy=float(row["taker_buy_volume"]))
    else:
        assert receipt["kind"]=="public_rest_fallback"
        meta={r["url"]:r for r in receipt["records"] if "rows_sha256" in r}
        for label in windows:
            for typ in ("kline","oi","top","crowd"):
                path=RAW/f"rest-{day}-{label}-{s}-{typ}.gz"
                if not path.exists():continue
                saved=json.loads(gzip.decompress(path.read_bytes()));src=meta[saved["url"]]
                assert saved["body_sha256"]==src["body_sha256"]
                assert sha256(json.dumps(saved["rows"],sort_keys=True,separators=(",",":")).encode()).hexdigest()==src["rows_sha256"]
                query=parse_qs(urlsplit(saved["url"]).query);assert query["symbol"]==[s+"T"]
                for row in saved["rows"]:
                    if typ=="kline":
                        t=int(row[0])//1000;assert int(row[6])==(t+300)*1000-1
                        tables[t].update(close=float(row[4]),volume=float(row[5]),buy=float(row[9]))
                    else:
                        t=int(row["timestamp"])//1000;assert row["symbol"]==s+"T"
                        tables[t][typ]=float(row["sumOpenInterest"] if typ=="oi" else row["longShortRatio"])
    subset={k:dict(time=k,**fields) for k,fields in tables.items() if k in wanted and len(fields)==6 and 0<=fields["buy"]<=fields["volume"]}
    assert subset==packed


def verify_delta(receipt,rows,scope):
    url=receipt["url"];q=parse_qs(urlsplit(url).query)
    assert urlsplit(url).netloc=="cdn-ind.testnet.deltaex.org"
    raw=gzip.decompress((RAW/(sha256(url.encode()).hexdigest()+".gz")).read_bytes())
    assert sha256(raw).hexdigest()==receipt["sha256"]
    a,b=(int(q[k][0]) for k in ("start","end"))
    original=json.loads(raw)["result"];assert len(original)==receipt["rows"]
    slice_={x["time"]:[x[k] for k in ("time","open","high","low","close")]+[x.get("volume") or 0] for x in original if x["time"] in scope}
    assert len(slice_)==len([x for x in original if x["time"] in scope]) and all(a<=k<=b for k in slice_)
    assert slice_==rows[q["symbol"][0]]


def main(deep=True):
    packfile=ROOT/"r6_clock_history_inputs.json.gz";packed=json.loads(gzip.decompress(packfile.read_bytes()))
    report=json.loads((ROOT/"r6_clock_history_results.json").read_bytes())
    assert report["inputs_sha256"]==sha256(packfile.read_bytes()).hexdigest() and report["orders"]==0
    receipts={(d["day"],d["symbol"]):d for d in packed["binance"]}
    signals={r["t"]:r for r in report["signals"]};assert len(signals)==len(report["signals"])
    checked=set();history={};stats=Counter();pnl=[];rawreads=Counter()
    days=[date(2026,11,19)+timedelta(days=n) for n in range(14)]
    assert list(map(str,days))==list(report["dates"])==list(packed["dates"])
    for day in days:
        key=str(day);windows=schedule(day);daystates={};payload=packed["dates"][key]
        features={s:{r["time"]:r for r in rr} for s,rr in payload["binance"].items()}
        delta={s:{r[0]:r for r in rr} for s,rr in payload["delta"].items()}
        minutes={s:{r[0]:r for r in rr} for s,rr in payload["minute"].items()};table=indexed(payload["minute"])
        if deep:
            for s in S:verify_feature_sources(receipts[key,s],features[s],windows);rawreads[receipts[key,s]["kind"]]+=1
            requested={u for rr in windows.values() for t in rr for u in range(t-7200,t,300)}
            for src in packed["testnet"]:
                start=int(parse_qs(urlsplit(src["url"]).query)["start"][0])
                if datetime.fromtimestamp(start,timezone.utc).date()==day:verify_delta(src,delta,requested);rawreads["delta_5m"]+=1
        for tag,times in windows.items():
            declared=report["dates"][key][tag];rows=declared["clocks"];assert [r["t"] for r in rows]==times
            for t,r in zip(times,rows):
                why,direction=replay(t,features,delta)
                assert r["state"]==why and r.get("side")==direction
                if direction is None:continue
                assert t not in checked;checked.add(t)
                s=signals[t];assert (tag,key,direction)==(s["session"],s["day"],s["sides"])
                status,legs=score(t,direction,table,minutes,packed["products"])
                assert status==s["standalone"]["status"];stats[status]+=1
                if status not in ("settled","unknown_exit"):continue
                for model,ds in (("candidate",direction),("long",dict.fromkeys(S,1)),("mirror",{c:-d for c,d in direction.items()})):
                    # Original control cashflows are modeled conditional on the candidate being admitted.
                    audit={}
                    for c in S:
                        state,p=leg(minutes,packed["products"][c],c,t,ds[c])
                        actual=s["standalone"]["models"][model]["legs"][c]
                        assert state==actual["status"]
                        if p:
                            assert p["reason"]==actual["reason"] and p["exit_evidence_clock"]==actual["exit_evidence_clock"]
                            for f in ("net","fee","drag","gross","entry","exit"):match(actual[f],p[f])
                            audit[c]=p
                    stored=s["standalone"]["models"][model]
                    for cost in ("net","stress"):
                        expected=None if len(audit)!=4 else sum(r["net"] if cost=="net" else r["gross"]-1.5*(r["fee"]+r["drag"]) for r in audit.values())
                        match(stored[cost],expected)
                if status=="settled":pnl.append(val((status,legs),"net"))
            daystates[tag]=Counter(r["state"] for r in rows);assert daystates[tag]==declared["counts"]
        history[day]=daystates
        required={u for t in checked if datetime.fromtimestamp(t,timezone.utc).date()==day for u in range(t-60,t+601,60)}
        if deep:
            for src in payload["minute_receipts"]:verify_delta(src,minutes,required);rawreads["delta_1m"]+=1
    assert checked==set(signals)
    for group,days_ in (("all",days),("weekday",[d for d in days if d.weekday()<5]),("weekend",[d for d in days if d.weekday()>=5])):
        recorded=report["summary"][group];assert recorded["days"]==len(days_)
        heads=Counter(next((tag for tag in ("london","newyork") if history[d][tag]["signal"]),"none_observed") for d in days_)
        assert recorded["first_observed_session"]==heads
        unresolved=("missing_binance_features","missing_delta_history")
        assert recorded["days_with_unconfirmed_london_precedence"]==sum(not history[d]["london"]["signal"] and history[d]["newyork"]["signal"]>0
            and any(history[d]["london"][u] for u in unresolved) for d in days_)
        for tag in ("london","newyork"):
            states=sum((history[d][tag] for d in days_),Counter());scored=sum(history[d][tag]["signal"]>0 for d in days_)
            missing=sum(not history[d][tag]["signal"] and any(history[d][tag][u] for u in unresolved) for d in days_)
            s=recorded["sessions"][tag]
            assert s["scheduled"]==sum(states.values())==18*len(days_) and s["states"]==states and s["days"]==len(days_)
            assert s["days_with_signal"]==scored and s["days_no_signal_with_missing"]==missing
            match(s["observed_fraction"],scored/len(days_));match(s["possible_fraction_upper"],(scored+missing)/len(days_))
    print("504 scheduled clocks (14 days, 4 weekend days), 28 sessions;",len(checked),"public historical signals")
    print(dict(stats),sum(n>0 for n in pnl),"positive;",sum(pnl),"known net; source checks",dict(rawreads))


if __name__=="__main__":main("--portable" not in sys.argv)
