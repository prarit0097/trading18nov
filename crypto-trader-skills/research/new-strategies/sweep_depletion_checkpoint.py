"""Verify a completed original window and store its result even if a later window is paused."""
from sweep_depletion_replay import *
from sweep_depletion_checks import provider_bounds,check_model,fixtures
def checkpoint(t):
    assert t in T and fixtures()
    source=read(F/'source.json');prod=read(F/'products.json')['products'];rr=tape(F/'native.jsonl')
    probes={};phase={};off={}
    for u in (t-70,t-10,t,t+600):
        pre=read(F/f'probe-{u}.json');probes[str(u)]=pre
        b=calibrated(pre,source['reference'],u,True)['range_ms'];off[u]=provider_bounds(pre,source['reference'],u,True) if b else None
        phase[u]=at(u,rr,FIVE,b);assert phase[u]==read(F/f'phase-{u}.json')
    w=read(F/f'witness-{t}.json');seal=read(F/f'seal-{t}.json');assert sha(blob(w))==seal['sha256']
    model=decide(phase[t-70],phase[t-10],prod);assert model==w['decision']
    wall,mono=seal['done'];ref=source['reference'];seen=bool(off[t] and wall/1e9+float(off[t][1])/1000<t and abs(wall-ref[0]-mono+ref[1])<=10_000_000)
    scored=evaluate(t,phase,prod,model,seen);checks=Counter();check_model(t,prod,phase,scored,off,rr,checks)
    value=dict(utc=t,positions=scored,phases=phase,clock_probes=probes,original_witness=w,seal=seal,verification=checks)
    dest=F/f'sweep_depletion_window_{t}.json.gz';freeze(dest,value)
    print(sha(dest.read_bytes()),dict(checks),[(s,q['net']['net'] if q['net'] else None) for s,q in scored['diagnostic'].items()])
if __name__=='__main__':checkpoint(int(sys.argv[1]))
