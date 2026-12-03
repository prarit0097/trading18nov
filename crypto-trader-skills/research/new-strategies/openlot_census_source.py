"""Capture registered public source candles and run all eligible sources, without account access."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from hashlib import sha256
from collections import defaultdict
from zipfile import ZipFile
import csv,gzip,io,json,shutil,subprocess,sys,time

from openlot_802_capture import BASE,utc
from openlot_replay import DEFAULT,HERE,worker
from research.delta_pinets_catalogue import aggregate

FOLDER=DEFAULT.parent/"openlot-census";PERIODS={"nov12_18":[utc("2026-11-12"),utc("2026-11-19")],"nov28_dec02":[utc("2026-11-28"),utc("2026-12-03")]}
SYMS=("BTCUSD","ETHUSD")
def saved(p,x):p.write_bytes(gzip.compress(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0))
def get(url):
    key=FOLDER/(sha256(url.encode()).hexdigest()+".gz")
    if key.exists():return gzip.decompress(key.read_bytes())
    for i in range(3):
        try:
            with urlopen(url,timeout=12) as r:data=r.read()
            key.write_bytes(gzip.compress(data,mtime=0));return data
        except OSError:
            if i==2:raise
            time.sleep(.5)
def source_jobs():
    for label,(a,b) in PERIODS.items():
        for t in range(a-7*86400,b,86400):
            for s in SYMS:
                yield label,t,s,BASE["demo"]+"history/candles?"+urlencode(dict(symbol=s,resolution="5m",start=t,end=t+86399))
            date=datetime.fromtimestamp(t,timezone.utc).date().isoformat();name=f"ETHUSDT-5m-{date}.zip"
            yield label,t,"ETHUSDT","https://data.binance.vision/data/futures/um/daily/klines/ETHUSDT/5m/"+name
def collect(job):
    label,t,s,url=job;raw=get(url);digest=sha256(raw).hexdigest()
    if s=="ETHUSDT":
        assert get(url+".CHECKSUM").decode().split()==[digest,url.split("/")[-1]]
        with ZipFile(io.BytesIO(raw)) as z, z.open(z.namelist()[0]) as stream:
            rows=[dict(time=int(q["open_time"])//1000,**{k:float(q[k]) for k in ("open","high","low","close","volume")}) for q in csv.DictReader(io.TextIOWrapper(stream,encoding="ascii"))]
    else:
        j=json.loads(raw);assert j["success"];rows=j["result"]
    by={q["time"]:q for q in rows if t<=q["time"]<t+86400};assert len(by)==len(rows)
    return dict(block=label,day=t,s=s,url=url,sha256=digest,n=len(by)),by
def modify_worker():
    raw=(HERE.parent/"delta_pinets_worker.mjs").read_text(encoding="utf8")
    edits={"const sample = [];":"const sample=[];const entries=[];",
           "for (const row of state.opentrades) {":"""for(const row of [...state.closedtrades,...state.opentrades]){
        if(!Number.isFinite(row.entry_time)||!Number.isFinite(row.entry_price)||!Number.isFinite(row.size)||!row.size||!available.has(row.entry_time))throw Error("Invalid broker entry");
        entries.push([row.entry_time,Math.sign(row.size)]);
      }
      for (const row of state.opentrades) {""",
           "return { sample, unresolved };":"return { sample, unresolved, entries };",
           'const firstBar = firstWindow[coins[0]][0][0];':'const firstBar=firstWindow[Object.keys(firstWindow).find(k=>Array.isArray(firstWindow[k]))][0][0];'}
    for k,v in edits.items():assert raw.count(k)==1;raw=raw.replace(k,v)
    i=raw.index("        const btc = await replay");j=raw.index("      }\n      parentPort",i)
    raw=raw[:i]+'''        for(const s of Object.keys(candles).filter(k=>Array.isArray(candles[k]))){
          try {
            const x=await replay(indicator,candles,s,item.allowFillRecalculation===true);
            results.push({period,s,closes:x.sample.length,unsettled:x.unresolved,entries:x.entries});
          }catch(err){results.push({period,s,error:String(err.message).split("\\n")[0].slice(0,160)});}
        }
'''+raw[j:]
    p=FOLDER/"worker.mjs";p.write_text(raw,encoding="utf8");return p
def run():
    FOLDER.mkdir(exist_ok=True)
    receipt=[];tapes=defaultdict(dict)
    with ThreadPoolExecutor(5) as pool:
        for r,rows in pool.map(collect,source_jobs()):
            receipt.append(r);tapes[r["block"],r["s"]].update(rows)
    saved(HERE/"openlot_census_source_receipts.json.gz",receipt)
    survivor=json.loads(gzip.decompress((HERE/"openlot_results.json.gz").read_bytes()))
    prep={x["id"]:x for x in survivor["configs"] if x["adverse_both_positive"] and any(r["unsettled"] for r in x["windows"])}
    assert len(prep)==15
    native=modify_worker();engine=DEFAULT/"node_modules/pinets/dist/pinets.min.es.js"
    series=defaultdict(dict)
    for name in sorted(DEFAULT.glob("*-items.json")):
        for row in json.loads(name.read_bytes()):
            if row["id"] in prep:series[name.stem.replace("-items","")][row["id"]]=row
    outputs=[]
    for name,entries in series.items():
        n=int("".join(c for c in name if c.isdigit()));binance=name.startswith("Binance")
        windows={};mins=n*60
        for label,(a,b) in PERIODS.items():
            currencies=["ETHUSDT"] if binance else SYMS
            windows[label]={s:aggregate(tapes[label,s],a-7*86400,b,mins) for s in currencies}
            if binance:windows[label]["market"]=dict(prefix="BINANCE",currency="USDT",symbols={"ETHUSDT":dict(tick=.01,step=.001)})
        data=FOLDER/(name+"-bars.json");items=FOLDER/(name+"-jobs.json");out=FOLDER/(name+"-out.jsonl")
        data.write_text(json.dumps(windows));items.write_text(json.dumps(list(entries.values())))
        if not binance:
            args=["node","--permission","--allow-worker","--allow-fs-read="+str(FOLDER),"--allow-fs-read="+str(DEFAULT/"node_modules"),str(native),str(items),str(data),str(engine),"3"]
            with out.open("w",encoding="utf8") as fp:subprocess.run(args,stdout=fp,check=True)
        else:
            # Reuse the verified, public-data-only Windows AppContainer for ID 5233.
            seal=DEFAULT.parent/"openlot-5233-isolated";isolate=DEFAULT/"node-isolated.ps1"
            proof=json.loads((seal/"probe.json").read_bytes());assert proof["privateDenied"] and proof["networkDenied"] and proof["reason"]=="EACCES"
            stage=seal/"census-worker.mjs";src=native.read_text(encoding="utf8")
            expr='process.stdout.write(JSON.stringify(record) + "\\n");';assert src.count(expr)==1
            stage.write_text(src.replace(expr,'fs.appendFileSync("census-out.jsonl",JSON.stringify(record)+"\\n");'),encoding="utf8")
            for source in (data,items):shutil.copyfile(source,seal/("census-"+source.name))
            result=seal/"census-out.jsonl"
            if not result.exists():
                cmd=f"census-{items.name} census-{data.name} node_modules/pinets/dist/pinets.min.es.js 1"
                env=dict(__import__("os").environ,TEMP=str(DEFAULT),TMP=str(DEFAULT))
                subprocess.run(["pwsh","-NoProfile","-File",str(isolate),"-Root",str(seal),"-Script",stage.name,"-Argument",cmd,"-TimeoutSeconds","90"],check=True,env=env)
            shutil.copyfile(result,out)
        outputs.extend(json.loads(line) for line in out.read_bytes().splitlines())
    assert {r["id"] for r in outputs}==set(prep) and len(outputs)==len(prep)
    saved(HERE/"openlot_census_entries.json.gz",dict(engine=sha256(engine.read_bytes()).hexdigest(),observer=sha256(native.read_bytes()).hexdigest(),entries=outputs))
    print(len(receipt),len(outputs),sum(len(e.get("entries",[])) for r in outputs for e in r.get("results",[])))
if __name__=="__main__":run()
