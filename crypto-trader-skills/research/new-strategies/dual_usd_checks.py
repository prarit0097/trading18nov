"""Independent replay of two-USD-source classification and non-executable mark controls."""
from collections import Counter
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parent
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
Q=dict(zip(COINS,map(D,(".003",".03","3","3"))))
BLOCKS={"nov11_20":("2026-11-11","2026-11-21"),"nov22_dec01":("2026-11-22","2026-12-02")}


def unix(s):return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp())
def index(raw):
    rows={r[0]:r for r in raw}
    assert len(rows)==len(raw)
    return rows


def load(name,pin):
    buf=(ROOT/name).read_bytes();assert sha256(buf).hexdigest()==pin
    return json.loads(gzip.decompress(buf),parse_float=D)


def verify_sources(spot,markets):
    # Inspect the original exchange responses in scratch, separately from the packaged inputs.
    spot_cache=Path("F:/Trade-research-scratch/dual-usd")
    ext_cache=Path("F:/Trade-research-scratch/crosslead_v2")
    manifests=json.loads((ROOT/"crosslead_v2_manifest.json").read_bytes())
    registered=json.loads((ROOT/"dual_usd_results.json").read_bytes())
    pages=0
    for source in spot["sources"]:
        u=urlparse(source["url"]);assert u.netloc=="api.exchange.coinbase.com"
        asset=u.path.split("/")[2];a,b=source["start"],source["end"]
        packet=(spot_cache/f"{asset}-{a}-{b}.json").read_bytes()
        assert sha256(packet).hexdigest()==source["sha256"]
        label=next(k for k,period in BLOCKS.items() if unix(period[0])-3600<=a<unix(period[1]))
        subset=[r for r in spot["blocks"][label][asset] if a<=r[0]<b]
        raw=json.loads(packet,parse_float=D)
        assert sorted([r[0],r[4],r[5]] for r in raw if a<=r[0]<b)==subset and len(subset)==source["rows"]
        pages+=1
    archives=0
    for label,_ in BLOCKS.items():
        sparse=markets[label]
        a,b=(unix(k) for k in BLOCKS[label])
        clocks=[h+offset for h in range(a,b,3600) for offset in (300,1200,2100)]
        feature={t-u for t in clocks for u in range(360,2161,300)}
        execution={k for event in registered["blocks"][label]["events"] for k in range(event["t"]-60,event["t"]+601,60)}
        look={**{"BIN:"+s:index(v) for s,v in sparse["external"].items()},
              **{s:index(v) for s,v in sparse["delta"].items()}}
        for meta in manifests[label]:
            packet=(ext_cache/meta["file"]).read_bytes();assert sha256(packet).hexdigest()==meta["sha256"]
            data=json.loads(gzip.decompress(packet),parse_float=D);archives+=1
            for key,series in data.items():
                indexed=index(series)
                wanted=feature if key.startswith("BIN:") else feature|execution
                assert {k:v for k,v in indexed.items() if k in wanted}=={
                    k:v for k,v in look[key].items() if meta["start"]<=k<meta["end"]}
    return pages,archives


def classify(t,cb,bn,delta):
    # Use seven closing boundaries directly, then map each close to its two exchange opening labels.
    close_times=[t-i*300 for i in range(7,0,-1)]
    assert len(close_times)==7 and close_times[-1]==t-300
    issues=[];side={};targets={};last={}
    for symbol in COINS:
        spot_key=symbol[:-3]+"-USD"
        fiat=[];perp_usd=[];mark=[];incomplete=False
        for close in close_times:
            a=cb[spot_key].get(close-300);f=cb["USDT-USD"].get(close-300)
            v=bn[symbol].get(close-60);m=delta["MARK:"+symbol].get(close-60)
            if not a or not f or min(a[2],f[2])<=0 or not v or not m:
                incomplete=True;break
            # USD per coin = USDT per coin times USD per USDT.
            fiat.append(a[1]);perp_usd.append(v[2]*f[1]);mark.append(m[4])
            assert min(fiat[-1],perp_usd[-1],mark[-1])>0
        if incomplete:issues.append("missing_reference");continue
        last_bar=delta[symbol].get(close_times[-1]-60)
        if not last_bar or last_bar[5]<=0:issues.append("inactive_feature_close");continue
        last[symbol]=last_bar[4]
        def rescale(series):
            prior=sorted(mark[i]/series[i] for i in range(6))
            return series[-1]*(prior[2]+prior[3])/2
        a=rescale(fiat);b=rescale(perp_usd)
        if min(a,b)>last[symbol]:side[symbol]=1;targets[symbol]=min(a,b)
        elif max(a,b)<last[symbol]:side[symbol]=-1;targets[symbol]=max(a,b)
        else:issues.append("reference_disagreement")
    if issues:return issues[0],None,set(issues)
    value=sum(Q[s]*abs(targets[s]-last[s]) for s in COINS)/2
    hurdle=sum(Q[s]*last[s] for s in COINS)*D(".00267")
    return ("signal",(side,targets),set()) if value>hurdle else ("cost",None,{"cost"})


def repricing(t,raw,targets,sides):
    # These eight proposals either fail the first gate or reach the final repricing gate.
    # Independent budget checks below establish the sole final-veto case.
    priors={s:raw[s].get(t-60) for s in COINS}
    inactive=[s for s,v in priors.items() if v is None or v[5]<=0]
    if inactive:return dict(status="inactive_prior",inactive=inactive)
    assert all(raw[s].get(t) and raw[s][t][5]>=3 for s in COINS)
    from basket_replay import PRODUCTS,CASH,plan,reserve
    fields=("time","open","high","low","close","volume")
    products=json.loads(PRODUCTS.read_bytes())["products"]
    history={s:[dict(zip(fields,row))] for s,row in priors.items()}
    planned=plan(history,sides,t,products,CASH,D(0));assert planned
    opening={s:raw[s][t][1] for s in COINS}
    margin=reserve(planned[0],opening,sides,products,CASH,D(0));assert margin
    surplus=sum(Q[s]*sides[s]*(targets[s]-opening[s]) for s in COINS)/2
    threshold=D(".00267")*sum(Q[s]*opening[s] for s in COINS)
    crossed=[s for s in COINS if sides[s]*(targets[s]-opening[s])<=0]
    assert surplus<=threshold or crossed
    return dict(status="entry_cost_or_direction_veto",projected=str(surplus),threshold=str(threshold),crossed=crossed,budget=margin)


def marks(t,raw,side):
    arm={}
    for name,signs in (("candidate",side),("reversed",{s:-d for s,d in side.items()}),("all_long",dict.fromkeys(COINS,1))):
        gross=turnover=D(0)
        for s in COINS:
            first,last=(raw["MARK:"+s][u][1] for u in (t,t+600))
            gross+=Q[s]*(last-first)*signs[s];turnover+=Q[s]*(last+first)
        arm[name]=gross-turnover*D(".00089")
    return arm


def audit(with_raw):
    reported=json.loads((ROOT/"dual_usd_results.json").read_bytes(),parse_float=D)
    spot=load("dual_usd_spot.json.gz",reported["spot_sha256"]);markets=load("dual_usd_inputs.json.gz",reported["market_sha256"])
    if with_raw:print("independently verified Coinbase pages / original Binance-Delta archive chunks",verify_sources(spot,markets))
    output={}
    for label,(a,b) in BLOCKS.items():
        saved=reported["blocks"][label]
        delta={s:index(v) for s,v in markets[label]["delta"].items()}
        bn={s:index(v) for s,v in markets[label]["external"].items()}
        cb={s:index(v) for s,v in spot["blocks"][label].items()}
        times=[h+offset for h in range(unix(a),unix(b),3600) for offset in (300,1200,2100)]
        stats=Counter();coexisting=Counter();events=[];actual={r["t"]:r for r in saved["events"]}
        for t in times:
            label_state,proposal,all_issues=classify(t,cb,bn,delta);stats[label_state]+=1;coexisting.update(all_issues)
            if not proposal:assert t not in actual;continue
            side,refs=proposal;given=actual[t]
            assert side==given["sides"] and all(abs(refs[s]-D(v))<D("1e-20") for s,v in given["targets"].items())
            gate=repricing(t,delta,refs,side)
            assert given["account"]["status"]==given["standalone"]["status"]==gate["status"]
            arm=marks(t,delta,side);assert abs(arm["candidate"]-given["mark"])<D("1e-10")
            events.append(dict(t=t,entry=gate,marks={k:str(v) for k,v in arm.items()}))
        assert dict(stats)==saved["counts"] and len(times)==saved["scheduled"]==720
        assert len(events)==len(actual)==saved["marked"]
        totals={k:dict(net=str(sum(D(r["marks"][k]) for r in events)),positive=sum(D(r["marks"][k])>0 for r in events))
                for k in ("candidate","reversed","all_long")}
        assert abs(D(totals["candidate"]["net"])-saved["net_marks"])<D("1e-10")
        output[label]=dict(classifications=stats,nonexclusive_issues=coexisting,events=events,conditional_marks=totals)
    return output


if __name__=="__main__":
    output=audit("--sources" in sys.argv)
    path=ROOT/"dual_usd_checks_results.json"
    if "--publish" in sys.argv:path.write_text(json.dumps(output,indent=2,allow_nan=False)+"\n",encoding="utf8")
    else:assert json.loads(path.read_bytes())==output
    print([(k,v["classifications"],v["conditional_marks"]) for k,v in output.items()])
