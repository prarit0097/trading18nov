"""Verify official source rows, decision chronology, risk gates, and conditional cash paths."""
import csv
import gzip
import json
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from basket_replay import SYMBOLS, plan, reserve
from btc_print_check_replay import endpoint, leg, match
from dollar_anchor import CACHE, COINBASE, MARKETS, RESULT, ROOT, SPOT, decode, digest


def source_flags(label, start, spot, coinbase):
    tapes=defaultdict(dict);pages=0
    for record in spot["archives"]:
        name=record["url"].rsplit("/",1)[1]; file=CACHE/name
        assert digest(file)==record["sha256"]==(CACHE/(name+".CHECKSUM")).read_text().split()[0]
        with ZipFile(file) as archive:
            with archive.open(name[:-4]+".csv") as stream:
                rows=list(csv.reader(TextIOWrapper(stream,"ascii")))
        assert len(rows)==record["source_rows"]
        for r in rows:
            t=int(r[0])//1000000;tapes[record["pair"]][t]=(F(r[4]),F(r[5]))
        for t,c,v in record["rows"]:assert tapes[record["pair"]][t]==(F(c),F(v))
    needed={r[0] for r in spot["coinbase_usdt"]}
    for src in coinbase["sources"]:
        if "/USDT-USD/" not in src["url"] or not any(src["start"]<=t<src["end"] for t in needed):continue
        cache=Path("F:/Trade-research-scratch/dual-usd")/f"USDT-USD-{src['start']}-{src['end']}.json"
        assert digest(cache)==src["sha256"];pages+=1
        for t,lo,hi,o,c,v in json.loads(cache.read_bytes(),parse_float=D):
            if src["start"]<=t<src["end"]:tapes["USDTUSD"][t]=(F(c),F(v))
    for t,c,v in spot["coinbase_usdt"]:
        assert tapes["USDTUSD"][t]==(F(str(c)),F(str(v)))
    observations=[]
    for i in range(10):
        day=start+timedelta(days=i)
        if day.isoweekday()>5:continue
        for hour in (13,14,15):
            for minute in (5,20,35):
                instant=datetime.combine(day,time(hour,minute),timezone.utc); t=int(instant.timestamp())
                begin=int((instant-timedelta(minutes=25)).timestamp())
                end=int((instant-timedelta(minutes=10)).timestamp())
                side=None
                if not all(u in tapes[k] and tapes[k][u][1]>0 for k in ("EURUSDT","PAXGUSDT","USDTUSD") for u in (begin,end)):
                    reason="missing"
                else:
                    returns=[(tapes[k][end][0]/tapes[k][begin][0])*(tapes["USDTUSD"][end][0]/tapes["USDTUSD"][begin][0])-1 for k in ("EURUSDT","PAXGUSDT")]
                    if max(returns)<0:side=-1
                    elif min(returns)>0:side=1
                    reason="no_consensus" if side is None else ("primary" if all(abs(r)>F(178,100000) for r in returns) else "below_hurdle")
                observations.append((t,side,reason))
    return observations,pages


def check_market(symbols, market, expected, events, product):
    data=defaultdict(dict)
    if symbols=="production":
        for src in market["production"]:
            original=gzip.decompress((CACHE/"delta"/(sha256(src["url"].encode()).hexdigest()+".gz")).read_bytes())
            assert sha256(original).hexdigest()==src["response_sha256"]
            raw={r["time"]:r for r in json.loads(original)["result"]}
            for row in src["rows"]:
                r=raw[row[0]];assert row==[r[k] for k in ("time","open","high","low","close")]+[r.get("volume",0) or 0]
                assert row[0] not in data[src["symbol"]];data[src["symbol"]][row[0]]=row
    else:
        for name,rows in market["demo"].items():data[name]={r[0]:r for r in rows}
    assert [(e["t"],e["sides"]) for e in expected["events"]]==[(t,dict.fromkeys(SYMBOLS,sd)) for t,sd in events]
    loss=defaultdict(D);initial=D("136.80");cash=peak=initial;dd=D(0);suspended=False
    statuses=defaultdict(Counter);known=defaultdict(list)
    for (t,sd),e in zip(events,expected["events"]):
        side=dict.fromkeys(SYMBOLS,sd)
        for model,direction in (("candidate",sd),("long",1),("mirror",-sd)):
            match(e["marks"][model],endpoint(data,product,t,direction))
        for key in ("standalone","account"):
            capital=cash if key=="account" else initial
            consumed=loss[(t+19800)//86400] if key=="account" else D(0)
            actual=e[key];model_status=None
            prior={s:data[s].get(t-60) for s in SYMBOLS}
            if key=="account" and suspended:model_status="suspended"
            elif any(not r or r[5]<=0 for r in prior.values()):model_status="inactive_prior"
            else:
                history={s:[dict(close=r[4],volume=r[5])] for s,r in prior.items()}
                batch=plan(history,side,t,product,capital,consumed)
                if not batch:model_status="planning_veto"
                elif any(t not in data[s] or data[s][t][5]<3 for s in SYMBOLS):model_status="entry_insufficient"
                else:
                    reserve_=reserve(batch[0],{s:D(str(data[s][t][1])) for s in SYMBOLS},side,product,capital,consumed)
                    if reserve_ is None:model_status="reserve_veto"
                    else:
                        for name,v in reserve_.items():match(actual["reserve"][name],v)
                        for name,direction in (("candidate",sd),("long",1),("mirror",-sd)):
                            vals=[]
                            for s in SYMBOLS:
                                status,row=leg(data,product[s],s,t,direction)
                                out=actual["models"][name]["legs"][s];assert out["status"]==status
                                if row:
                                    assert row["reason"]==out["reason"] and row["exit_evidence_clock"]==out["exit_evidence_clock"]
                                    for k in ("net","gross","fee","drag","entry","exit"):match(out[k],row[k])
                                    vals.append(row)
                            net=sum(r["net"] for r in vals) if len(vals)==4 else None
                            match(actual["models"][name]["net"],net)
                            if name=="candidate":
                                model_status="unknown_exit" if net is None else "settled"
                                if net is not None:known[key].append(net)
                                if key=="account":
                                    if net is None:suspended=True
                                    else:
                                        cash+=D(str(net));peak=max(cash,peak);dd=max(dd,peak-cash)
                                        for r in vals:loss[(r["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(r["net"])))
            assert actual["status"]==model_status
            statuses[key][model_status]+=1
    for key in ("standalone","account"):
        assert statuses[key]==expected[key]["counts"]
        assert len(known[key])==expected[key]["n"] and sum(v>0 for v in known[key])==expected[key]["wins"]
        match(expected[key]["totals"]["net"],sum(known[key]) if known[key] else None)
    match(expected["account"]["terminal_net"],None if suspended else float(cash-initial))
    match(expected["account"]["terminal_dd"],None if suspended else float(dd))


def main():
    spot=decode(SPOT);markets=decode(MARKETS);results=decode(RESULT);coinbase=decode(COINBASE)
    assert results["spot_sha256"]==digest(SPOT)==markets["spot_sha256"] and results["markets_sha256"]==digest(MARKETS)
    overview={}
    for label,start in (("nov11_20",date(2026,11,11)),("nov22_dec01",date(2026,11,22))):
        confirmed,pages=source_flags(label,start,spot["periods"][label],coinbase)
        block=results["periods"][label]
        assert confirmed==[(r["t"],r["direction"],r["reason"]) for r in block["observations"]]
        for key,scores in block["scores"].items():
            events=[(t,sd) for t,sd,reason in confirmed if sd and (reason=="primary" or key=="consensus_diagnostic")]
            for venue,score in scores.items():check_market(venue,markets["periods"][label],score,events,markets[venue+"_products"])
        overview[label]=dict(clocks=len(confirmed),source_spot_archives=len(spot["periods"][label]["archives"]),
                             coinbase_original_pages=pages,production_original_pages=len(markets["periods"][label]["production"]))
    print(json.dumps(overview,indent=2))


if __name__=="__main__":main()
