"""Seal one actually completed prospective window without depending on a later window."""
from aligned_pair_checks import provider_bounds, options
from roster_books import ROOT,read,sha,blob,phase,FIVE
from roster_books_ioc import marks_at,marks_tape
from roster_books_replay import markout
from lead_roster import F,T,choose,rows,save,calibrated
import gzip,sys

def single(t):
    assert t in T
    rec=read(F/'source.json');ref=rec['reference'];meta=read(F/'products.json');p=meta['products']
    books=rows(F);marks=marks_tape(F);summary={};ph={};mo={};wire={}
    for u in (t-10,t,t+600):
        e=read(F/f'probe-{u}.json');saved=read(F/f'phase-{u}.json')
        off=calibrated(e,ref,u,True)['range_ms']
        ph[u]=phase(u,books,off);mo[u]=marks_at(u,marks,off)
        assert saved==dict(books=ph[u],marks=mo[u])
        if off:
            q=provider_bounds(e,ref,u,True);assert max(abs(float(a)-b) for a,b in zip(q,off))<.001
        wire[str(u)]=dict(before=e,native=saved,offset_ms=off)
    data=read(F/f'binance-{t}.json');obs=read(F/f'witness-{t}.json');seal=read(F/f'seal-{t}.json')
    assert obs['value']==choose(t,data,ph[t-10],mo[t-10],p,wire[str(t-10)]['offset_ms'],ref)
    assert sha(blob(obs))==seal['sha256'] and sha(blob(data))==obs['binance_sha256']
    for s in FIVE:
        r={}
        for direction in (-1,1):
            item=markout([s],{s:direction},ph[t],ph[t+600],p)
            r[str(direction)]=None if item is None else item['portfolio']
        summary[s]=r
    record=dict(slot=t,deadline=t+600,protocol=rec['protocol'],source=rec['recorder'],designation='partial_at_original_deadline',funding_schedule={s:p[s]['product_specs']['rate_exchange_interval'] for s in FIVE},before=ref,market=wire,binance=data,input_sha256=obs['binance_sha256'],witness=obs,seal=seal,endpoints=summary,actual_orders=0,account_pnl=None)
    compressed=gzip.compress(blob(record),mtime=0);target=F/f'lead_roster_window_{t}.json.gz'
    if target.exists():assert gzip.decompress(target.read_bytes())==blob(record)
    else:target.write_bytes(compressed)
    return dict(sha256=sha(target.read_bytes()),priced=sum(bool(r['1']) for r in summary.values()),all=summary)
if __name__=='__main__':
    z=single(int(sys.argv[1]));print(z['sha256'],z['priced'],{s:{d:q['net'] if q else None for d,q in v.items()} for s,v in z['all'].items()})
