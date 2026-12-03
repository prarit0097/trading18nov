"""Score and publish original registered depth windows and an auditable compact tape."""
from datetime import datetime,timezone
from collections import Counter
from itertools import product
import sys
from sweep_depletion import *
from roster_books_replay import markout
from pathlib import Path
EARLY=[int(datetime(2026,12,3,3,m,tzinfo=timezone.utc).timestamp()) for m in (20,30,40)]
HP=F.parent/'depth-replenishment-dec03/tape.jsonl.gz'
H=ROOT/'sweep_depletion_early.json.gz';P=ROOT/'sweep_depletion_market.json.gz';OUT=ROOT/'sweep_depletion_results.json'
def freeze(path,value):
    raw=blob(value)
    if path.exists():assert gzip.decompress(path.read_bytes())==raw
    else:path.write_bytes(gzip.compress(raw,mtime=0))

def evaluate(t,ph,products,decision,confirmed,historical=False):
    en={s:top(q) for s,q in ph[t].items()};ex={s:top(q) for s,q in ph[t+600].items()}
    outcomes={};diagnostic={}
    for s,rec in decision['legs'].items():
        d=rec['side'];enabled=d and rec['room'] is not None
        perf=markout([s],{s:d},en,ex,products) if enabled else None
        diagnostic[s]=dict(side=d,depth_projection=rec['room'],entry_issues=en[s]['reasons'],exit_issues=ex[s]['reasons'],net=perf['portfolio'] if perf else None)
    entry_check=public_checks(ph[t],products,decision['ioc'])
    for name in ('selected','fixed'):
        arm=decision[name];state='historical_diagnostic_only' if historical else 'abstained' if confirmed else 'unverified_preentry_witness';performance=risk=None
        if not historical and confirmed and arm:
            ss=arm['roster'];ds=arm['sides']
            bad=any(entry_check[s][str(ds[s])]['reasons'] for s in ss)
            if bad:state='entry_ioc_veto'
            elif any(t//int(products[s]['product_specs']['rate_exchange_interval'])!=(t+600)//int(products[s]['product_specs']['rate_exchange_interval']) for s in ss):state='funding_veto'
            else:
                risk=cap_budget(ss,ds,entry_check,products)
                if not risk:state='entry_risk_veto'
                else:
                    performance=markout(ss,ds,en,ex,products);state='public_endpoint' if performance else 'missing_exit'
        outcomes[name]=dict(state=state,public_endpoint=performance,entry_risk=risk,realized_pnl=None)
    return dict(decision=decision,witnessed=confirmed,diagnostic=diagnostic,outcomes=outcomes)

def history(capture=False):
    if capture:
        rr=tape(HP);term=read(HP.parent/'terminal.json');assert len(rr)==term['records'] and rr[-1]['message']['reason']==term['terminal']
        assert list(range(len(rr)))==[r['sequence'] for r in rr] and all(a['wall_ms']<=b['wall_ms'] and a['mono_us']<=b['mono_us'] for a,b in zip(rr,rr[1:]))
        products=read(F/'products.json')['products']
        all_ph={str(t):{str(u):at(u,rr,FIX,local=True) for u in (t-70,t-10,t,t+600)} for t in EARLY}
        freeze(H,dict(source_sha256=sha(HP.read_bytes()),records=len(rr),terms=products,phase=all_ph,terminal=term))
    h=json.loads(gzip.decompress(H.read_bytes()));results={}
    for t in EARLY:
        ph={int(u):d for u,d in h['phase'][str(t)].items()}
        dec=decide(ph[t-70],ph[t-10],h['terms']);results[str(t)]=evaluate(t,ph,h['terms'],dec,False,True)
    return results
def collect_source():
    s=read(F/'source.json');rr=tape(F/'native.jsonl');term=read(F/'terminal.json')
    assert s['code']==0 and term['reason']=='deadline' and term['records']==len(rr) and list(range(len(rr)))==[r['sequence'] for r in rr]
    assert all(a['mono_us']<=b['mono_us'] for a,b in zip(rr,rr[1:]))
    regs=(ROOT/'sweep_depletion_protocol.md').read_bytes();assert sha(regs)==s['protocol']
    ob=read(F/'observer.json');assert sha((ROOT/'sweep_depletion.py').read_bytes())==ob['program']
    public=dict(registration=regs.hex(),recorder=s['program'],strategy=ob['program'],source_sha256=sha((F/'native.jsonl').read_bytes()),records=len(rr),terminal=term,meta=read(F/'products.json'),reference=s['reference'],windows={})
    for t in T:
        phs={}
        for u in (t-70,t-10,t,t+600):
            probe_=read(F/f'probe-{u}.json');bound=calibrated(probe_,s['reference'],u,True)['range_ms']
            phase=at(u,rr,FIVE,bound);assert phase==read(F/f'phase-{u}.json')
            phs[str(u)]=dict(phase=phase,probe=probe_,offset=bound)
        w=read(F/f'witness-{t}.json');seal=read(F/f'seal-{t}.json');assert sha(blob(w))==seal['sha256']
        public['windows'][str(t)]=dict(phases=phs,witness=w,seal=seal)
    freeze(P,public)

def score_all():
    old=history();source=json.loads(gzip.decompress(P.read_bytes()));term=source['meta']['products'];new={}
    norm=lambda b:b.replace(b'\r\n',b'\n')
    assert norm(bytes.fromhex(source['registration']))==norm((ROOT/'sweep_depletion_protocol.md').read_bytes())
    for t in T:
        item=source['windows'][str(t)];ph={int(u):r['phase'] for u,r in item['phases'].items()}
        w=item['witness'];se=item['seal'];dec=decide(ph[t-70],ph[t-10],term)
        assert sha(blob(w))==se['sha256'] and w['decision']==dec and w['t']==t
        off=item['phases'][str(t)]['offset'];ref=source['reference'];wall,mono=se['done']
        witnessed=bool(off and wall/1e9+off[1]/1000<t and abs((wall-ref[0])-(mono-ref[1]))<10_000_000)
        new[str(t)]=evaluate(t,ph,term,dec,witnessed)
    return dict(early=old,prospective=new,source_hashes=[sha(x.read_bytes()) for x in (H,P)],orders=0,realized_pnl=None)
if __name__=='__main__':
    if '--historical' in sys.argv:
        for t,r in history(True).items():print(t,[(s,q['side'],q['reason'],q['room']) for s,q in r['decision']['legs'].items()]);sys.stdout.flush()
    else:
        if '--seal' in sys.argv:collect_source()
        o=score_all()
        if OUT.exists():assert read(OUT)==o
        else:save(OUT,o)
        print('historical and prospective windows',len(o['early']),len(o['prospective']),'result',sha(OUT.read_bytes()))
