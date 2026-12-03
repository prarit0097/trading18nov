"""Match broker-observed TP1 releases and remaining same-entry exposure."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

import grid_release as shared
from holdout_calendar import COINS, utc_date
from openlot_802_transfer import evaluate

HERE, DEFAULT = shared.HERE, shared.DEFAULT
WORK = Path("F:/Trade-research-scratch/runner-tranche")
LABELS = (("july","07"),("august","08"))


def observer():
    WORK.mkdir(exist_ok=True)
    text = (HERE.parent / "delta_pinets_worker.mjs").read_text(encoding="utf8")
    observe = """for (const r of state.closedtrades)
       rows.push([r.entry_time/1000,r.entry_id,Math.sign(r.size),Math.abs(r.size),r.exit_time/1000,r.exit_id??null]);
      for (const r of state.opentrades)
       rows.push([r.entry_time/1000,r.entry_id,Math.sign(r.size),Math.abs(r.size),null,null]);
      """
    for old,new in (("const sample = [];", "const sample = []; const rows=[];"),
                    ("for (const row of state.opentrades) {", observe+"for (const row of state.opentrades) {"),
                    ("return { sample, unresolved };", "return { sample, unresolved, rows };")):
        assert text.count(old)==1
        text=text.replace(old,new)
    a=text.index("        results.push(summarize(item, period"); b=text.index("      }",a)
    text=text[:a]+"        results.push({period,BTCUSD:btc.rows,ETHUSD:eth.rows});\n"+text[b:]
    worker = WORK / "observer.mjs"; worker.write_text(text,encoding="utf8")
    engine=DEFAULT/"node_modules/pinets/dist/pinets.min.es.js"
    assert sha256(engine.read_bytes()).hexdigest()==shared.load(HERE/"openlot_census_entries.json.gz")["engine"]
    job=next(r for r in shared.load(DEFAULT.parent/"openlot-census/Delta15-jobs.json") if r["id"]==5364)
    ref,kind=shared.catalogue()[5364,"BTCUSD","Reference"]
    assert job["code"]==shared.prepare_code(shared.public_text(DEFAULT,ref),ref,kind)
    items=WORK/"jobs.json";items.write_text(json.dumps([job]),encoding="utf8")
    return worker,engine,items


def bars(series, a, b):
    full=[]
    for t in range(a,b,900):
        part=[series.get(x) for x in range(t,t+900,60)]
        if not all(part):continue
        active=[r for r in part if r["volume"]>0] or part
        full.append(dict(openTime=t*1000,closeTime=(t+900)*1000,open=active[0]["open"],close=active[-1]["close"],
            low=min(x["low"] for x in active),high=max(x["high"] for x in active),volume=sum(x["volume"] for x in active)))
    return [[row for _,row in g] for _,g in groupby(enumerate(full),key=lambda v:v[1]["openTime"]-900000*v[0])]


def tape(label,month):
    archives={"demo":[HERE/f"native_reactivation_{label}_demo_{n}.json.gz" for n in (1,2)],
              "production":[HERE/f"seasonal_room_{month}_production.json.gz"]}
    data=defaultdict(dict);hashes={}
    for venue,paths in archives.items():
        for path in paths:
            hashes[path.name]=sha256(path.read_bytes()).hexdigest()
            for page in shared.load(path):
                series=data[venue,"1m",page["symbol"]]
                for t,o,h,l,c,v in page["rows"]:
                    x=dict(time=t,open=o,high=h,low=l,close=c,volume=v)
                    assert series.setdefault(t,x)==x
    return data,hashes


def detect(positions,t,require_open=False):
    found=[]
    for symbol,lots in positions.items():
        groups=defaultdict(list)
        for row in lots:
            assert row[2] in (-1,1) and row[3]>0
            groups[tuple(row[:3])].append(row)
        for (entry,name,side),group in groups.items():
            exits=[r for r in group if r[4]==t]
            if not exits or any(r[5]!="TP1" for r in exits):continue
            if any(r[5]=="TP1" and r[4] is not None and r[4]<t for r in group):continue
            remaining=sum(r[3] for r in group if r[4] is None or (not require_open and r[4]>t))
            if remaining>0:
                found.append([symbol,entry,name,side,round(remaining,9)])
    return sorted(found)


def fixed_account_summary(table):
    return {k:v for k,v in table.items() if k!="events"} | {
        "outcomes":[[r["t"], r["standalone"]["status"],r["standalone"].get("net"),
                    r["account"]["status"],r["account"].get("net")] for r in table["events"]]}


def run():
    deps=observer()
    # Use the common pinned broker adapter; redirect only its scratch location in this process.
    shared.SCRATCH=WORK
    out={};meta=shared.load(HERE/"openlot_802_market.json.gz")["products"]
    for label,month in LABELS:
        start=utc_date("2026-"+month+"-11")
        maps,hashes=tape(label,month)
        streams={s:bars(maps["demo","1m",s],start,start+864000) for s in shared.ANCHORS}
        ok={s:{r["openTime"]//1000 for g in series for r in g} for s,series in streams.items()}
        ledger=shared.replay({label:streams},deps)[label];counts=Counter();events=[];timing=[]
        source_ids={s:dict(Counter(r[5] or ("open" if r[4] is None else "untagged") for r in rows)) for s,rows in ledger.items()}
        for t in range(start+3*86400,start+10*86400,300):
            if t%3600 not in (300,1200,2100):continue
            stamp=t-1200
            if any(stamp not in per for per in ok.values()):
                counts["missing_source_bar"]+=1;continue
            signals=detect(ledger,stamp);sides={x[3] for x in signals}
            if not sides:
                counts["no_first_partial_release"]+=1;continue
            if len(sides)!=1:
                counts["opposing_anchors"]+=1;continue
            prefix={s:[[r for r in group if r["openTime"]<=stamp*1000] for group in seq if group[0]["openTime"]<=stamp*1000]
                    for s,seq in streams.items()}
            early=shared.replay({label:prefix},deps)[label]
            if detect(early,stamp,True)!=signals:
                counts["prefix_failed"]+=1;continue
            counts["signal"]+=1;timing.append([t,signals])
            events.append(dict(t=t,sides=dict.fromkeys(COINS,next(iter(sides)))))
        assert sum(counts.values())==504
        models={v:{arm:fixed_account_summary(evaluate(events,meta[v],maps,v,arm)) for arm in shared.MODES} for v in shared.VENUES}
        diagnostics={v:shared.diagnostic(events,maps,v,meta) for v in shared.VENUES}
        out[label]=dict(archives=hashes,segments={s:[len(g) for g in seq] for s,seq in streams.items()},exit_ids=source_ids,
                        counts=dict(counts),offers=timing,models=models,diagnostics=diagnostics,
                        lots=ledger)
        print(label,counts,source_ids,flush=True)
    shared.seal(HERE/"runner_tranche_results.json.gz",dict(blocks=out,
        protocol=sha256((HERE/"runner_tranche_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest(),orders=0))


if __name__=="__main__":
    run()
