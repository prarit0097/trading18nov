"""Verify the pre-signal risk ranking, BTC VWAP crossing, account gates and costed paths."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
from io import BytesIO,TextIOWrapper
from itertools import combinations
from math import isclose
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from zipfile import ZipFile
import csv
import gzip
import json
import sys

from jump_roster_checks import COINS,EQ,budget,signed,verify_path,read,dec

P=Path(__file__).resolve().parent
MODES=("minimum","fixed","maximum","reverse","long")
META=P/"jump_roster_delta.json.gz"


def verify_zips(pack,clock):
    observed={s:{} for s in COINS}
    cache=Path("F:/Trade-research-scratch/jump_recovery")
    for ref in pack["receipts"]:
        url=ref["url"];sha=lambda b:sha256(b).hexdigest()
        raw=gzip.decompress((cache/(sha(url.encode())+".gz")).read_bytes())
        receipt=gzip.decompress((cache/(sha((url+".CHECKSUM").encode())+".gz")).read_bytes())
        assert sha(receipt)==ref["checksum_sha256"] and receipt.decode().split()[0]==ref["sha256"]==sha(raw)
        with ZipFile(BytesIO(raw)) as archive:
            with archive.open(archive.namelist()[0]) as handle:
                for r in csv.reader(TextIOWrapper(handle)):
                    if not r[0].isdigit():continue
                    time=int(r[0]);scale=10**6 if time>=10**14 else 1000;t=time//scale
                    if clock[0]-7560<=t<clock[-1]:
                        assert int(r[6])==(t+300)*scale-1
                        observed[ref["symbol"]+"USD"][t]=[t,*[float(r[i]) for i in (1,4,7,5)]]
    assert all(sorted(table.values())==pack["series"][s] for s,table in observed.items())


def verify_delta(pack,clock,signals):
    dates={"trade":{t-420 for t in clock}|{k for t in signals for k in range(t-60,t+601,60)},
           "mark":{k for t in signals for k in range(t,t+600,60)}}
    all_rows=defaultdict(dict)
    for ref in pack["receipts"]:
        u=ref["url"];query=parse_qs(urlsplit(u).query);assert query["resolution"]==["1m"] and query["symbol"]==[ref["symbol"]]
        cache=Path("F:/Trade-research-scratch/jump_roster")/(sha256(u.encode()).hexdigest()+".gz")
        body=gzip.decompress(cache.read_bytes());assert sha256(body).hexdigest()==ref["sha256"]
        z=json.loads(body);assert z["success"] and len(z["result"])==ref["raw_count"]
        s=ref["symbol"];active=dates["mark" if s.startswith("MARK:") else "trade"]
        for x in z["result"]:
            if x["time"] in active and int(query["start"][0])<=x["time"]<=int(query["end"][0]):
                assert x["time"] not in all_rows[s]
                all_rows[s][x["time"]]=[x[k] for k in ("time","open","high","low","close")]+[x.get("volume")]
    assert all(sorted(all_rows[s].values())==rows for s,rows in pack["series"].items())


def active(t,tape,meta):
    value={}
    for s in COINS:
        row=tape[s].get(t-60);p=meta[s]
        if row and row[5]>0 and p["state"]=="live" and p["trading_status"]=="operational":
            v=dec(row[4]);value[s]=(v*dec(row[5])*D(p["contract_value"]),v)
    return value


def risk_variance(t,spot,meta):
    # Matrix of independent dollar-valued returns. Compute centered sum of squares directly.
    source={s:[spot[s].get(k) for k in range(t-7560,t-360,300)] for s in COINS}
    if any(row is None or min(row[1:])<=0 for bars in source.values() for row in bars):return {}
    moves={s:[(r[2]/r[1]-1)*3*float(meta[s]["contract_value"])*bars[-1][2] for r in bars] for s,bars in source.items()}
    variances={}
    for comb in combinations(sorted(COINS),4):
        v=[sum(moves[s][i] for s in comb) for i in range(24)];avg=sum(v)/24
        variances[comb]=sum((x-avg)**2 for x in v)/23
    return variances


def feasible(variances,before,meta,cash,loss):
    choices={}
    for coins,var in variances.items():
        rank,rejected,roster,lev,legs,status=budget(before,meta,cash,loss,coins)
        if status=="planned" and all(signed({s:legs[s][1] for s in roster},lev,d,meta,cash,loss) is not None for d in (-1,1)):
            choices[coins]=var
    return choices


def verify(raw):
    result=read(P/"vwap_roster_results.json.gz");assert result["orders"]==0
    assert sha256((P/"vwap_roster_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==result["protocol"]
    assert all(sha256((P/file).read_bytes()).hexdigest()==dg for file,dg in result["sources"].items())
    assert result["products_sha256"]==sha256(META.read_bytes()).hexdigest()
    metadata=read(META)["products"]
    for block,month in (("june",6),("august",8)):
        day=2 if month==6 else 4
        start=int(datetime(2026,month,day,tzinfo=timezone.utc).timestamp());clock=[start+3600*i+2160 for i in range(120)]
        ext=read(P/f"vwap_roster_{block}_external.json.gz")
        if raw:verify_zips(ext,clock)
        spot={s:{r[0]:r for r in records} for s,records in ext["series"].items()}
        sides={}
        for t in clock:
            bars=[spot["BTCUSD"].get(k) for k in range(t-7560,t-360,300)];latest=spot["BTCUSD"].get(t-360)
            if latest is None or any(z is None or min(z[3:5])<=0 for z in bars+[latest]):sides[t]=None;continue
            val=sum(F(str(r[3])) for r in bars)/sum(F(str(r[4])) for r in bars)
            x,y=[F(str(latest[k])) for k in (1,2)]
            sides[t]=1 if x<val<y else -1 if y<val<x else 0
        for venue,rep in result["blocks"][block].items():
            inp=read(P/f"vwap_roster_{block}_{venue}.json.gz")
            if raw:verify_delta(inp,clock,[t for t,d in sides.items() if d in (-1,1)])
            tape={s:{r[0]:r for r in rows} for s,rows in inp["series"].items()}
            meta=metadata[venue];accs={a:[EQ,EQ,D(0),defaultdict(D),False] for a in MODES}
            for t,r in zip(clock,rep["rows"],strict=True):
                assert t==r["t"] and sides[t]==r["side"]
                risk=risk_variance(t,spot,meta);earlier=active(t-360,tape,meta)
                assert all(isclose(v,r["variances"][" ".join(c)],rel_tol=1e-8,abs_tol=1e-12) for c,v in risk.items())
                historical=feasible(risk,earlier,meta,EQ,D(0))
                assert sorted(" ".join(c) for c in historical)==sorted(r["feasible"])
                if sides[t] not in (-1,1):continue
                current=active(t,tape,meta)
                for mode in ("standalone","walk"):
                    for arm in MODES:
                        rec=r[mode][arm];acc=accs[arm];day=(t+19800)//86400
                        if mode=="walk" and acc[4]:assert rec["status"]=="suspended";continue
                        cash,loss=(acc[0],acc[3][day]) if mode=="walk" else (EQ,D(0))
                        eligible=historical if cash==EQ and not loss else feasible(risk,earlier,meta,cash,loss)
                        by_min=sorted(eligible,key=lambda c:(eligible[c],c));by_max=sorted(eligible,key=lambda c:(-eligible[c],c))
                        fixed=tuple(sorted(COINS[:4]))
                        expected=(fixed if fixed in eligible else None) if arm=="fixed" else next(iter(by_max if arm=="maximum" else by_min),None)
                        if expected is None:assert rec["status"]=="no_feasible_pre_signal_roster";continue
                        assert list(expected)==rec["locked"]
                        if not all(s in current for s in expected):assert rec["status"]=="inactive_recheck";continue
                        ds=1 if arm=="long" else -sides[t] if arm=="reverse" else sides[t]
                        rank,rejected,roster,lev,legs,status=budget(current,meta,cash,loss,expected)
                        if status!="planned":assert rec["status"]==status;continue
                        verify_path(t,ds,roster,lev,legs,meta,tape,cash,loss,rec)
                        if mode=="walk":
                            if rec["status"]=="unknown_exit":acc[4]=True
                            if rec["status"]=="settled":
                                acc[0]+=dec(rec["net"]);acc[1]=max(acc[0],acc[1]);acc[2]=max(acc[2],acc[1]-acc[0])
                                for k in rec["legs"].values():acc[3][(k["exit_evidence_clock"]+19800)//86400]+=max(D(0),-dec(k["net"]))
            sums=rep["summary"]
            for arm in MODES:
                a=accs[arm];q=sums["walk"][arm]
                assert q["terminal_equity"]==(None if a[4] else float(a[0])) and q["realized_dd"]==float(a[2])
                for mode in ("standalone","walk"):
                    settled=[r[mode][arm] for r in rep["rows"] if mode in r and r[mode][arm]["status"]=="settled"]
                    met=sums[mode][arm];assert met["n"]==len(settled) and met["wins"]==sum(v["net"]>0 for v in settled)
                    for k in ("gross","fee","drag","net","stress"):
                        if settled:assert isclose(sum(v[k] for v in settled),met[k],abs_tol=1e-10)
                        else:assert met[k] is None
                pairs=[r["standalone"] for r in rep["rows"] if "standalone" in r and all(r["standalone"][k]["status"]=="settled" for k in ("minimum",arm))]
                assert len(pairs)==sums["paired"][arm]["n"]
            print(block,venue,"120 decisions checked","crosses",sums["signals"],"priced",sums["standalone"]["minimum"]["n"],flush=True)


if __name__=="__main__":verify("--raw" in sys.argv)
