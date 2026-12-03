"""Owner pause checkpoint. Reuse the actual available original native/API receipt prefix."""
from lead_roster_replay import *
from lead_roster_checks import verify
P=ROOT/'lead_roster_pause_market.json.gz';O=ROOT/'lead_roster_pause_results.json'
def seal():
    source=read(F/'source.json');assert source['returncode']==1 and (F/'STOP').exists() and (F/'observer-finish.json').exists()
    run,=F.glob('run-*');st=read(run/'status.json');records=[];chunks=[];total=last=0;receipt_regressions=[]
    for fn in sorted([*run.glob('*.jsonl.gz'),*run.glob('*.open.jsonl')]):
        raw=fn.read_bytes();text=gzip.decompress(raw) if fn.suffix=='.gz' else raw
        ll=[line for line in text.splitlines(keepends=True) if line.endswith(b'\n')]
        for line in ll:
            q=json.loads(line);total+=1;assert q['observation_seq']==total
            if q['received_ms']<last:receipt_regressions.append([total,last,q['received_ms']])
            last=q['received_ms']
            if q['kind'] in ('book','mark','control'):records.append(shrink(q))
        chunks.append(dict(file=fn.name,sha256=sha(raw),uncompressed_sha256=sha(text),rows=len(ll),tail_unsealed=fn.suffix=='.jsonl',incomplete_bytes=len(text)-sum(map(len,ll))))
    reg=(ROOT/'lead_roster_protocol.md').read_bytes();assert sha(reg)==source['protocol']
    data=dict(source={k:v for k,v in source.items() if k not in ('node_pid','pid')},protocol=reg.hex(),market={k:st[k] for k in ('source','start_ms','symbols','channels','program_sha256')},total_rows=total,records=records,products=read(F/'products.json'),stop=(F/'STOP').read_text(),last_observed_host_ms=last,windows={})
    data['market']['chunks']=chunks;data['receipt_regressions']=receipt_regressions
    assert all(min(r[1:])>(T[0]+600+10)*1000 for r in receipt_regressions)
    def optional(f):return read(f) if f.exists() else None
    for t in T:
        phases={str(u):dict(probe=optional(F/f'probe-{u}.json'),native=optional(F/f'phase-{u}.json')) for u in (t-10,t,t+600)}
        data['windows'][str(t)]=dict(phases=phases,binance=optional(F/f'binance-{t}.json'),witness=optional(F/f'witness-{t}.json'),seal=optional(F/f'seal-{t}.json'))
    checkpoint=F/f'lead_roster_window_{T[0]}.json.gz'
    data['first_deadline_checkpoint_sha256']=sha(checkpoint.read_bytes());assert data['first_deadline_checkpoint_sha256']=='627551c67526bee6f9ed040db0e813181517c7f726a4a9c68483ab49460786fd'
    raw=blob(data)
    if P.exists():assert gzip.decompress(P.read_bytes())==raw
    else:P.write_bytes(gzip.compress(raw,mtime=0))
    return data

def run():
    z=seal() if '--seal' in sys.argv else json.loads(gzip.decompress(P.read_bytes()))
    a,b=T;first=z['windows'][str(a)];second=z['windows'][str(b)]
    assert first['seal'] and second['seal'] is None and second['witness'] is None
    assert z['source']['finished'][0]/1e9<b-10 and second['binance'] is not None
    assert all(s['native'] is None for s in second['phases'].values())
    scored=summarize(z,P)
    scored.update(completed_ten_minute_windows=1,scheduled_windows=2,second_status='owner_paused_before_selection',last_observed_host_ms=z['last_observed_host_ms'])
    if O.exists():assert read(O)==scored
    else:save(O,scored)
    verified=verify(P,O,[a])
    assert scored['windows'][str(b)]['paths']['selected']['state']=='unverified_preentry_witness'
    assert verified['side_endpoints']==2
    print('market events',z['total_rows'],'last ms',z['last_observed_host_ms'],'market bytes',P.stat().st_size,'market hash',sha(P.read_bytes()),'result hash',sha(O.read_bytes()),'independent',verified)
if __name__=='__main__':run()

