"""Seal only the prefix observed before the owner's pause and audit its three available clocks."""
import sys
from aligned_pair_checks import provider_bounds, options, violations
from roster_books import *
from roster_books_checks import fixture,inspect_options
from roster_books_ioc import marks_at,score
from roster_books_replay import shrink,restore

PACK=ROOT/'roster_books_pause.json.gz'
def snapshot():
    p,=SCRATCH.glob('run-*');w=read(SCRATCH/'worker.json')
    assert (SCRATCH/'STOP').exists() and w['returncode']==1
    stop=(SCRATCH/'STOP').read_text();chunks=[];records=[];n=0
    for f in sorted([*p.glob('*.jsonl.gz'),*p.glob('*.open.jsonl')]):
        payload=f.read_bytes();raw=gzip.decompress(payload) if f.suffix=='.gz' else payload
        lines=raw.splitlines(keepends=True);complete=[r for r in lines if r.endswith(b'\n')]
        for row in complete:
            r=json.loads(row);n+=1;assert n==r['observation_seq']
            if r['kind'] in ('control','book','mark'):records.append(shrink(r))
        chunks.append(dict(name=f.name,sha256=sha(payload),complete_rows=len(complete),unsealed_tail=f.suffix=='.jsonl',incomplete_last_line_bytes=len(raw)-sum(map(len,complete))))
    t=SLOTS[0];phases={}
    for u in (t-120,t-10,t):
        phases[str(u)]={'probe':read(SCRATCH/f'probe-{u}.json'),'books':read(SCRATCH/f'phase-{u}.json')}
    witness={}
    for n_,s_ in [('witness','witness-seal'),('ioc-witness','ioc-seal')]:
        a=read(SCRATCH/f'{n_}-{t}.json');b=read(SCRATCH/f'{s_}-{t}.json');assert b['sha256']==sha(blob(a))
        witness[n_]=dict(observation=a,seal=b)
    out=dict(records=records,original_record_count=n,chunks=chunks,source='wss://socket-ind-pub.testnet.deltaex.org',catalogue=read(SCRATCH/'products.json'),reference=w['reference'],finish=w['done'],stop=stop,phases=phases,witness=witness,missed=sorted(int(f.stem.split('-')[-1]) for f in SCRATCH.glob('failed-*.json')),registrations={name:(ROOT/name).read_bytes().hex() for name in ('roster_books_protocol.md','roster_books_ioc_protocol.md','roster_books_diagnostic_note.md')},recorder_sha256=w['recorder_sha256'],orders=0,qualifying_entries=0,account_pnl=None,deadline_observations=0)
    raw=blob(out)
    if not PACK.exists():PACK.write_bytes(gzip.compress(raw,mtime=0))
    else:assert gzip.decompress(PACK.read_bytes())==raw
    return out

def check(d):
    rr=[restore(x) for x in d['records']];t=SLOTS[0];p=d['catalogue']['products'];r=d['reference']
    assert d['missed']==[t+600,SLOTS[1]-10,SLOTS[1],SLOTS[1]+600]
    assert SLOTS[1]-120==t+600
    attest=d['witness'];ph={};marks={}
    for u in (t-120,t-10,t):
        obs=d['phases'][str(u)];offset=provider_bounds(obs['probe'],r,u,True)
        direct=phase(u,rr,list(map(float,offset)));assert direct==obs['books']
        marks[u]=marks_at(u,rr,list(map(float,offset)));ph[u]=direct
        for s in FIVE:
            opts=options([a for a in rr if a['kind']=='book' and a['symbol']==s],u,*offset)
            assert direct[s]['books']==opts and not violations(opts,u,offset)
    sel=select(ph[t-120],ph[t-10],p)
    advanced=score(sel,ph[t-10],marks[t-10],p)
    for name,which in [('witness',sel),('ioc-witness',advanced)]:
        a=attest[name]['observation'];b=attest[name]['seal'];assert sha(blob(a))==b['sha256']
        assert a['selection']==which and b['finished'][0]/1e9+float(offset[1])/1000<t
        assert which['selected'] is None and which['fixed'] is None
    signed=sel['legs'];assert set(signed)==set(FIVE) and all(d['side']==1 for d in signed.values())
    for s in FIVE:
        lo=ph[t-120][s]['books'];hi=ph[t-10][s]['books'];mid=lambda q:(D(q['ask'])+D(q['bid']))/2
        room=(min(map(mid,hi))-max(map(mid,lo))-max(D(q['ask'])-D(q['bid']) for q in hi)-max(D(q['ask']) for q in hi)*D('.00267'))*D(p[s]['contract_value'])*3
        assert D(signed[s]['room'])==room
    bb={s:q['books'] for s,q in ph[t-10].items()}
    inspect_options(sel,bb,p);inspect_options(sel,bb,p,advanced)
    assert 'spread_above_30bp' in advanced['diag']['BTCUSD']['1']['reasons'] and all(not advanced['diag'][s]['1']['reasons'] for s in set(FIVE)-{'BTCUSD'})
    return fixture(p)
if __name__=='__main__':
    d=snapshot() if '--seal' in sys.argv else json.loads(gzip.decompress(PACK.read_bytes()))
    print(check(d),len(d['records']),d['original_record_count'],PACK.stat().st_size,sha(PACK.read_bytes()))
