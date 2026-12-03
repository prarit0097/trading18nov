"""Save completed original paired samples locally without imputing future observations."""
from paired_clock import *
from paired_clock_checks import provider_bounds,evidence_index,inspect
import sys,time
def run(n):
    assert n in (10,20,30) and time.time()>T[n-1]+2
    src=read(F/'registration.json');terms=read(F/'products.json')['products'];limit=(T[n-1]+2)*1000
    raw=(F/'native.jsonl').read_bytes();rows=[];prefix=[]
    for line in raw.splitlines(keepends=True):
        if not line.endswith(b'\n'):break
        q=json.loads(line)
        if q['wall_ms']>limit:break
        rows.append(q);prefix.append(line)
    idx=evidence_index(rows);stats=Counter();results=[]
    for t in T[:n]:
        joined={}
        for mode,ref in [('fresh',t),('aging',BASE)]:
            pre=read(F/f'probe-{ref}.json');value=arm(rows,terms,t,pre,src['reference'])
            if value['state']=='measured':
                bd=provider_bounds(pre,src['reference'],t,True)
                inspect(value,idx,terms,t,bd,stats)
            joined[mode]=value
        results.append(dict(t=t,**joined))
    c,unused=classify(results)
    dest=F/f'block-{n}.json.gz'
    freeze(dest,blob(dict(original_prefix_sha256=sha(b''.join(prefix)),samples=n,end=T[n-1],cases=results,counts=c['all'],verified=stats)))
    print(n,sha(dest.read_bytes()),'34',c['all']['phase34']['counts'],'other',c['all']['phase012']['counts'],dict(stats))
if __name__=='__main__':run(int(sys.argv[1]))
