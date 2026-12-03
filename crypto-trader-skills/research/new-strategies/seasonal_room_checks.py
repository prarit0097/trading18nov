"""Independent replay of old-day medians, original residual direction and chronological exits."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from fractions import Fraction as F
from hashlib import sha256
from math import log
from pathlib import Path
from statistics import median
from urllib.parse import urlparse, parse_qs
from zipfile import ZipFile
import csv
import gzip
import io
import json
import sys

from btc_print_check_replay import match
from r6_session_transport_checks import simulation

ROOT=Path(__file__).resolve().parent
SYMS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
BASE_CASH=D("136.80")


def read(name):
    return json.loads(gzip.decompress((ROOT/name).read_bytes()))


def grid(day):
    a=int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())
    return [a+j*86400+h*3600+m*60 for j in range(10) for h in range(24) for m in (5,20,35)]


def fractions(x):
    return F(str(x))


def raw_table(key, venue, freq, stamps, originals):
    rows=defaultdict(dict)
    for src in read("seasonal_room_"+key+".json.gz"):
        url=src["url"];parts=urlparse(url);query=parse_qs(parts.query)
        assert parts.hostname==("api.india.delta.exchange" if venue=="production" else "cdn-ind.testnet.deltaex.org")
        assert query["symbol"]==[src["symbol"]] and query["resolution"]==[freq]
        used={r[0]:r for r in src["rows"]}
        assert len(used)==len(src["rows"]) and used.keys()<=stamps and not used.keys()&rows[src["symbol"]].keys()
        if originals:
            p=Path("F:/Trade-research-scratch/seasonal-room")/venue/(sha256(url.encode()).hexdigest()+".gz")
            body=gzip.decompress(p.read_bytes())
            assert sha256(body).hexdigest()==src["response_sha256"]
            full=json.loads(body)["result"]
            assert len(full)==src["source_rows"]
            assert used=={r["time"]:[r[k] for k in ("time","open","high","low","close")]+[r.get("volume") or 0]
                          for r in full if r["time"] in stamps}
        rows[src["symbol"]].update(used)
    return rows


def signal(t, data, units):
    resid={};weights={}
    for s in SYMS:
        clocks=range(t-3900,t,300)
        if any(k not in data[s] or k not in data["MARK:"+s] for k in clocks):return "missing_history",None
        if data[s][t-300][5]<=0:return "inactive_history",None
        available=[k for k in clocks if data[s][k][5]>0]
        if len(available)<9:return "inactive_history",None
        ratios=[log(data[s][k][4]/data["MARK:"+s][k][4]) for k in available]
        resid[s]=ratios[-1]-median(ratios[:-1]);weights[s]=float(units[s])*data[s][t-300][4]
    if resid["BTCUSD"]*resid["ETHUSD"]<=0:return "opposing_anchors",None
    center=(resid["BTCUSD"]+resid["ETHUSD"])/2
    diff={s:center-resid[s] for s in SYMS}
    if any(v==0 for v in diff.values()):return "zero_forecast",None
    if sum(abs(diff[s])*weights[s] for s in SYMS)<=sum(weights.values())*.00267:return "below_cost",None
    return "signal",{s:(1 if f>0 else -1) for s,f in diff.items()}


def audit_arm(rows,ds,tape,meta,summary,walk):
    cash=peak=BASE_CASH;loss=defaultdict(D);unknown=False;busy=0;dd=D(0);status=Counter();stats=[]
    index=3 if walk else 1
    assert [r[0] for r in rows]==sorted(ds)
    for r in rows:
        t=r[0];day=(t+19800)//86400
        if walk and unknown: state,legs="suspended",None
        elif walk and busy>t: state,legs="overlap",None
        else:state,legs=simulation(t,ds[t],tape,meta,cash if walk else BASE_CASH,loss[day] if walk else D(0))
        assert state==r[index];status[state]+=1
        if state=="unknown_exit":unknown=True
        if state!="settled":
            assert r[index+1] is None
            continue
        outcome=[q for _,q in legs.values()]
        total={k:sum(q[k] for q in outcome) for k in ("gross","fee","drag","net")}
        stats.append(total);match(total["net"],r[index+1])
        if walk:
            cash+=D(str(r[index+1]));peak=max(peak,cash);dd=max(dd,peak-cash);busy=max(q["exit_evidence_clock"] for q in outcome)
            for q in outcome:loss[(q["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(q["net"])))
    assert status==summary["statuses"] and len(stats)==summary["settled"] and sum(q["net"]>0 for q in stats)==summary["wins"]
    for k in ("gross","fee","drag","net"):
        match(sum(q[k] for q in stats) if stats else None,summary[k])
    match(sum(q["gross"]-1.5*(q["fee"]+q["drag"]) for q in stats) if stats else None,summary["stress"])
    if walk:
        match(None if unknown else float(cash-BASE_CASH),summary["terminal_net"])
        match(None if unknown else float(dd),summary["terminal_dd"])


def original_train(train,training,month,receipts):
    if month:
        source=Path("F:/Trade-research-scratch/seasonal-room/binance")
        for src in receipts["sources"]:
            p=source/src["url"].rsplit("/",1)[-1];s=p.name.split("-")[0][:-1]
            if src["status"]=="unavailable":
                assert all(s not in row for row in training.values());continue
            assert src["sha256"]==sha256(p.read_bytes()).hexdigest()==p.with_suffix(".zip.CHECKSUM").read_text().split()[0]
            with ZipFile(p) as z, z.open(z.namelist()[0]) as binary, io.TextIOWrapper(binary) as csvfile:
                futures={int(r["open_time"])//1000: (float(r["open"]),float(r["close"]),float(r["quote_volume"]))
                         for r in csv.DictReader(csvfile) if train[0]*1000<=int(r["open_time"])<(train[-1]+600)*1000}
            for t in train:
                bars=[futures.get(u) for u in range(t,t+600,60)]
                pair=[bars[0][0],bars[-1][1]] if all(b and min(b)>0 for b in bars) else None
                assert training[str(t)].get(s)==pair
    else:
        manifest=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
        assert receipts["source"]==sha256((ROOT/"crosslead_v2_manifest.json").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
        for chunk in manifest["nov11_20"]:
            p=Path("F:/Trade-research-scratch/crosslead_v2")/chunk["file"]
            assert sha256(p.read_bytes()).hexdigest()==chunk["sha256"]
            raw=json.loads(gzip.decompress(p.read_bytes()))
            for s in SYMS:
                data={q[0]:q for q in raw["BIN:"+s]}
                for t in train:
                    if not chunk["start"]<=t<chunk["end"]:continue
                    bars=[data.get(u) for u in range(t,t+600,60)]
                    pair=[bars[0][1],bars[-1][2]] if all(q and q[3]>0 for q in bars) else None
                    assert training[str(t)].get(s)==pair


def main(originals, month=None):
    prefix=(month+"_") if month else ""
    result=read("seasonal_room_"+prefix+"results.json.gz");specs=read("shock_recovery_inputs.json.gz")
    for name,expected in result["sources"].items():
        assert sha256((ROOT/("seasonal_room_"+prefix+name+".json.gz")).read_bytes()).hexdigest()==expected
    units={s:3*F(specs["demo_products"][s]["contract_value"]) for s in SYMS}
    train=grid("2026-"+month+"-01") if month else grid("2026-11-11")
    test=grid("2026-"+month+"-11") if month else grid("2026-11-22")
    assert train[-1]+600<test[0]
    source=read("seasonal_room_"+prefix+"training.json.gz")
    training=source["data"]
    assert set(map(int,training))==set(train)
    if originals:original_train(train,training,month,source)
    byclock=defaultdict(list)
    for t in train:
        p=training[str(t)]
        if set(p)!=set(SYMS):continue
        values=[(units[s]*fractions(p[s][0]),units[s]*fractions(p[s][1])) for s in SYMS]
        byclock[t%86400].append(sum(abs(b-a) for a,b in values)/sum(a for a,b in values))
    accept=set()
    for k in {t%86400 for t in test}:
        v=sorted(byclock[k]);published=result["prior_slot_medians"][str(k)]
        if len(v)<10:assert published is None;continue
        m=(v[4]+v[5])/2
        assert abs(m-F(published))<F(1,10**25)
        if m>F(267,100000):accept.add(k)
    f=raw_table(prefix+"features","demo","5m",{u for t in test for u in range(t-3900,t,300)},originals)
    demo=read("seasonal_room_"+prefix+"demo.json.gz")
    data={k:{q[0]:q for q in v} for k,v in demo["series"].items()}
    wanted={u for t in test for u in range(t-60,t+601,60)}
    if originals and month:
        for src in demo["sources"]:
            file=Path("F:/Trade-research-scratch/seasonal-room/demo")/(sha256(src["url"].encode()).hexdigest()+".gz")
            raw=gzip.decompress(file.read_bytes());assert sha256(raw).hexdigest()==src["response_sha256"]
            query=parse_qs(urlparse(src["url"]).query);a,b=int(query["start"][0]),int(query["end"][0])
            native={row["time"]:[row[k] for k in ("time","open","high","low","close")]+[row.get("volume") or 0]
                    for row in json.loads(raw)["result"] if row["time"] in wanted}
            assert native=={t:r for t,r in data[src["symbol"]].items() if a<=t<=b}
    prod=raw_table(prefix+"production","production","1m",wanted,originals)
    arms=defaultdict(dict)
    for t in test:
        label,ds=signal(t,f,units);row=result["states"][str(t)]
        assert (label,t%86400 in accept)==(row["residual"],row["passed"])
        arms["long"][t]=dict.fromkeys(SYMS,1)
        if row["passed"]:arms["gated_long"][t]=arms["long"][t]
        if ds:
            arms["residual"][t]=ds
            if row["passed"]:
                arms["gated_residual"][t]=ds;arms["reverse_gated"][t]={k:-v for k,v in ds.items()}
    for venue,tape in (("demo",data),("production",prod)):
        meta=specs[venue+"_products"];report=result["venues"][venue];maxima=defaultdict(Counter)
        for t in test:
            pairs=[(tape["MARK:"+s].get(t),tape["MARK:"+s].get(t+600),units[s]) for s in SYMS]
            for group in ("all","pass" if t%86400 in accept else "outside"):
                vals=maxima[group];vals["clocks"]+=1
                if all(a and b for a,b,q in pairs):
                    vals["priced"]+=1
                    move=sum(abs(fractions(b[1])-fractions(a[1]))*q for a,b,q in pairs)
                    turn=sum((fractions(b[1])+fractions(a[1]))*q for a,b,q in pairs)
                    vals["base"]+=move*100000>turn*89;vals["stress"]+=move*200000>turn*267
        assert maxima==report["ceilings"]
        for name,arm in report["arms"].items():
            for walk in (False,True):
                audit_arm(arm["by_clock"],arms[name],tape,meta,arm["chronological" if walk else "standalone"],walk)
    print("Verified 720 earlier observations, 72 UTC offsets, all 720 held-out classifications, both venue ceilings and every standalone/chronological basket.")
    print("UTC passing slots:",[(k//3600,(k//60)%60) for k in sorted(accept)])


if __name__=="__main__":
    months=[v for v in sys.argv[1:] if v in ("07","08")]
    for period in months or [None]:
        main("--raw" in sys.argv,period)
