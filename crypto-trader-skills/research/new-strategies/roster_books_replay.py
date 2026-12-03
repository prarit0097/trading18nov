"""Offline archive, endpoint accounting, and reproduction of original selection witnesses."""
import sys
from itertools import product
from roster_books import *
from roster_books_ioc import marks_at,score
from roster_books_funding import establishes

PACK=ROOT/'roster_books_market.json.gz'
RESULT=ROOT/'roster_books_results.json'
BOOK_FIELDS='observation_seq received_ms connection symbol publish_us exchange_us bid bid_contracts ask ask_contracts fresh'.split()
MARK_FIELDS='observation_seq received_ms connection symbol publish_us exchange_us price fresh'.split()

def shrink(row):
    if row['kind']=='control':return row
    fields=BOOK_FIELDS if row['kind']=='book' else MARK_FIELDS
    assert set(row)==set(fields+['kind'])
    return [row['kind'][0],*(row[k] for k in fields)]

def restore(q):
    if isinstance(q,dict):return q
    kind='book' if q[0]=='b' else 'mark';assert q[0] in ('b','m')
    return dict(zip(BOOK_FIELDS if kind=='book' else MARK_FIELDS,q[1:]),kind=kind)

def pack():
    run,=SCRATCH.glob('run-*');status=read(run/'status.json')
    assert status['terminal']=='duration_reached'
    allrows=[]
    for c in status['chunks']:
        packed=(run/c['file']).read_bytes();raw=gzip.decompress(packed)
        assert sha(packed)==c['sha256'] and sha(raw)==c['uncompressed_sha256']
        ss=[json.loads(line) for line in raw.splitlines()];assert len(ss)==c['rows']
        allrows.extend(ss)
    assert [r['observation_seq'] for r in allrows]==list(range(1,len(allrows)+1))
    assert all(a['received_ms']<=b['received_ms'] for a,b in zip(allrows,allrows[1:]))
    worker=read(SCRATCH/'worker.json')
    assert worker['returncode']==0 and worker['recorder_sha256']==status['program_sha256']
    meta=read(SCRATCH/'products.json');assert sha((SCRATCH/'products.raw').read_bytes())==meta['sha256']
    records=[shrink(r) for r in allrows if r['kind'] in ('book','mark','control')]
    clocks=sorted({t+dt for t in SLOTS for dt in (-120,-10,0,600)})
    info=dict(worker={k:worker[k] for k in ('protocol','reference','recorder_sha256','original_sha256','deadline','done')},source={k:status[k] for k in ('source','channels','symbols','start_ms','nominal_end_ms','program_sha256','chunks','counts','terminal')},n_rows=len(allrows),records=records,meta=meta,
              funding=read(SCRATCH/'funding-evidence.json'),clock={str(t):read(SCRATCH/f'probe-{t}.json') for t in clocks},witnesses={})
    for t in SLOTS:
        info['witnesses'][str(t)]={}
        for name,file,seal in [('base','witness','witness-seal'),('ioc','ioc-witness','ioc-seal')]:
            path=SCRATCH/f'{file}-{t}.json';sealpath=SCRATCH/f'{seal}-{t}.json'
            if not path.exists() or not sealpath.exists():
                info['witnesses'][str(t)][name]=None;continue
            obs=read(path);version=read(sealpath);assert sha(path.read_bytes())==version['sha256']
            info['witnesses'][str(t)][name]=dict(witness=obs,seal=version)
    info['registration_bytes']={name:(ROOT/name).read_bytes().hex() for name in ('roster_books_protocol.md','roster_books_ioc_protocol.md','roster_books_diagnostic_note.md')}
    info['ioc_registration']=read(SCRATCH/'ioc-worker.json')
    b=blob(info);z=gzip.compress(b,mtime=0)
    if PACK.exists():assert gzip.decompress(PACK.read_bytes())==b
    else:PACK.write_bytes(z)
    return info

def markout(roster,side,en,ex,p):
    detail={}
    for s in roster:
        if en[s]['reasons'] or ex[s]['reasons']:return None
        buy,sell=('ask','bid') if side[s]>0 else ('bid','ask')
        grid=[(D(a[buy]),D(b[sell])) for a,b in product(en[s]['books'],ex[s]['books'])]
        q=terms(s,p);values=[]
        for a,b in grid:
            gross=q*side[s]*(b-a);commission=q*(a+b)*fee(p[s]);slip=q*(a+b)*DRAG
            values.append((gross,commission,slip,gross-commission-slip,gross-(commission+slip)*D('1.5')))
        detail[s]={k:[str(min(v)),str(max(v))] for k,v in zip(('gross','fee','drag','net','stress'),zip(*values))}
    portfolio={k:[str(sum(D(detail[s][k][i]) for s in roster)) for i in (0,1)] for k in detail[roster[0]]}
    return dict(legs=detail,portfolio=portfolio)

def analyze(pack):
    norm=lambda data: data.replace(b'\r\n', b'\n')
    sources={name:bytes.fromhex(raw) for name,raw in pack['registration_bytes'].items()}
    assert all(norm((ROOT/name).read_bytes())==norm(raw) for name,raw in sources.items())
    assert sha(sources[PROTOCOL.name])==pack['worker']['protocol']
    assert sha(sources['roster_books_ioc_protocol.md'])==pack['ioc_registration']['protocol']
    rows=[restore(q) for q in pack['records']];p=pack['meta']['products'];ref=pack['worker']['reference']
    assert sorted(p)==FIVE
    phases={};out={}
    for t in sorted(map(int,pack['clock'])):
        off=calibrated(pack['clock'][str(t)],ref,t,True)['range_ms'];ph=phase(t,rows,off);ms=marks_at(t,rows,off)
        phases[t]=(off,ph,ms)
    for t in SLOTS:
        anchor=phases[t-120][1];d_off,dec,md=phases[t-10];e_off,en,me=phases[t];ex=phases[t+600][1]
        sel=select(anchor,dec,p);ioc=score(sel,dec,md,p);ioce=score(sel,en,me,p,ioc['diag'])
        witness=pack['witnesses'][str(t)];ready={}
        for kind,result in [('base',sel),('ioc',ioc)]:
            st=witness[kind]
            if st is None:ready[kind]=False;continue
            assert st['witness']['selection']==result and st['seal']['sha256']==sha(blob(st['witness']))
            wall,mono=st['seal']['finished']
            ready[kind]=bool(e_off and wall/1e9+e_off[1]/1000<t and abs((wall-ref[0])-(mono-ref[1]))<10_000_000)
        fund={s:establishes(pack['funding'][s],p[s],t) for s in FIVE}
        for s,info in fund.items():
            interval=int(p[s]['product_specs']['rate_exchange_interval'])
            info['documented_grid_clear']=info['available_before_entry'] and ((s!='DOGEUSD' and interval==28800) or (s=='DOGEUSD' and interval==3600 and info['consistent'])) and info['hold_clear']
        paths={}
        for k,selected,advanced in [('base',sel,False),('ioc',ioc,True)]:
            for arm in (('selected','fixed','omit_btc') if advanced else ('selected','fixed')):
                h=selected[arm];status='no_eligible_witness';pnl=risk=None
                if h is not None:
                    rr=h['roster'];sd=h['side'];status='untimely_witness'
                    if ready[k]:
                        if any(en[s]['reasons'] for s in rr):status='entry_book_unavailable'
                        elif not all(fund[s]['documented_grid_clear'] for s in rr):status='funding_unverified'
                        elif advanced and not any(x['roster']==rr and x['eligible'] for x in ioce['options']):status='entry_ioc_rejected'
                        else:
                            risk=budget(rr,sd,en,p)
                            if risk is None:status='risk_blocked'
                            else:
                                pnl=markout(rr,sd,en,ex,p)
                                status='observed_endpoint' if pnl else 'exit_unavailable'
                paths[k+'_'+arm]=dict(status=status,decision=h,entry_budget=risk,public_markout=pnl,account_pnl=None,protected_path=None)
        diagnostics={}
        for name,roster in [('fixed',sorted(FIX)),('omit_btc',sorted(set(FIVE)-{'BTCUSD'}))]:
            sd={s:sel['legs'][s]['side'] for s in roster if s in sel['legs']}
            decision=next((o for o in sel['options'] if o['roster']==roster),None)
            selection_ioc={s:ioc['diag'][s][str(sd[s])]['reasons'] for s in sd}
            at_entry={s:ioce['diag'][s][str(sd[s])]['reasons'] for s in sd}
            ready_diag=ready['base'] and len(sd)==4 and decision and decision['risk'] is not None and all(fund[s]['documented_grid_clear'] for s in roster)
            endpoints=all(not ph[s]['reasons'] for ph in (en,ex) for s in roster)
            risk=budget(roster,sd,en,p) if ready_diag and endpoints else None
            diag_pnl=markout(roster,sd,en,ex,p) if risk else None
            diagnostics[name]=dict(roster=roster,side=sd,decision=decision,selection_ioc=selection_ioc,entry_ioc=at_entry,both_endpoint_books=bool(endpoints),entry_risk=risk,hypothetical_quote_markout=diag_pnl,counted_in_wins=False)
        out[str(t)]=dict(endpoint_diagnostics=diagnostics,selection=sel,ioc=ioc,ioc_entry=ioce,timely=ready,funding=fund,paths=paths,
                         phases={k:{s:dict(reasons=ph[s]['reasons'],mark_count=len(mm[s]),book_sequences=[q['observation_seq'] for q in ph[s]['books']],age_ms=[(tt*10**6-q['exchange_us'])/1000 for q in ph[s]['books']]) for s in FIVE} for k,tt in [('anchor',t-120),('decision',t-10),('entry',t),('exit',t+600)] for _,ph,mm in [phases[tt]]})
    return dict(source_sha256=sha(PACK.read_bytes()),windows=out,orders=0,account_pnl=None)

if __name__=='__main__':
    evidence=pack() if '--seal' in sys.argv else json.loads(gzip.decompress(PACK.read_bytes()))
    result=analyze(evidence)
    if RESULT.exists():assert read(RESULT)==result
    else:save(RESULT,result)
    print('windows',len(result['windows']),'market bytes',PACK.stat().st_size,'result sha256',sha(RESULT.read_bytes()))


