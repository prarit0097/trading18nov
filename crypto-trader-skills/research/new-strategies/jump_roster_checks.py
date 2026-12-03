"""Independent signal, subset, leverage, signed-risk and trade/mark path audit."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from hashlib import sha256
from itertools import combinations,product
from math import log
from pathlib import Path
from statistics import median
from urllib.parse import parse_qs,urlsplit
from zipfile import ZipFile
from io import BytesIO,TextIOWrapper
import csv
import gzip
import json
import sys

from btc_print_check_replay import leg,match

ROOT=Path(__file__).resolve().parent
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD","DOGEUSD")
EQ=D("136.80");DRAG=D(".00030")
DATES={"sep14_20":("2026-09-14",7),"oct12_18":("2026-10-12",7),
       "nov11_20":("2026-11-11",10),"nov22_dec01":("2026-11-22",10)}


def read(p):return json.loads(gzip.decompress(p.read_bytes()))
def sha(b):return sha256(b).hexdigest()
def dec(v):return D(str(v))
def tick(x,g,up):return (x/g).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*g


def signals(block,registry,originals):
    p=ROOT/registry["source"];assert sha(p.read_bytes())==registry["sha256"]
    doc=read(p);source=doc["blocks"][block] if "blocks" in doc else doc
    raw={s:{a[0]:a for a in vv} for s,vv in source["series"].items()}
    d,n=DATES[block];midnight=int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp())
    clocks=list(range(midnight+2100,midnight+n*86400,3600))
    assert [e["t"] for e in registry["rows"]]==clocks
    if originals:
        complete=defaultdict(dict)
        for receipt in source["receipts"]:
            cache=Path("F:/Trade-research-scratch/jump_recovery")
            url=receipt["url"];zip_bytes=gzip.decompress((cache/(sha(url.encode())+".gz")).read_bytes())
            check=gzip.decompress((cache/(sha((url+".CHECKSUM").encode())+".gz")).read_bytes())
            assert sha(zip_bytes)==receipt["sha256"]==check.decode().split()[0] and sha(check)==receipt["checksum_sha256"]
            with ZipFile(BytesIO(zip_bytes)) as z,z.open(z.namelist()[0]) as f,TextIOWrapper(f,encoding="utf8") as stream:
                for row in csv.reader(stream):
                    if row[0]=="open_time":continue
                    numerator=int(row[0]);scale=10**6 if numerator>=10**14 else 1000
                    t=numerator//scale
                    if clocks[0]-5100<=t<clocks[-1]-300:
                        assert t not in complete[receipt["symbol"]] and int(row[6])==(t+300)*scale-1
                        complete[receipt["symbol"]][t]=[t,float(row[1]),float(row[4]),float(row[7]),float(row[5])]
        assert raw==complete
    offers={}
    for t,published in zip(clocks,registry["rows"],strict=True):
        incomplete=False;qualified=Counter();retraced=Counter()
        for s in COINS[:4]:
            series=raw[s[:-3]];bars=[series.get(k) for k in range(t-5100,t-300,300)]
            if any(r is None or r[3]<=0 or r[4]<=0 for r in bars):incomplete=True;break
            old=bars[:12];jum=bars[12];end=bars[-1]
            assert jum[0]==t-1500 and end[0]+300==t-300
            j=log(jum[2]/jum[1])
            if abs(j)<=max(.00178,median(abs(log(r[2]/r[1])) for r in old)) or jum[3]<=median(r[3] for r in old):continue
            d=1 if j>0 else -1;qualified[d]+=1
            mid=(jum[2]*jum[1])**.5
            retraced[d]+=(end[2]<=mid if d==1 else end[2]>=mid)
        d=next((i for i in (-1,1) if qualified[i]>=3),None)
        state="missing_input" if incomplete else "no_majority_jump" if d is None else "signal" if retraced[d]>=3 else "insufficient_recovery"
        side=-d if state=="signal" else None
        assert (state,side)==(published["status"],published["side"])
        if side:offers[t]=side
    return offers


def coverage(t,market,meta,cov):
    out={}
    for s in COINS:
        p=meta[s];bars=[market["5m"][s][k] for k in range(t-7200,t,300) if k in market["5m"][s]]
        previous=market["1m"][s].get(t-60);v=previous[5] if previous else None
        assert all(k[5]>=0 for k in bars)
        turnover=sum(dec(r[4])*dec(r[5])*dec(p["contract_value"]) for r in bars) if len(bars)==24 else None
        why=[]
        if (p["state"],p["trading_status"])!=("live","operational"):why.append("metadata_inactive_at_capture")
        if len(bars)<24:why.append("missing_five_minute_row")
        if turnover==0:why.append("zero_turnover")
        if v is None:why.append("missing_prior_minute")
        elif v==0:why.append("zero_prior_volume")
        c=cov[s];assert c["five_rows"]==len(bars) and c["zero_five_rows"]==sum(r[5]==0 for r in bars)
        assert (v,why)==(c["prior_volume"],c["reasons"]) and (D(c["turnover_usd"]) if c["turnover_usd"] is not None else None)==turnover
        if not why:out[s]=(turnover,dec(previous[4]))
    return out


def budget(active,meta,cash,loss,universe):
    legs={};rejected=set()
    for s,(turn,price) in active.items():
        if s not in universe:continue
        p=meta[s];qty=3*D(p["contract_value"]);g=D(p["tick_size"])
        assert p["contract_type"]=="perpetual_futures" and p["notional_type"]=="vanilla" and not p["is_quanto"]
        assert p["underlying_asset"]==p["contract_unit_currency"]==s[:-3] and p["quoting_asset"]==p["settling_asset"]=="USD"
        limit=tick(price*(1+DRAG),g,True)+10*g
        stop=tick(limit*D(".99"),g,False);target=tick(limit+2*(limit-stop),g,True)
        rate=max(D(".001"),D(p["taker_commission_rate"])*D("1.18")+D(".0001"))
        buffer=(limit+target)*qty*rate;risk=(limit-stop)*qty+buffer+D(".50");notional=qty*limit
        if risk>10 or loss+risk>30 or notional/5+buffer>cash*D(".8"):rejected.add(s);continue
        legs[s]=(turn,limit,qty,rate,buffer,risk,notional)
    rank=sorted(legs,key=lambda s:(-legs[s][0],s));floor=None
    if len(rank)<4:return rank,rejected,None,None,None,"insufficient_distinct_coins"
    options=sorted(product((1,2,5),repeat=4),key=lambda a:(sum(a),a))
    for roster in combinations(rank,4):
        risk=sum(legs[s][5] for s in roster)
        if loss+risk>30:continue
        lowest=sum(legs[s][6]/5+legs[s][4] for s in roster)
        floor=min(floor,lowest) if floor is not None else lowest
        for lev in options:
            need=sum(legs[s][6]/v+legs[s][4] for s,v in zip(roster,lev))
            if need<=cash*D(".8"):
                return rank,rejected,list(roster),dict(zip(roster,lev)),legs,"planned"
    return rank,rejected,None,None,floor,"budget_blocked"


def signed(prices,lev,d,meta,cash,loss):
    gross=D(0);risk=D(0)
    for s,a in prices.items():
        p=meta[s];g=D(p["tick_size"]);qty=3*D(p["contract_value"])
        stop=tick(a*(1-D(".01")*d),g,d<0);target=tick(a*(1+D(".02")*d),g,d>0)
        turn=(a+max(stop,target))*qty
        fee=turn*max(D(".001"),D(p["taker_commission_rate"])*D("1.18")+D(".0001"))
        planned=abs(a-stop)*qty+fee+turn*DRAG+D(".50")
        if planned>10:return None
        risk+=planned;gross+=a*qty/lev[s]+fee
    return (float(risk),float(gross)) if risk+loss<=30 and gross<=cash*D(".8") else None


def verify_path(t,d,roster,lev,legs,meta,one,cash,loss,r):
    if not roster:return
    assert roster==r["roster"] and lev==r["leverages"] and d==r["direction"]
    for key,prices in (("pre_reserve",{s:legs[s][1] for s in roster}),
                       ("opening_reserve",{s:dec(one[s][t][1]) for s in roster if t in one[s] and one[s][t][5]>=3})):
        if len(prices)!=4:assert r["status"]=="entry_insufficient";return
        check=signed(prices,lev,d,meta,cash,loss)
        if check is None:assert r["status"]==("signed_plan_veto" if key=="pre_reserve" else "opening_reserve_veto");return
        match(check[0],r[key]["planned_loss"]);match(check[1],r[key]["margin"])
    actuals=[]
    for s in roster:
        status,q=leg(one,meta[s],s,t,d);w=r["legs"][s]
        if status=="less_than_three_exit_minute_contracts":status="less_than_three_exit_contracts"
        assert status==w["status"]
        if q:
            assert 0<q["exit_evidence_clock"]-t<=600 and t//3600==q["exit_evidence_clock"]//3600
            assert q["reason"]==w["reason"] and q["exit_evidence_clock"]==w["exit_evidence_clock"]
            for k in ("entry","exit","gross","fee","drag","net"):match(q[k],w[k])
            actuals.append(q)
    if len(actuals)<4:assert r["status"]=="unknown_exit";return
    assert r["status"]=="settled"
    for k in ("gross","fee","drag","net"):match(sum(v[k] for v in actuals),r[k])
    match(r["gross"]-1.5*(r["fee"]+r["drag"]),r["stress"])


def summary(records,expected):
    closed=[q for q in records if q["status"]=="settled"]
    assert Counter(q["status"] for q in records)==expected["counts"] and len(records)==expected["offers"]
    assert len(closed)==expected["n"] and sum(q["net"]>0 for q in closed)==expected["wins"]
    for k in ("gross","fee","drag","net","stress"):match(sum(q[k] for q in closed) if closed else None,expected[k])


def main(originals):
    m=read(ROOT/"jump_roster_delta.json.gz");src=read(ROOT/"jump_roster_signals.json.gz");out=read(ROOT/"jump_roster_results.json.gz")
    for k,name in (("source_sha256","jump_roster_signals.json.gz"),("market_sha256","jump_roster_delta.json.gz")):
        assert out[k]==sha((ROOT/name).read_bytes())
    assert out["protocol"]==m["protocol"]==src["protocol"]==sha((ROOT/"jump_roster_protocol.md").read_bytes().replace(b"\r\n",b"\n"))
    if originals:
        for source in m["receipts"]:
            cache=Path("F:/Trade-research-scratch/jump_roster")/(sha(source["url"].encode())+".gz")
            body=gzip.decompress(cache.read_bytes());assert sha(body)==source["sha256"]
            v=source["venue"];s=source["symbol"];freq=source["resolution"];rows=json.loads(body)["result"]
            if freq=="product":
                meta=m["products"][v][s]
                for k,val in meta.items():assert val==(rows[k]["symbol"] if k in ("underlying_asset","quoting_asset","settling_asset") else rows[k])
            else:
                query=parse_qs(urlsplit(source["url"]).query)
                lo,hi=(int(query[k][0]) for k in ("start","end"));possible=set()
                for b in src["blocks"].values():
                    for e in b["rows"]:
                        if e["side"] is None:continue
                        t=e["t"];possible.update(range(t-7200,t,300) if freq=="5m" else range(t,t+600,60) if s.startswith("MARK:") else range(t-60,t+601,60))
                expected={q["time"]:[q[k] for k in ("time","open","high","low","close")]+[q.get("volume")] for q in rows if q["time"] in possible}
                actual={r[0]:r for r in m["series"][v][freq][s] if lo<=r[0]<=hi}
                assert len(rows)==source["raw_count"] and expected==actual
    for label,registry in src["blocks"].items():
        offered=signals(label,registry,originals);block=out["blocks"][label]
        assert block["clocks"]==len(registry["rows"]) and block["counts"]==Counter(r["status"] for r in registry["rows"])
        for venue,report in block["venues"].items():
            market={f:{s:{r[0]:r for r in rows} for s,rows in data.items()} for f,data in m["series"][venue].items()}
            meta=m["products"][venue];one=market["1m"]
            events=report["events"]
            assert [(q["t"],q["side"]) for q in events]==list(offered.items());states={}
            for e in events:
                t=e["t"];assert t%3600==2100
                active=coverage(t,market,meta,e["coverage"])
                for mode in ("standalone","accounts"):
                    for name,r in e[mode].items():
                        scope,policy=name.split("_");d={"candidate":e["side"],"reverse":-e["side"],"long":1}[policy]
                        acc=states.setdefault(name,[EQ,EQ,D(0),defaultdict(D),False]);day=(t+19800)//86400
                        if mode=="accounts" and acc[4]:assert r["status"]=="suspended";continue
                        cash,loss=(acc[0],acc[3][day]) if mode=="accounts" else (EQ,D(0))
                        rank,reject,chosen,lev,info,status=budget(active,meta,cash,loss,COINS if scope=="five" else COINS[:4])
                        assert rank==r["ranked"] and reject==set(r["rejected"]) and status==r["planner"]
                        if chosen:verify_path(t,d,chosen,lev,info,meta,one,cash,loss,r)
                        else:
                            assert r["status"]==status
                            if info is not None:match(float(info),float(r["margin_floor"]))
                        if mode=="accounts" and r["status"]=="unknown_exit":acc[4]=True
                        if mode=="accounts" and r["status"]=="settled":
                            acc[0]+=dec(r["net"]);acc[1]=max(acc[:2]);acc[2]=max(acc[2],acc[1]-acc[0])
                            for v in r["legs"].values():acc[3][(v["exit_evidence_clock"]+19800)//86400]+=max(D(0),-dec(v["net"]))
            for arm,base in report["standalone"].items():
                for mode in ("standalone","accounts"):summary([r[mode][arm] for r in events],report[mode][arm])
                acc=states.get(arm,[EQ,EQ,D(0),{},False]);w=report["accounts"][arm]
                match(None if acc[4] else float(acc[0]-EQ),w["terminal_net"]);match(None if acc[4] else float(acc[2]),w["terminal_drawdown"])
                common=[r for r in events if r["standalone"][arm]["status"]==r["standalone"]["five_candidate"]["status"]=="settled"]
                paired=report["matched"][arm];assert paired["n"]==len(common) and paired["dates"]==len({e["t"]//86400 for e in common})
                for a,k in (("candidate","five_candidate"),("control",arm)):summary([e["standalone"][k] for e in common],paired[a])
            print(label,venue,len(events),"offers;",report["standalone"]["five_candidate"]["n"],"complete /",report["standalone"]["five_candidate"]["wins"],"wins /",report["standalone"]["five_candidate"]["net"],"net")
    eligible=[]
    for label in ("nov11_20","nov22_dec01"):
        for venue,rep in out["blocks"][label]["venues"].items():
            q=rep["matched"]["five_candidate"];s=q["candidate"];other=[rep["matched"][k] for k in ("five_long","five_reverse")]
            eligible.append(q["n"]>=10 and q["dates"]>=3 and s["net"]>0 and s["stress"]>0 and
                            all(p["n"]>0 and p["candidate"]["net"]>p["control"]["net"] for p in other))
    assert out["qualifies"]==all(eligible) and out["orders"]==0 and out["verified_actual_net"] is None


if __name__=="__main__":main("--raw" in sys.argv)
