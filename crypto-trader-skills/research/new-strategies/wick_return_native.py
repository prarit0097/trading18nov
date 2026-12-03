from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json,sys
SRC=Path(__file__).resolve().parent
SCRATCH=Path('F:/Trade-research-scratch/wick-return4181')
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
import grid_release as broker
from runner_tranche import bars
from holdout_calendar import utc_date
from rolloff import archives
from itertools import groupby
def main():
 SCRATCH.mkdir(exist_ok=True,parents=True)
 with TemporaryDirectory(dir=SCRATCH,prefix="native-") as wd:
    tmp=Path(wd);broker.SCRATCH=tmp
    ref,kind=broker.catalogue()[4181,'BTCUSD','Reference']
    raw=broker.DEFAULT/'4181.md';assert raw.is_file() and sha256(raw.read_bytes()).hexdigest()==ref['source_sha256']
    item=next(x for x in broker.load(broker.DEFAULT.parent/'openlot-census/Delta15-jobs.json') if x['id']==4181)
    assert item['code']==broker.prepare_code(broker.public_text(broker.DEFAULT,ref),ref,kind)
    engine=broker.DEFAULT/'node_modules/pinets/dist/pinets.min.es.js';assert sha256(engine.read_bytes()).hexdigest()==broker.load(SRC/'openlot_census_entries.json.gz')['engine']
    jobs=tmp/'jobs.json';jobs.write_text(json.dumps([item]),encoding='utf8');worker=tmp/'worker.mjs'
    original=(SRC.parent/'delta_pinets_worker.mjs').read_text(encoding='utf8');text=original
    text=text.replace('const sample = [];','const sample=[];const stamps=[];')
    text=text.replace('      const state = context.strategy;', '''      const longs=context.plots["Long Stop"].data, shorts=context.plots["Short Stop"].data;
      for(let i=0;i<candles.length;i++){
        const L=longs[i],S=shorts[i];
        if(L.time!==candles[i].openTime || S.time!==candles[i].openTime) throw Error("PineTS plot clock mismatch");
        stamps.push([candles[i].openTime/1000,Number.isFinite(L.value)?L.value:null,Number.isFinite(S.value)?S.value:null]);
      }
      const state = context.strategy;''').replace('return { sample, unresolved };','return { sample, unresolved, stamps };')
    a=text.index('        results.push(summarize(item, period');b=text.index('      }',a);text=text[:a]+'        results.push({period,BTCUSD:btc.stamps,ETHUSD:eth.stamps});\n'+text[b:]
    worker.write_text(text,encoding='utf8');output={}
    for label,date,prod in [('july','2026-07-11','seasonal_room_07_production.json.gz'),('november','2026-11-22','seasonal_room_production.json.gz')]:
        start=utc_date(date);m,hs=archives(label,prod);win={}
        for s in ('BTCUSD','ETHUSD'):
            allsegs=bars(m['demo','1m',s],start,start+864000)
            win[s]=[list(g) for seg in allsegs for flag,g in groupby(seg,lambda r:r['volume']>0) if flag]
        output[label]=broker.replay({label:win},(worker,engine,jobs))[label]
    broker.seal(tmp/'native.json.gz',dict(states=output,engine=sha256(engine.read_bytes()).hexdigest(),observer=sha256(text.encode()).hexdigest(),source=ref['source_sha256']))
    assert broker.load(tmp/'native.json.gz')==broker.load(SRC/'wick_return_native.json.gz')
if __name__=='__main__':main()
