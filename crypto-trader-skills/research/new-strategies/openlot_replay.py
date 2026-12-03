"""Replay the unclosed finalists with the pinned PineTS engine and expose segment-ending lots."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote,unquote,urlsplit
from urllib.request import urlopen

HERE=Path(__file__).resolve().parent;PROJECT=HERE.parents[1];sys.path.insert(0,str(PROJECT))
DEFAULT=Path("F:/Trade-research-scratch/openlot-audit")
from catalogue_pair_check import WORKBOOK,SHA,WINDOWS,KEY
from openpyxl import load_workbook
from research.delta_pinets_catalogue import aggregate,source_block
from research.delta_strategy_replay import stamp

def screen(path=WORKBOOK):
    assert sha256(path.read_bytes()).hexdigest()==SHA
    book=load_workbook(path,read_only=True,data_only=True)
    try:
        rows=book["Delta backtests"].values;cols=next(v for v in rows if "Window" in v and "Catalogue ID" in v)
        groups=defaultdict(dict)
        for x in rows:
            r=dict(zip(cols,x));win=WINDOWS.get(r.get("Window"))
            if not win or not r.get("Catalogue ID"):continue
            label,episode=win;k=(label,*(r.get(key) for key in KEY))
            assert episode not in groups[k];groups[k][episode]=r
    finally:book.close()
    selected=[]
    for k,g in groups.items():
        if len(g)!=2:continue
        def eligible(r):return r["Closed trades / lots"]>=30 and r["P&L after all costs (quote)"]>.5*(r["Fees (quote)"]+r["Spread & slippage (quote)"])
        if all(eligible(r) for r in g.values()):
            selected.append(dict(config=dict(zip(("venue",*KEY),k)),windows=[g[0],g[1]]))
    assert len(selected)==27
    return selected

reports=("delta-pinets-catalogue","delta-pinets-migration","delta-pine-followup","delta-pine-compatibility","fmz-marketdata-replay")
def catalogue():
    result={}
    for name in reports:
        obj=json.loads((HERE.parent/(name+".json")).read_bytes())
        for r in obj["results"]:
            result[r["id"],r["market"],r["period"]]=(r,name)
    return result

def public_text(work,row):
    p=work/f"{row['id']}.md";u=urlsplit(row["source"].replace("github.com/","raw.githubusercontent.com/").replace("/blob/","/"))
    if not p.is_file():p.write_bytes(urlopen(u.scheme+"://"+u.netloc+quote(unquote(u.path),safe="/"),timeout=15).read())
    raw=p.read_bytes();assert sha256(raw).hexdigest()==row["source_sha256"]
    return source_block(raw.decode())[0]

def prepare_code(block,row,name):
    from research.delta_pinets_migration import migrate,MigrationBlocked
    from research.delta_pine_followup import followup
    from research.fmz_marketdata_replay import prepare_source
    if name=="delta-pinets-catalogue":
        version=re.sub(r"(?m)^\s*//\s*@version\s*=\s*([56])",r"//@version=\1",block)
        return re.sub(r"/\*.*?\*/","",version,flags=re.S).strip()
    if name=="delta-pinets-migration":
        for options in ({},{"allow_read_only_legacy":True},{"allow_read_only_legacy":True,"resolve_shadowed":True}):
            try:code=migrate(block,**options)[0]
            except MigrationBlocked:continue
            if sha256(code.encode()).hexdigest()==row["migration_sha256"]:return code
        raise ValueError("migration hash differs")
    code=followup(block)[0] if name=="delta-pine-followup" else prepare_source(block)[0]
    assert sha256(code.encode()).hexdigest()==row["migration_sha256"],row["id"]
    return code

def worker(work):
    raw=(HERE.parent/"delta_pinets_worker.mjs").read_text(encoding="utf8")
    a="const sample = [];"
    b="for (const row of state.opentrades) {"
    c="parentPort.postMessage({ id: item.id, results });"
    for token in (a,b,c):assert raw.count(token)==1
    raw=raw.replace(a,a+" const terminal = [];")
    raw=raw.replace(b,"""terminal.push({market:symbol, first:candles[0].openTime, last:candles.at(-1), lots:state.opentrades.map(row=>({t:row.entry_time,p:row.entry_price,size:row.size}))});
      """+b)
    raw=raw.replace("return { sample, unresolved };","return { sample, unresolved, terminal };")
    raw=raw.replace("const results = [];","const results = []; const exposures={};").replace(
      "results.push(summarize(item, period,", "exposures[period]=[...btc.terminal,...eth.terminal];\n        results.push(summarize(item, period,")
    raw=raw.replace(c,"parentPort.postMessage({ id: item.id, results, exposures });")
    p=work/"observe-worker.mjs";p.write_text(raw,encoding="utf8");return p

def native_data(work):
    from research.delta_october_comparison import fetch_page
    archive=json.loads((HERE.parent/"delta-pinets-catalogue.json").read_bytes())["windows"]
    out={}
    for name,m in archive.items():
        a,b=stamp(m["start_ist"])-86400,stamp(m["end_ist_exclusive"])
        out[name]={}
        for symbol in ("BTCUSD","ETHUSD"):
            p=work/f"{name}-{symbol}.json"
            if not p.exists():
                jobs=[(symbol,t,min(b,t+172800)) for t in range(a,b,172800)]
                rows={}
                for job,(_,part) in zip(jobs,ThreadPoolExecutor(4).map(fetch_page,jobs)):
                    rows.update((r["time"],r) for r in part if job[1]<=r["time"]<job[2])
                p.write_text(json.dumps([rows[t] for t in sorted(rows)]))
            candles=json.loads(p.read_bytes())
            assert sha256(json.dumps(candles,sort_keys=True,separators=(",",":")).encode()).hexdigest()==m["base_candle_sha256"][symbol]
            out[name][symbol]={r["time"]:r for r in candles}
    return archive,out

def prepare_binance(work):
    from research.delta_pine_liquid_replay import archived_candles
    from research.fmz_marketdata_replay import market_windows,prepare_source
    r=next(r for r in json.loads((HERE.parent/"fmz-marketdata-replay.json").read_bytes())["results"] if r["id"]==5233)
    block=public_text(work,r);code=prepare_source(block,isolated_literals=True)[0]
    assert sha256(code.encode()).hexdigest()==r["migration_sha256"]
    data,files=archived_candles(work)
    published=json.loads((HERE.parent/"fmz-marketdata-replay.json").read_bytes())
    assert sorted((v["url"],v["sha256"]) for v in files)==sorted((v["url"],v["sha256"]) for v in published["bar_archives"])
    bars=market_windows(data,15)[0]
    (work/"Binance15-bars.json").write_text(json.dumps(bars))
    (work/"Binance15-items.json").write_text(json.dumps([dict(id=5233,code=code,source=r["source"],hash=r["source_sha256"],name=r["name"],archived=r["archive_interval"])]))


def prepare(work):
    from research.delta_pine_liquid_replay import archived_candles
    from research.fmz_marketdata_replay import market_windows
    chosen=screen();records=catalogue();by=defaultdict(dict)
    for k in chosen:
        c=k["config"];i=c["Catalogue ID"]
        if all(r["Unsettled"]==0 for r in k["windows"]):continue
        sample,name=records[i,c["Market"],k["windows"][0]["Window"]]
        if name=="fmz-marketdata-replay":continue  # Separate original isolated runtime is required.
        code=prepare_code(public_text(work,sample),sample,name)
        m=int(sample["interval"][:-1])
        by[c["venue"],m][i]=dict(id=i,source=sample["source"],hash=sample["source_sha256"],name=sample["name"],archived=sample["archive_interval"],code=code)
    archive,native=native_data(work)
    obs=worker(work);engine=work/"node_modules/pinets/dist/pinets.min.es.js"
    for (venue,mins),sources in by.items():
        key=venue+str(mins);candles=work/(key+"-bars.json");jobs=work/(key+"-items.json");d={}
        if venue=="Binance":
            data,files=archived_candles(work)
            pub=json.loads((HERE.parent/"fmz-marketdata-replay.json").read_bytes())
            assert sorted((v["url"],v["sha256"]) for v in files)==sorted((v["url"],v["sha256"]) for v in pub["bar_archives"])
            d=market_windows(data,mins)[0]
        else:
            for period,m in archive.items():
                a,b=stamp(m["start_ist"]),stamp(m["end_ist_exclusive"]);delta=60*mins
                if mins not in (15,30):a=((a+delta-1)//delta)*delta;b=b//delta*delta
                d[period]={s:aggregate(bars,a,b,delta) for s,bars in native[period].items()}
        candles.write_text(json.dumps(d));jobs.write_text(json.dumps(list(sources.values())))
        args=["node","--permission","--allow-worker","--allow-fs-read="+str(work),str(obs),str(jobs),str(candles),str(engine),"3"]
        with (work/(key+"-out.jsonl")).open("w",encoding="utf8") as out:subprocess.run(args,stdout=out,check=True)
    print("source data replayed",sum(map(len,by.values())),len(chosen))

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--scratch",type=Path,default=DEFAULT)
    p.add_argument("--prepare-isolated",action="store_true");args=p.parse_args()
    work=args.scratch;work.mkdir(parents=True,exist_ok=True);sys.path.insert(0,str(work/"site"))
    if args.prepare_isolated:prepare_binance(work)
    else:prepare(work)
