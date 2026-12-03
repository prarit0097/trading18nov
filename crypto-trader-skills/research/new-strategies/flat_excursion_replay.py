"""Replay genuine #4530 portfolio exits on causal, completed native 30-minute prefixes."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys
from reversal_transfer_extract import F, raw
from grid_release import DEFAULT, catalogue, group_sources, load, prepare_code, public_text, seal
from holdout_calendar import COINS, utc_date
from openlot_802_transfer import evaluate
from reversal_price_source import once, worker as base_worker
from reversal_price_cap_check import buy_caps
from reversal_transfer_price import project, unpack

HERE = Path(__file__).resolve().parent
PREFIX = 'flat_excursion_'
SOURCE_SHA = '6e30ab28e1a38e0b2533522927e8e4b48d83640c5818dbcca4709f007ae6faae'
BLOCKS = {'august':'2026-08-11', 'november':'2026-11-11'}
ANCHORS = ('BTCUSD', 'ETHUSD')


def make_source(tmp, markets):
    worker, original_worker, _ = base_worker(tmp)
    text = once(worker.read_text(encoding='utf8'), 'const interval="15";', 'const interval="30";')
    text = once(text, 'state.closedtrades.filter(r=>r.entry_time===last).map(lot)',
                'state.closedtrades.filter(r=>r.exit_time===last).map(r=>[...lot(r),r.exit_price,r.exit_time/1000,r.exit_id??null])')
    worker.write_text(text, encoding='utf8')
    ref, kind = catalogue()[4530, 'BTCUSD', 'Reference']
    assert sha256((DEFAULT / '4530.md').read_bytes()).hexdigest() == ref['source_sha256'] == SOURCE_SHA
    job = next(j for j in load(DEFAULT.parent/'openlot-census/Delta30-jobs.json') if j['id']==4530)
    assert job['code'] == prepare_code(public_text(DEFAULT, ref), ref, kind)
    job['timeoutMs'] = 65000
    jobfile = tmp/'job.json'
    jobfile.write_text(json.dumps([job]), encoding='utf8')
    engine = DEFAULT/'node_modules/pinets/dist/pinets.min.es.js'
    digest = sha256(engine.read_bytes()).hexdigest()
    assert digest == load(HERE/'openlot_census_entries.json.gz')['engine']
    blocks = {}
    for label, date in BLOCKS.items():
        start = utc_date(date)
        end = start + 864000
        tape, _ = markets[label]
        dataset, loc = {}, {}
        for sym in ANCHORS:
            for i, seg in enumerate(group_sources(tape['demo','1m',sym],start,end)):
                key = f'{sym}-{i}'
                dataset[key] = seg
                for j, bar in enumerate(seg, 1):
                    loc[sym,bar['openTime']//1000] = key,j,bar['volume']
        events, refs = {}, {}
        for t in range(start+259200+300, end, 1800):
            frame = {}
            for sym in ANCHORS:
                pos = loc.get((sym,t-2100))
                if not pos or pos[1] < 2 or pos[2] <= 0:
                    frame[sym] = {'unknown':True}
                    continue
                key, j, _ = pos
                pair = [f'{key}/{j-1}',f'{key}/{j}']
                for k, e in zip(pair,(j-1,j)):
                    refs[k] = dict(symbol=sym,group=key,end=e)
                frame[sym] = {'prefixes':pair}
            events[str(t)] = frame
        jobs = []
        seq = list(refs.items())
        for off in range(0,len(seq),24):
            batch = dict(seq[off:off+24])
            path = tmp/f'{label}-{off}.json'
            path.write_text(json.dumps(dict(tasks=batch,dataset={x['group']:dataset[x['group']] for x in batch.values()}),separators=(',',':')),encoding='utf8')
            jobs.append(path)
        def run(path):
            cmd = ['node','--permission','--allow-worker','--allow-fs-read='+str(tmp),'--allow-fs-read='+str(DEFAULT/'node_modules'),str(worker),str(jobfile),str(path),str(engine),'1']
            res = subprocess.run(cmd,check=True,capture_output=True)
            obj = json.loads(res.stdout)
            if 'results' not in obj:
                raise RuntimeError((path.name,obj))
            return dict(obj['results'])
        states = {}
        with ThreadPoolExecutor(max_workers=3) as pool:
            for batch in pool.map(run,jobs):
                states.update(batch)
        assert set(states) == set(refs) and len(events) == 336
        blocks[label] = dict(states=states,clocks=events)
    return dict(blocks=blocks,original_worker=original_worker,observer=sha256(text.encode()).hexdigest(),source=SOURCE_SHA,engine=digest)


def classify(previous, now, clock):
    old, new, closed = previous['open'], now['open'], now['lastClosed']
    if not old or new:
        return 'not_liquidated', None
    if Counter(tuple(e) for e in old) != Counter(tuple(e[:4]) for e in closed):
        return 'inexact_lot_match', None
    assert all(q[5]==clock-2100 and q[3]<q[5] for q in closed)
    sides = {1 if q[1]>0 else -1 for q in closed}
    if len(sides)!=1:
        return 'mixed_lots',None
    gain = turnover = D(0)
    for _,qty,entry,_,exit_price,_,_ in closed:
        q,a,b = map(lambda x:D(str(x)),(qty,entry,exit_price))
        gain += q*(b-a)
        turnover += abs(q)*(b+a)
    if gain <= D('0.001335')*turnover:
        return 'insufficient_profit',None
    return 'signal',dict(side=-sides.pop(),gross=str(gain),turnover=str(turnover))


def classify_blocks(source):
    out = {}
    for label, data in source['blocks'].items():
        counts, anchor_counts, events = Counter(), Counter(), []
        for key, frame in sorted(data['clocks'].items()):
            t = int(key)
            anchors, unknown = {}, False
            for sym, rec in frame.items():
                if 'unknown' in rec:
                    unknown=True
                    anchor_counts['missing']+=1
                    continue
                a,b = (data['states'][k] for k in rec['prefixes'])
                state, op = classify(a,b,t)
                anchor_counts[state]+=1
                if op: anchors[sym]=op
            signs = {a['side'] for a in anchors.values()}
            verdict = 'unknown' if unknown else 'conflict' if len(signs)>1 else 'signal' if signs else 'no_signal'
            counts[verdict]+=1
            if verdict=='signal':
                events.append(dict(t=t,anchors=anchors,sides=dict.fromkeys(COINS,signs.pop())))
        out[label]=dict(counts=dict(counts),anchors=dict(anchor_counts),events=events)
    return dict(blocks=out)


def score(classifications, markets):
    terms = load(HERE/'openlot_802_market.json.gz')['products']
    out={}
    for label,b in classifications['blocks'].items():
        tape,_ = markets[label]
        venues={}
        for v in ('demo','production'):
            arms={a:evaluate(b['events'],terms[v],tape,v,a) for a in ('candidate','reversed','all_long')}
            caps=[]
            for e, model in zip(b['events'],arms['candidate']['events'],strict=True):
                x=model['standalone'];t=e['t'];assert t==model['t']
                if x['status']!='modeled':
                    caps.append(x['status']);continue
                if e['sides']['BTCUSD']<0:
                    caps.append('sell_limit_unknown');continue
                limits=buy_caps(t,v,tape,terms[v])
                caps.append('compatible_buy_open' if all(D(str(x['legs'][s]['entry']))<=limits[s] for s in COINS) else 'incompatible_buy_open')
            venues[v]=dict(arms=arms,caps=caps)
        out[label]=dict(**b,venues=venues)
    return out


def main():
    build='--build' in sys.argv
    inputs=HERE/(PREFIX+'inputs.json.gz');result=HERE/(PREFIX+'results.json.gz');states=HERE/(PREFIX+'states.json.gz')
    if build or '--source' in sys.argv or '--raw' in sys.argv:
        markets,n=raw()
        assert n==0
    if build or '--source' in sys.argv:
        with TemporaryDirectory(dir=F,prefix='flat-excursion-') as tmp:
            z=make_source(Path(tmp),markets)
        if build: seal(states,z)
        else: assert z==load(states)
    source=load(states)
    signals=classify_blocks(source)
    if build or '--raw' in sys.argv:
        compact=project(markets,signals)
        if build: seal(inputs,compact)
        else: assert compact==load(inputs)
    else:
        markets=unpack(load(inputs))
    scored=score(signals,markets)
    def sha(p):return sha256(p.read_bytes()).hexdigest()
    protocol=(HERE/(PREFIX+'protocol.md')).read_bytes().replace(b'\r\n',b'\n')
    final=dict(blocks=scored,inputs=sha(inputs),states=sha(states),protocol_lf_sha=sha256(protocol).hexdigest())
    if build: seal(result,final)
    assert final==load(result)
    for k,b in scored.items():
        print(k,b['counts'],b['anchors'])
        for v,m in b['venues'].items():
            a=m['arms']['candidate'];print(v,a['standalone'],a['account']['terminal_net'],Counter(m['caps']))


if __name__=='__main__':main()
