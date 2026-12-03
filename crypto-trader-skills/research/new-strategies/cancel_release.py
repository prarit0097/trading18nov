"""Observe the original broker cancel call; a branch visit alone is not an order removal."""
from collections import Counter,defaultdict
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json,subprocess
import grid_release as common
from holdout_calendar import COINS,utc_date
from openlot_802_transfer import evaluate
from runner_tranche import fixed_account_summary
from rolloff import archives

ROOT=common.HERE;WORK=Path("F:/Trade-research-scratch/cancel-release")
SYMS=("BTCUSD","ETHUSD")
PERIODS=(("july","07"),("august","08"))


def prepare():
    WORK.mkdir(exist_ok=True)
    plain=common.DEFAULT/"node_modules/pinets/dist/pinets.min.es.js"
    assert sha256(plain.read_bytes()).hexdigest()==common.load(ROOT/"openlot_census_entries.json.gz")["engine"]
    engine=plain.read_text(encoding="utf8")
    cancel='t.strategy.pending_orders=t.strategy.pending_orders.filter(n=>!(n.status==="pending"&&n.id===r))'
    insert='Do(g,q)}}const ov='
    assert engine.count(cancel)==engine.count(insert)==1
    capture='''(()=>{const prev=t.strategy.pending_orders;
        const matched=prev.filter(o=>o.status==="pending"&&o.id===r);
        ORIGINAL;
        const now=t.strategy.pending_orders;
        const removed=matched.filter(o=>!now.includes(o)).map(o=>[o.id,o.time/1000,o.stop??null,o.direction,o.type,o.category??"entry"]);
        (t.strategy.__ce??=[]).push([y.from(t.data.openTime).get(0)/1000,r,prev.length,now.length,removed])
    })()'''.replace("ORIGINAL",cancel)
    engine=engine.replace(cancel,capture).replace(insert,
        'Do(g,q),(g.__se??=[]).push([q.time/1000,q.id,q.stop??null,q.direction,q.type,y.from(t.data.close).get(0)])}}const ov=')
    observed=WORK/"observed.mjs";observed.write_text(engine,encoding="utf8")
    worker=(ROOT.parent/"delta_pinets_worker.mjs").read_text(encoding="utf8")
    marker="for (const row of state.opentrades) {"
    worker=worker.replace("const sample = [];","const sample=[];const audit={cancel:[],submit:[],segments:[]};")
    worker=worker.replace(marker,'''audit.cancel.push(...(state.__ce??[]));audit.submit.push(...(state.__se??[]));
        audit.segments.push({position:state.position_size,closed:state.closedtrades.map(r=>[r.entry_time,r.entry_price,r.exit_time,r.exit_price,r.size,r.commission,r.profit]),
        open:state.opentrades.map(r=>[r.entry_time,r.entry_price,r.size]),pending:state.pending_orders.map(r=>[r.id,r.status,r.time,r.stop??null])});
        '''+marker)
    worker=worker.replace("return { sample, unresolved };","return { sample, unresolved, audit };")
    a=worker.index("        results.push(summarize(item, period");b=worker.index("      }",a)
    worker=worker[:a]+"        results.push({period,BTCUSD:btc.audit,ETHUSD:eth.audit});\n"+worker[b:]
    observer=WORK/"worker.mjs";observer.write_text(worker,encoding="utf8")
    ref,kind=common.catalogue()[4122,"BTCUSD","Reference"]
    item=next(x for x in common.load(common.DEFAULT.parent/"openlot-census/Delta30-jobs.json") if x["id"]==4122)
    assert item["code"]==common.prepare_code(common.public_text(common.DEFAULT,ref),ref,kind)
    source=WORK/"source.json";source.write_text(json.dumps([item]),encoding="utf8")
    return plain,observed,observer,source


def broker(windows,engine,worker,jobs):
    data=WORK/"bars.json";data.write_text(json.dumps(windows,separators=(",",":")),encoding="utf8")
    args=["node","--permission","--allow-worker","--allow-fs-read="+str(WORK),"--allow-fs-read="+str(common.DEFAULT/"node_modules"),
          str(worker),str(jobs),str(data),str(engine),"1"]
    raw=subprocess.run(args,capture_output=True,check=True)
    doc=json.loads(raw.stdout);assert "results" in doc,doc
    return {p["period"]:{s:p[s] for s in SYMS} for p in doc["results"]}


def fixtures(deps):
    plain,engine,worker,_=deps
    code='''//@version=5
strategy("cancel fixture",overlay=true)
if bar_index == 1
    strategy.entry("BBandLE",strategy.long,qty=1,stop=150)
if bar_index == 2 or bar_index == 3
    strategy.cancel("BBandLE")
'''
    path=WORK/"fixture.json";path.write_text(json.dumps([dict(id=1,code=code)]),encoding="utf8")
    t=1600000200
    bars=[dict(openTime=(t+i*1800)*1000,closeTime=(t+(i+1)*1800)*1000,open=100,high=101,low=99,close=100,volume=100) for i in range(6)]
    windows={"fixture":{s:[bars] for s in SYMS}}
    a=broker(windows,plain,worker,path)["fixture"];b=broker(windows,engine,worker,path)["fixture"]
    example=b[SYMS[0]]
    for s in SYMS:assert a[s]["segments"]==b[s]["segments"]
    assert len(example["submit"])==1 and example["submit"][0][2]==150
    first,second=example["cancel"]
    assert first[0]==t+3600 and first[2:4]==[1,0] and first[4]==[["BBandLE",t+1800,150,1,"stop","entry"]]
    assert second[0]==t+5400 and second[2:]==[0,0,[]]
    return {"matching_removed":1,"subsequent_noop":1,"same_plain_ledger":True}


def native(label,month):
    d=defaultdict(dict);hashes={}
    for n in (1,2):
        filename=f"native_reactivation_{label}_demo_{n}.json.gz";p=ROOT/filename;hashes[filename]=sha256(p.read_bytes()).hexdigest()
        for pg in common.load(p):
            if pg["symbol"] not in SYMS:continue
            for t,o,h,l,c,v in pg["rows"]:d[pg["symbol"]][t]=dict(time=t,open=o,high=h,low=l,close=c,volume=v)
    a=utc_date("2026-"+month+"-11")
    return {s:common.group_sources(d[s],a,a+864000) for s in SYMS},hashes,a


def stat(record,lo,hi):
    counts=Counter();removed=defaultdict(list);compact=[]
    for s in SYMS:
        for t,ident,stop,d,typ,close in record[s]["submit"]:
            if not lo<=t<hi:continue
            assert typ=="stop" and stop>0
            counts["submitted"]+=1
            counts["marketable_at_submission_close"]+=int(d*(close-stop)>=0)
        for stamp,key,before,after,rows in record[s]["cancel"]:
            if not lo<=stamp<hi:continue
            assert len(rows)==before-after
            counts["cancel_calls"]+=1;counts["noop_calls"]+=not rows;counts["successful_calls"]+=bool(rows)
            for order in rows:
                ident,placed,stop,d,kind,category=order
                assert key==ident and ident in ("BBandLE","BBandSE") and kind=="stop" and category=="entry"
                removed[stamp].append([s,*order]);counts["removed"]+=1
        compact.append([s,len(record[s]["segments"]),sum(len(q["closed"]) for q in record[s]["segments"]),
                        sum(len(q["open"]) for q in record[s]["segments"])])
    return counts,removed,compact


def run():
    deps=prepare();plain,engine,worker,jobs=deps
    positive_control=fixtures(deps);out={}
    for label,m in PERIODS:
        streams,dependencies,start=native(label,m);windows={label:streams}
        a=broker(windows,plain,worker,jobs)[label];b=broker(windows,engine,worker,jobs)[label]
        assert all(a[s]["segments"]==b[s]["segments"] for s in SYMS)
        # t is the source bar open. The target entry is its close plus a five-minute embargo.
        lo=start+3*86400-2100;hi=start+10*86400-2100
        clocks=[t for t in range(start+3*86400,start+10*86400,300) if t%3600 in (300,2100)]
        counts,removed,summary=stat(b,lo,hi)
        bars={s:{r["openTime"]//1000:r for gr in streams[s] for r in gr} for s in SYMS}
        states=Counter();events=[]
        for t in clocks:
            stamp=t-2100
            if any(stamp not in bars[s] for s in SYMS):
                states["missing_source"]+=1;continue
            rows=removed.get(stamp,[])
            if not rows:states["no_removed_pending_stop"]+=1;continue
            candidates=[]
            for s,ident,placed,stop,d,kind,category in rows:
                v=bars[s][stamp]
                if placed>=stamp or v["volume"]<=0:continue
                p,l=D(str(v["close"])),D(str(stop))
                gross=d*(l-p);fees=D(".001335")*(p+l)
                if gross>0:candidates.append([s,d,str(p),str(l),gross>fees])
            if not candidates:
                states["unusable_level_or_wrong_side"]+=1;continue
            if len({r[1] for r in candidates})!=1 or len({r[0] for r in candidates})!=len(candidates):
                states["conflicting_or_multiple_levels"]+=1;continue
            prefix={s:[[r for r in gr if r["openTime"]<=stamp*1000] for gr in series if gr[0]["openTime"]<=stamp*1000] for s,series in streams.items()}
            cut=broker({label:prefix},engine,worker,jobs)[label]
            _,prior,_=stat(cut,stamp,stamp+1)
            if sorted(prior.get(stamp,[]))!=sorted(rows):
                states["unverified_prefix"]+=1;continue
            passed=any(r[4] for r in candidates);states["signal" if passed else "distance_veto"]+=1
            events.append(dict(t=t,sides=dict.fromkeys(COINS,candidates[0][1]),passed=passed,levels=candidates))
        assert sum(states.values())==len(clocks)==336
        models={}
        if events:
            maps,market_hashes=archives(label,f"seasonal_room_{m}_production.json.gz");dependencies.update(market_hashes)
            terms=common.load(ROOT/"openlot_802_market.json.gz")["products"]
            for subset,offers in (("registered",[e for e in events if e["passed"]]),("ungated",events)):
                models[subset]={v:{arm:fixed_account_summary(evaluate(offers,terms[v],maps,v,arm)) for arm in common.MODES} for v in common.VENUES}
        compact={}
        for s in SYMS:
            compact[s]={k:[r for r in b[s][k] if lo<=r[0]<hi] for k in ("cancel","submit")}
        out[label]=dict(counts=dict(counts),classifications=dict(states),plain_and_observed_segments=summary,
                        market_dependencies=dependencies,evaluated=bool(events),events=events,models=models,observer=compact)
        print(label,counts,states,flush=True)
    common.seal(ROOT/"cancel_release_results.json.gz",dict(protocol=sha256((ROOT/"cancel_release_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),
       plain_engine_sha256=sha256(plain.read_bytes()).hexdigest(),observer_sha256=sha256(engine.read_bytes()).hexdigest(),fixture=positive_control,blocks=out,orders=0))


if __name__=="__main__":run()
