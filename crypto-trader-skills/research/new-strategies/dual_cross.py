"""Quote-currency cross-rate dislocation with fixed-quantity convergence bounds."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import csv,io,math,sys

from basket_replay import CASH,DRAG,reserve
from crypto_skills.delta_plan import plan_batch
from jump_roster import stats
from round6_inputs import fetch
from seasonal_room import read,save
from peer_public_capture import source_job
from residual_minute import leg
import alt_public_capture as transport

ROOT=Path(__file__).resolve().parent;CACHE=Path("F:/Trade-research-scratch/dual-cross")
SPEC="29de937a0668a8d5211bde3058c50903bff9df71dda2cda679073a16e3524129"
BLOCKS={"july":"2026-07-11","august":"2026-08-11","november":"2026-11-22"}
PAIRS={"DOGEBTC":("DOGEUSD","BTCUSD"),"SOLETH":("SOLUSD","ETHUSD")}
Q={s:D(q) for s,q in (("DOGEUSD","300"),("BTCUSD",".003"),("SOLUSD","3"),("ETHUSD",".03"))}
FEED={"demo":"https://cdn-ind.testnet.deltaex.org/v2/","production":"https://api.india.delta.exchange/v2/"}
PRODUCTS=ROOT/"jump_roster_delta.json.gz"
OUT=ROOT/"dual_cross_results.json.gz"


def digest(p):return sha256(p.read_bytes()).hexdigest()


def date(t):return datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%d")


def grid(k):
    start=int(datetime.fromisoformat(BLOCKS[k]).replace(tzinfo=timezone.utc).timestamp())
    return [start+h*3600+60*m for h in range(240) for m in (5,20,35)]


def spot(job):
    sym,day,stamps=job;dt=date(day*86400);name=f"{sym}-1m-{dt}.zip"
    folder=CACHE/"spot";folder.mkdir(parents=True,exist_ok=True)
    url=f"https://data.binance.vision/data/spot/daily/klines/{sym}/1m/{name}"
    info=fetch((folder,url));rows=[]
    if info["status"]=="verified":
        with ZipFile(folder/name) as z:
            file,=z.namelist()
            with z.open(file) as f:
                for r in csv.reader(io.TextIOWrapper(f,encoding="utf8")):
                    if not r[0].isdigit():continue
                    t=int(r[0])//10**6
                    assert t%60==0 and int(r[0])==t*10**6 and int(r[6])==(t+60)*10**6-1
                    if t in stamps:
                        assert 0<D(r[3])<=D(r[4])<=D(r[2]) and D(r[7])>=0
                        rows.append([t,r[2],r[3],r[4],r[7]])
        assert len(rows)==len({r[0] for r in rows})
    return dict(info,symbol=sym,day=day,rows=rows)


def srcpath(k):return ROOT/f"dual_cross_{k}_discovery.json.gz"


def marketpath(k,v):return ROOT/f"dual_cross_{k}_{v}_prices.json.gz"


def native(venue,stamps,names):
    transport.API=FEED[venue];transport.CACHE=CACHE/venue;transport.CACHE.mkdir(parents=True,exist_ok=True)
    daily=defaultdict(set)
    for u in stamps:daily[u//86400].add(u)
    jobs=[(s,"1m",ss) for _,ss in sorted(daily.items()) for s in names]
    with ThreadPoolExecutor(6) as pool:return list(pool.map(source_job,jobs))


def capture(k):
    f=srcpath(k)
    if f.exists():return
    stamps={t-120 for t in grid(k)}
    jobs=[(s,d,{u for u in stamps if u//86400==d}) for d in sorted({u//86400 for u in stamps}) for s in PAIRS]
    with ThreadPoolExecutor(5) as w:spotdocs=list(w.map(spot,jobs))
    venues={v:native(v,stamps,Q) for v in FEED}
    save(f,dict(protocol=SPEC,spot=spotdocs,venues=venues))


def index(pages):
    out=defaultdict(dict)
    for p in pages:
        rs={r[0]:r for r in p["rows"]}
        assert len(rs)==len(p["rows"]) and not out[p["symbol"]].keys()&rs.keys()
        out[p["symbol"]].update(rs)
    return out


def classify(t,ext,own):
    u=t-120
    if any(u not in ext[s] for s in PAIRS):return "missing_cross_bar",None
    if any(D(ext[s][u][4])<=0 for s in PAIRS):return "inactive_cross",None
    if any(u not in own[s] for s in Q):return "missing_native_trade",None
    if any(own[s][u][5]<3 for s in Q):return "thin_native_trade",None
    side={};pairs={};gross=cost=D(0)
    for s,(a,b) in PAIRS.items():
        _,H,L,mid,_=ext[s][u];h,l=D(H),D(L)
        ah,al,bh,bl=[D(str(z)) for z in (own[a][u][2],own[a][u][3],own[b][u][2],own[b][u][3])]
        if al>h*bh:g=al-h*bh;side[a]=-1
        elif ah<l*bl:g=l*bl-ah;side[a]=1
        else:return "cross_ranges_overlap",None
        side[b]=-side[a]
        p=g*min(Q[a],Q[b]/h);fee=D(".001335")*(Q[a]*(ah+max(ah,h*bh))+Q[b]*(bh+max(bh,ah/l)))
        gross+=p;cost+=fee;pairs[s]=dict(sign_A=side[a],direct_close=mid,bound_usd=str(p),stress_cost=str(fee))
    e=dict(t=t,sides=side,pairs=pairs,gross_bound_usd=str(gross),cost_bound_usd=str(cost),fraction=str(gross/cost))
    return ("offered" if gross>cost else "below_stress_cost"),e


def attempt(t,sides,h,p,cash,loss):
    last={s:h[s].get(t-60) for s in Q}
    if any(r is None or r["volume"]<=0 for r in last.values()):return dict(status="inactive_prior")
    markets=[];px={s:D(str(r["close"])) for s,r in last.items()}
    for s,r in last.items():
        price=px[s];prod=p[s]
        tick=dict(product_id=prod["id"],timestamp=t*10**6,turnover_usd=str(price*D(prod["contract_value"])*r["volume"]),
                  quotes=dict(best_bid=str(price*(1-DRAG)),best_ask=str(price*(1+DRAG))))
        markets.append((prod,tick,dict(side=sides[s])))
    draft=plan_batch(markets,t,cash,loss,contracts=3)
    if draft["status"]!="planned":return dict(status=draft["status"])
    orders=draft["entries"];assert set(Q)=={o["symbol"] for o in orders} and all(D(o["quantity"])==Q[o["symbol"]] for o in orders)
    padded={o["symbol"]:max(px[o["symbol"]],D(o["limit"])) for o in orders}
    if reserve(orders,padded,sides,p,cash,loss) is None:return dict(status="signed_planning_veto")
    if any(t not in h[s] or h[s][t]["volume"]<3 for s in Q):return dict(status="entry_insufficient")
    opening=reserve(orders,{s:D(str(h[s][t]["open"])) for s in Q},sides,p,cash,loss)
    if opening is None:return dict(status="opening_reserve_veto")
    legs={}
    for s,d in sides.items():
        r=leg(t,h[s],h["MARK:"+s],d,p[s],True)
        if r["status"]=="modeled" and h[s][r["exit_evidence_clock"]]["volume"]<3:r={"status":"insufficient_exit_volume"}
        legs[s]=r
    row=dict(legs=legs,reserve=opening)
    if any(r["status"]!="modeled" for r in legs.values()):return dict(row,status="unknown_exit")
    pn={k:math.fsum(r[k] for r in legs.values()) for k in ("gross","fee","drag","net")}
    return dict(row,status="settled",**pn,stress=pn["gross"]-1.5*(pn["fee"]+pn["drag"]))


def benchmark(t,sides,h,e):
    marks={s:(h["MARK:"+s].get(t),h["MARK:"+s].get(t+600)) for s in Q}
    if any(not all(bars) for bars in marks.values()):return None
    px={s:[D(str(z["open"])) for z in bars] for s,bars in marks.items()};gross=cost=D(0)
    for s,(a,b) in px.items():gross+=Q[s]*sides[s]*(b-a);cost+=Q[s]*D(".00089")*(a+b)
    distance={}
    for name,(a,b) in PAIRS.items():
        ref=D(e["pairs"][name]["direct_close"])
        distance[name]=[float(abs(px[a][i]/px[b][i]/ref-1)*10000) for i in (0,1)]
    return dict(gross=float(gross),net=float(gross-cost),distance_to_frozen_spot_bp=distance)


def replay(events,h,meta):
    summary={}
    for arm in ("candidate","reverse","long"):
        stand=[];walk=[];mark=[];cash=peak=CASH;dd=D(0);daily=defaultdict(D);unknown=False;busy=0
        for e in events:
            t=e["t"];d={s:(a if arm=="candidate" else -a if arm=="reverse" else 1) for s,a in e["sides"].items()}
            mark.append(benchmark(t,d,h,e));solo=attempt(t,d,h,meta,CASH,D(0));stand.append(solo)
            if unknown:w=dict(status="suspended")
            elif t<busy:w=dict(status="overlap")
            else:w=attempt(t,d,h,meta,cash,daily[(t+19800)//86400])
            walk.append(w)
            if w["status"]=="unknown_exit":unknown=True
            if w["status"]=="settled":
                cash+=D(str(w["net"]));peak=max(peak,cash);dd=max(dd,peak-cash);busy=max(r["exit_evidence_clock"] for r in w["legs"].values())
                for r in w["legs"].values():daily[(r["exit_evidence_clock"]+19800)//86400]+=max(D(0),-D(str(r["net"])))
        summary[arm]=dict(standalone=stand,walk=walk,marks=mark,stats=stats(stand),account=dict(stats(walk),
                        terminal_net=None if unknown else float(cash-CASH),terminal_dd=None if unknown else float(dd),partial_dd=float(dd)))
    return summary


def run(fetch):
    assert sha256((ROOT/"dual_cross_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    terms=read(PRODUCTS)["products"];out=dict(protocol=SPEC,product_source_sha256=digest(PRODUCTS),blocks={},orders=0)
    for k in BLOCKS:
        if fetch:capture(k)
        src=read(srcpath(k));assert src["protocol"]==SPEC;ext=index(src["spot"])
        block=dict(native_source_sha256=digest(srcpath(k)),venues={});out["blocks"][k]=block
        for v in FEED:
            own=index(src["venues"][v]);states=Counter();events=[];disjoint=[]
            for t in grid(k):
                st,e=classify(t,ext,own);states[st]+=1
                if e:disjoint.append(e)
                if st=="offered":events.append(e)
            print(k,v,states,"offers",len(events),flush=True)
            window={u for e in events for u in range(e["t"]-60,e["t"]+601,60)}
            f=marketpath(k,v)
            if fetch and not f.exists():save(f,dict(spec=SPEC,source_sha256=digest(srcpath(k)),offers=[e["t"] for e in events],pages=native(v,window,[*Q,*("MARK:"+s for s in Q)])))
            m=read(f);assert m["offers"]==[e["t"] for e in events] and m["source_sha256"]==digest(srcpath(k))
            h=defaultdict(dict)
            for s,rows in index(m["pages"]).items():h[s]={t:dict(zip(("time","open","high","low","close","volume"),r)) for t,r in rows.items()}
            meta={s:{**p,**{x:{"symbol":p[x]} for x in ("underlying_asset","quoting_asset","settling_asset")}} for s,p in terms[v].items()}
            for s in Q:assert 3*D(meta[s]["contract_value"])==Q[s]
            projections=replay(events,h,meta)
            block["venues"][v]=dict(counts=states,offered=[e["t"] for e in events],disjoint=disjoint,market_sha256=digest(f),policies=projections)
    save(OUT,out)


if __name__=="__main__":run("--capture" in sys.argv)
