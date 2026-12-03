"""Reconcile native book/mark bounds, Binance receipts, signed witnesses and actual deadlines."""
import gzip,json,sys
from pathlib import Path
from roster_books import *
from roster_books_ioc import marks_at,score
from roster_books_replay import shrink,restore,markout
from lead_roster import choose
from lead_roster_socket import F,T
PACK=ROOT/'lead_roster_market.json.gz';RESULT=ROOT/'lead_roster_results.json'

def capture():
    source=read(F/'source.json');run,=F.glob('run-*');st=read(run/'status.json')
    assert source['returncode']==0 and st['terminal']=='duration_reached' and st['program_sha256']==source['recorder']
    assert sha((F/'five.mjs').read_bytes())==source['recorder']
    compact=[];prev=0;last=0
    for ck in st['chunks']:
        raw=(run/ck['file']).read_bytes();assert sha(raw)==ck['sha256']
        unz=gzip.decompress(raw);assert sha(unz)==ck['uncompressed_sha256'];lines=unz.splitlines();assert len(lines)==ck['rows']
        for line in lines:
            q=json.loads(line);assert q['observation_seq']==prev+1 and q['received_ms']>=last
            prev+=1;last=q['received_ms']
            if q['kind'] in ('book','control','mark'):compact.append(shrink(q))
    meta=read(F/'products.json');assert sha((F/'products.raw').read_bytes())==meta['sha256']
    reg=(ROOT/'lead_roster_protocol.md').read_bytes();assert sha(reg)==source['protocol']
    ob=read(F/'observer.json');assert sha((ROOT/'lead_roster.py').read_bytes())==ob['code_sha256']
    info=dict(protocol=reg.hex(),source={k:v for k,v in source.items() if k not in ('pid','node_pid')},market={k:st[k] for k in ('source','start_ms','nominal_end_ms','symbols','channels','program_sha256','terminal','chunks')},observer_sha256=ob['code_sha256'],total_rows=prev,records=compact,products=meta,windows={})
    for t in T:
        def optional(path):return read(path) if path.is_file() else None
        phases={str(u):dict(probe=optional(F/f'probe-{u}.json'),native=optional(F/f'phase-{u}.json')) for u in (t-10,t,t+600)}
        obs=optional(F/f'witness-{t}.json');seal=optional(F/f'seal-{t}.json');raw=optional(F/f'binance-{t}.json')
        info['windows'][str(t)]=dict(phases=phases,binance=raw,witness=obs,seal=seal)
    gz=gzip.compress(blob(info),mtime=0)
    if PACK.exists():assert gzip.decompress(PACK.read_bytes())==blob(info)
    else:PACK.write_bytes(gz)
    return info

def summarize(pack,evidence_path=PACK):
    ref=pack['source']['reference'];products=pack['products']['products']
    reg=bytes.fromhex(pack['protocol']);assert sha(reg)==pack['source']['protocol'] and reg.replace(b'\r\n',b'\n')==(ROOT/'lead_roster_protocol.md').read_bytes().replace(b'\r\n',b'\n')
    records=list(map(restore,pack['records']));results={}
    for t in T:
        w=pack['windows'][str(t)];prior=w['witness'];seal=w['seal'];raw=w['binance']
        ph={};offset={};marks={}
        for u in (t-10,t,t+600):
            state=w['phases'][str(u)];pre=state['probe'];bounds=calibrated(pre,ref,u,True)['range_ms'] if pre else None
            native=phase(u,records,bounds);mark=marks_at(u,records,bounds)
            if state['native'] is not None:assert state['native']==dict(books=native,marks=mark)
            else:native={s:dict(reasons=['missing_live_phase'],books=[]) for s in FIVE};mark={s:[] for s in FIVE}
            ph[u]=native;offset[u]=bounds;marks[u]=mark
        cal=offset[t-10];witnessed=False;decision=None
        if raw is not None and prior is not None and seal:
            assert prior['binance_sha256']==sha(blob(raw)) and sha(blob(prior))==seal['sha256']
            decision=choose(t,raw,ph[t-10],marks[t-10],products,cal,ref)
            assert prior['value']==decision and prior['t']==t
            end=seal['finished'];witnessed=bool(offset[t] and end[0]/1e9+offset[t][1]/1000<t and abs((end[0]-ref[0])-(end[1]-ref[1]))<=10_000_000)
        diag={};en=ph[t];ex=ph[t+600]
        for s in FIVE:
            item=dict(entry_errors=en[s]['reasons'],exit_errors=ex[s]['reasons'],
                      entry_obs=[q['observation_seq'] for q in en[s]['books']],exit_obs=[q['observation_seq'] for q in ex[s]['books']])
            for d,tag in [(1,'long'),(-1,'short')]:
                z=markout([s],{s:d},en,ex,products)
                item[tag]=z['portfolio'] if z else None
            diag[s]=item
        paths={};public_entry=None
        if decision:
            public_entry=score(decision['pre_ioc'],en,marks[t],products,decision['ioc']['diag'])
        for key in ('selected','fixed'):
            path=dict(state='unverified_preentry_witness',roster=None,public_endpoint=None,private_pnl=None)
            if witnessed:
                choice=decision[key]
                if not choice:path['state']='abstained'
                else:
                    ss=choice['roster'];sd=choice['side'];path['roster']=ss
                    ok=next((o for o in public_entry['options'] if o['roster']==ss),None)
                    clocks=[int(products[s]['product_specs']['rate_exchange_interval']) for s in ss]
                    if any(t//v!=(t+600)//v for v in clocks):path['state']='funding_veto'
                    elif ok is None or not ok['eligible']:path['state']='entry_blocked'
                    else:
                        z=markout(ss,sd,en,ex,products)
                        path.update(state='public_endpoint' if z else 'unavailable_exit',public_endpoint=z,cap_reserve=ok['cap_budget'])
            paths[key]=path
        results[str(t)]=dict(witnessed=witnessed,decision=decision,entry_plan=public_entry,source_bounds_ms={str(u):offset[u] for u in offset},paths=paths,coin_endpoints=diag)
    return dict(protocol=pack['source']['protocol'],evidence_sha256=sha(evidence_path.read_bytes()),windows=results,orders=0,private_pnl=None)
if __name__=='__main__':
    info=capture() if '--seal' in sys.argv else json.loads(gzip.decompress(PACK.read_bytes()));result=summarize(info)
    if RESULT.exists():assert read(RESULT)==result
    else:save(RESULT,result)
    print(len(result['windows']),PACK.stat().st_size,sha(RESULT.read_bytes()))

