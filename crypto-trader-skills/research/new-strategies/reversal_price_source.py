from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json,subprocess,sys
SRC=Path(__file__).resolve().parent
SCRATCH=Path("F:/Trade-research-scratch/reversal-4828")
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from grid_release import DEFAULT,load,seal,catalogue,prepare_code,public_text
from rolloff import archives
from runner_tranche import bars
from holdout_calendar import utc_date
ANCHORS=("BTCUSD","ETHUSD")
def sh(b):return sha256(b).hexdigest()
def once(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
def worker(tmp):
    p=SRC.parent/'delta_pinets_worker.mjs';template=p.read_text(encoding='utf8')
    text=once(template,"const sample = [];","const sample = []; let snapshot;")
    text=once(text,"      unresolved += state.opentrades.length;",'''      const last=candles.at(-1).openTime;
      const lot=r=>[r.entry_id,r.size,r.entry_price,r.entry_time/1000];
      snapshot={open:state.opentrades.map(lot),
                lastClosed:state.closedtrades.filter(r=>r.entry_time===last).map(lot)};
      unresolved += state.opentrades.length;''')
    text=once(text,"return { sample, unresolved };","return { sample, unresolved, snapshot };")
    a=text.index("        const btc = await replay");b=text.index("\n      }",a)
    text=text[:a]+'''        const symbol = candles.symbol;
        const frame = windows.dataset[candles.group];
        const part = frame.slice(0,candles.end);
        const x = await replay(indicator,{[symbol]:[part]},symbol,false);
        results.push([period,x.snapshot]);'''+text[b:]
    a=text.index("  const firstWindow =");b=text.index("  const configs =",a)
    text=text[:a]+'''  const interval="15";
'''+text[b:]
    text=once(text,"Object.entries(windows))","Object.entries(windows.tasks))")
    f=tmp/"worker.mjs";f.write_text(text,encoding='utf8')
    return f,sh(template.encode()),sh(text.encode())
def generator(tmp):
    runner,original_worker,adapted=worker(tmp)
    source=DEFAULT/'4828.md';ref,kind=catalogue()[4828,'BTCUSD','Reference']
    assert sh(source.read_bytes())==ref['source_sha256']
    item=next(x for x in load(DEFAULT.parent/'openlot-census/Delta15-jobs.json') if x['id']==4828)
    assert item["code"]==prepare_code(public_text(DEFAULT,ref),ref,kind)
    item["timeoutMs"]=65000
    job=tmp/'job.json';job.write_text(json.dumps([item]),encoding="utf8")
    engine=DEFAULT/'node_modules/pinets/dist/pinets.min.es.js'
    assert sh(engine.read_bytes())==load(SRC/'openlot_census_entries.json.gz')['engine']
    output={};hard={}
    for label,date,prod in [('july','2026-07-11','seasonal_room_07_production.json.gz'),('november','2026-11-22','seasonal_room_production.json.gz')]:
        begin=utc_date(date);end=begin+864000;tape,hashes=archives(label,prod)
        grouped={};lookup={}
        for sym in ANCHORS:
            for i,seg in enumerate(bars(tape['demo','1m',sym],begin,end)):
                key=f'{sym}-{i}';grouped[key]=seg
                for j,bar in enumerate(seg):lookup[sym,bar['openTime']//1000]=(key,j+1,bar['volume'])
        times=[t for t in range(begin+259200,end,300) if t%3600 in (300,1200,2100)]
        assert len(times)==504
        tasks={};clockmap={}
        for t in times:
            sbar=t-1200;clockmap[t]={}
            for s in ANCHORS:
                loc=lookup.get((s,sbar))
                if not loc:clockmap[t][s]=dict(missing='missing_source_bar');continue
                group,j,vol=loc
                if j<2:clockmap[t][s]=dict(missing='no_prior_segment_bar');continue
                before=f'{group}/{j-1}';after=f'{group}/{j}'
                clockmap[t][s]=dict(before=before,after=after,vol=vol)
                for k,stop in ((before,j-1),(after,j)):tasks[k]=dict(symbol=s,group=group,end=stop)
        hard[label]=dict(groups=grouped,jobs=tasks,clockmap=clockmap,archives={k:h for k,h in hashes.items() if '_demo_' in k})
    spec=[]
    for label,block in hard.items():
        pairs=list(block['jobs'].items())
        for i in range(0,len(pairs),16):
            subset=dict(pairs[i:i+16]);gs={x['group'] for x in subset.values()}
            p=tmp/f'{label}-{i}.json';p.write_text(json.dumps(dict(dataset={k:block['groups'][k] for k in gs},tasks=subset),separators=(',',':')),encoding='utf8')
            spec.append((label,p))
    def go(x):
        label,p=x
        args=['node','--permission','--allow-worker','--allow-fs-read='+str(tmp),'--allow-fs-read='+str(DEFAULT/'node_modules'),str(runner),str(job),str(p),str(engine),'1']
        run=subprocess.run(args,capture_output=True,check=True);z=json.loads(run.stdout)
        if 'results' not in z:raise RuntimeError((p.name,z,run.stderr[-250:]))
        return label,dict(z['results'])
    states=defaultdict(dict)
    with ThreadPoolExecutor(max_workers=3) as pool:
        for i,(label,pack) in enumerate(pool.map(go,spec)):
            states[label].update(pack)
            if i%32==0:print('prefix chunks',i+1,'/',len(spec),flush=True)
    for label,block in hard.items():
        snapshots=states[label];assert set(snapshots)==set(block['jobs'])
        counts=Counter();source_counts=Counter();events=[];clocks=[]
        for t,plan in block['clockmap'].items():
            anchors={};work={}
            for s,refs in plan.items():
                if 'missing' in refs:work[s]=refs;source_counts[refs['missing']]+=1;continue
                a=snapshots[refs['before']];b=snapshots[refs['after']]
                before=sum((D(str(x[1])) for x in a['open']),D(0));after=sum((D(str(x[1])) for x in b['open']),D(0));ds=1 if after>0 else -1 if after<0 else 0
                side_names=('Long1','Long2') if ds==1 else ('Short1','Short2')
                named=[x for x in b['open']+b['lastClosed'] if x[0] in side_names and x[3]==t-1200 and D(str(x[1]))*ds>0]
                def event():
                    if before==0:return 'prior_flat'
                    if after==0:return 'flat_after'
                    if before*after>0:return 'same_inventory_side'
                    if not named:return 'opposed_without_named_fill'
                    if not any(D(str(x[1]))*ds>0 for x in b['open']):return 'opposing_lot_not_open'
                    return 'reversal'
                kind=event()
                work[s]=dict(**refs,status=kind,inventory_before=str(before),inventory_after=str(after))
                source_counts[kind]+=1
                if kind=='reversal':
                    qty=sum(abs(D(str(x[1]))) for x in named);basis=sum(abs(D(str(x[1])))*D(str(x[2])) for x in named)/qty
                    anchors[s]=dict(side=ds,reference=str(basis),quantity=str(qty),names=sorted({x[0] for x in named}),fills=named,**work[s])
            unknown=any('missing' in x for x in work.values())
            if unknown:verdict='missing_source'
            elif not anchors:verdict='no_reversal'
            elif len({x['side'] for x in anchors.values()})>1:verdict='opposed_anchors'
            else:verdict='signal';events.append(dict(t=t,anchors=anchors))
            counts[verdict]+=1;clocks.append(dict(t=t,verdict=verdict,source=work))
        output[label]=dict(counts=counts,source_counts=source_counts,events=events,clocks=clocks,snapshots=snapshots,archives=block['archives'])
        print(label,counts,source_counts,len(snapshots),flush=True)
    return dict(blocks=output,source_hashes=dict(original=ref['source_sha256'],engine=sh(engine.read_bytes()),original_worker=original_worker,observer=adapted,prepared_source=sh(item['code'].encode()),protocol=sh((SRC/'reversal_price_protocol.md').read_bytes().replace(b'\r\n',b'\n'))))
def main():
    SCRATCH.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(prefix='prefix-',dir=SCRATCH) as wd:
        obj=generator(Path(wd))
        fresh=Path(wd)/'result.json.gz'
        seal(fresh,obj)
        published=SRC/'reversal_price_source.json.gz'
        if published.exists():
            assert sh(published.read_bytes())=="ca0590472fdeaf0c6a8584cc2f33f3a96cbd06144d3de88de565e5f500373622"
            assert load(published)==load(fresh)
        else:
            assert sh(fresh.read_bytes())=="ca0590472fdeaf0c6a8584cc2f33f3a96cbd06144d3de88de565e5f500373622"
            published.write_bytes(fresh.read_bytes())
if __name__=='__main__':main()
