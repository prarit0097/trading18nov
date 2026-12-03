"""Original-source #1961 reversal-to-weighted-basis replay."""
from collections import Counter
from decimal import Decimal as D,ROUND_CEILING,ROUND_FLOOR
from hashlib import sha256
from pathlib import Path
from types import FunctionType
from tempfile import TemporaryDirectory
import json,sys,gzip

SRC=Path(__file__).resolve().parent
REPO=SRC.parents[1]
HERE=Path("F:/Trade-research-scratch/avg-basis-transfer")
sys.path[:0]=[str(SRC),str(REPO)]
import grid_release as broker
from runner_tranche import bars
from rolloff import archives
from openlot_802_transfer import evaluate
from residual_minute import leg
from holdout_calendar import COINS,utc_date
from basket_replay import levels


def prepare(run_dir):
    broker.SCRATCH=run_dir
    text=(SRC.parent/"delta_pinets_worker.mjs").read_text(encoding="utf8")
    observed='''for(const r of [...state.closedtrades,...state.opentrades]){
        lots.push([r.entry_time/1000,r.entry_id,Math.sign(r.size),Math.abs(r.size),r.entry_price,
            r.exit_time==null?null:r.exit_time/1000]);
      }
      '''
    for a,b in (("const sample = [];","const sample=[];const lots=[];"),
                ("for (const row of state.opentrades) {",observed+"for (const row of state.opentrades) {"),
                ("return { sample, unresolved };","return { sample, unresolved, lots };")):
        assert text.count(a)==1;text=text.replace(a,b)
    a=text.index("        results.push(summarize(item, period");b=text.index("      }",a)
    text=text[:a]+"        results.push({period,BTCUSD:btc.lots,ETHUSD:eth.lots});\n"+text[b:]
    runner=run_dir/"worker.mjs";runner.write_text(text,encoding="utf8")
    ref,kind=broker.catalogue()[1961,"BTCUSD","Reference"]
    items=broker.load(broker.DEFAULT.parent/"openlot-census/Delta15-jobs.json")
    item=next(x for x in items if x["id"]==1961)
    assert item["code"]==broker.prepare_code(broker.public_text(broker.DEFAULT,ref),ref,kind)
    jobs=run_dir/"jobs.json";jobs.write_text(json.dumps([item]),encoding="utf8")
    engine=broker.DEFAULT/"node_modules/pinets/dist/pinets.min.es.js"
    assert sha256(engine.read_bytes()).hexdigest()==broker.load(SRC/"openlot_census_entries.json.gz")["engine"]
    return runner,engine,jobs


def open_add(rows,ts,current,segment_start,prefix=False):
    openlots=[r for r in rows if segment_start<=r[0]<=ts and (r[5] is None or not prefix and r[5]>ts)]
    adds=[r for r in openlots if r[1] in ("AvgL","AvgS") and r[0]==ts]
    if not adds:return "no_new_open_add",None
    if len(openlots)!=2 or len(adds)!=1:return "unpaired_add",None
    add=adds[0];base=next(x for x in openlots if x!=add);side=add[2]
    if base[1]!=("Long" if side==1 else "Short") or add[1]!=("AvgL" if side==1 else "AvgS") or base[2]!=side or base[3]!=add[3] or base[0]>=ts:
        return "unsuitable_base",None
    price=D(str(current));basis=(D(str(add[4]))+D(str(base[4])))/2
    return "paired",dict(base=base[:5],add=add[:5],side=side,p=str(price),basis=str(basis),
        segment_start=segment_start,room=str(side*(basis-price)),stress_price=str((basis+price)*D(".001335")))


def alternate(e,tape,meta,v,prior):
    if prior["status"] not in ("modeled","unresolved_exit"):return dict(status="not_admitted")
    t=e["t"];side=next(iter(e["sides"].values()));result={};touch={}
    for s in COINS:
        trade={k:r for k,r in tape[v,"1m",s].items() if t<=k<=t+600 and r["volume"]>=3}
        mark=tape[v,"1m","MARK:"+s]
        if s not in e["anchors"]:
            result[s]=leg(t,trade,mark,side,meta[s],True);continue
        basis=D(e["anchors"][s]["basis"]);tick=D(meta[s]["tick_size"])
        target=(basis/tick).to_integral_value(rounding=ROUND_CEILING if side>0 else ROUND_FLOOR)*tick
        if t not in trade:return dict(status="missing_entry")
        if side*(target-D(str(trade[t]["open"])))<=0:return dict(status="basis_already_crossed_at_entry")
        moves=[mark.get(u) for u in range(t,t+600,60)]
        touch[s]=None if not all(moves) else any(side*(D(str(r["high" if side>0 else "low"]))-basis)>=0 for r in moves)
        def level(p,k,ds):
            st,tp=levels(p,k,ds);return st,(min(tp,target) if ds==1 else max(tp,target))
        ranged=FunctionType(leg.__code__,leg.__globals__|{"levels":level})
        result[s]=ranged(t,trade,mark,side,meta[s],True)
    if not all(r["status"]=="modeled" for r in result.values()):return dict(status="unknown_exit",legs=result,touch=touch)
    gross,fee,drag=(sum(r[k] for r in result.values()) for k in ("gross","fee","drag"))
    return dict(status="modeled",touch=touch,legs=result,gross=gross,fee=fee,drag=drag,net=gross-fee-drag,stress=gross-1.5*(fee+drag))


def replay(run_dir):
    deps=prepare(run_dir);out={}
    meta=broker.load(SRC/"openlot_802_market.json.gz")["products"]
    for label,day,prod in (("july","2026-07-11","seasonal_room_07_production.json.gz"),
                           ("november","2026-11-22","seasonal_room_production.json.gz")):
        tape,hashes=archives(label,prod);start=utc_date(day)
        window={s:bars(tape["demo","1m",s],start,start+864000) for s in broker.ANCHORS}
        stream=broker.replay({label:window},deps)[label]
        marks={s:{r["openTime"]//1000:r for segment in window[s] for r in segment} for s in broker.ANCHORS}
        segment_start={s:{r["openTime"]//1000:seg[0]["openTime"]//1000 for seg in window[s] for r in seg} for s in broker.ANCHORS}
        events=[];states=Counter();legstates=Counter()
        for t in range(start+3*86400,start+864000,300):
            if t%3600 not in (300,1200,2100):continue
            ts=t-1200
            if any(ts not in marks[s] or marks[s][ts]["volume"]<=0 for s in broker.ANCHORS):states["missing_source"]+=1;continue
            candidates={}
            for s in broker.ANCHORS:
                state,p=open_add(stream[s],ts,marks[s][ts]["close"],segment_start[s][ts]);legstates[state]+=1
                if p:candidates[s]=p
            if not candidates:states["no_qualifying_pair"]+=1;continue
            prefix={s:[[r for r in seg if r["openTime"]<=ts*1000] for seg in window[s] if seg[0]["openTime"]<=ts*1000] for s in broker.ANCHORS}
            cut=broker.replay({label:prefix},deps)[label]
            if any(open_add(cut[s],ts,marks[s][ts]["close"],segment_start[s][ts],True)[1]!=p for s,p in candidates.items()):
                states["prefix_conflict"]+=1;continue
            sides={p["side"] for p in candidates.values()}
            if len(sides)!=1:states["conflicting_pair"]+=1;continue
            ok=all(D(p["room"])>0 for p in candidates.values()) and any(D(p["room"])>D(p["stress_price"]) for p in candidates.values())
            states["signal" if ok else "room_veto"]+=1
            events.append(dict(t=t,anchors=candidates,sides=dict.fromkeys(COINS,next(iter(sides))),ok=ok))
        assert sum(states.values())==504
        policies={}
        for label2,es in (("gated",[e for e in events if e["ok"]]),("mechanical",events)):
            policies[label2]={}
            for v in ("demo","production"):
                arms={a:evaluate(es,meta[v],tape,v,a) for a in ("candidate","reversed","all_long")}
                pairs=[alternate(e,tape,meta[v],v,m["standalone"]) for e,m in zip(es,arms["candidate"]["events"],strict=True)]
                policies[label2][v]=dict(arms=arms,nearer_basis=pairs)
        print(label,states,legstates,flush=True)
        out[label]=dict(counts=dict(states),leg_counts=dict(legstates),events=events,models=policies,archive_hashes=hashes,
            lots=stream)
    result=run_dir/"avg_basis_checked.json.gz"
    broker.seal(result,dict(blocks=out,orders=0,registration=sha256((SRC/"avg_basis_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()))


    published=SRC/"avg_basis_results.json.gz"
    if published.exists():
        assert broker.load(published)==broker.load(result)


def run():
    HERE.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix="verify-",dir=HERE) as temporary:
        replay(Path(temporary))


if __name__=="__main__":run()
