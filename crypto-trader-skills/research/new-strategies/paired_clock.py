"""Measure fresh versus aging two-provider clock bounds over the exact same public L2 stream."""
from collections import Counter
from itertools import combinations,product
from pathlib import Path
import gzip,json,sys
from sweep_depletion import ROOT,FIVE,FIX,sha,blob,read,save,at,public_checks,cap_budget,calibrated
from paired_clock_capture import BASE,F,T
WIRE=ROOT/'paired_clock_wire.jsonl.gz';INPUT=ROOT/'paired_clock_inputs.json.gz';OUT=ROOT/'paired_clock_results.json.gz'

def freeze(path,raw):
    if path.exists():assert gzip.decompress(path.read_bytes())==raw
    else:path.write_bytes(gzip.compress(raw,mtime=0))
def capture():
    src=read(F/'registration.json');end=read(F/'end.json');native=read(F/'terminal.json')
    assert native['reason']=='deadline' and end['returncode']==0 and src['clocks']==T and src['common']==BASE
    text=(F/'native.jsonl').read_bytes();assert text.endswith(b'\n') and len(text.splitlines())==native['records']
    assert sha((F/'source.mjs').read_bytes())==src['reader']
    reg=(ROOT/'paired_clock_protocol.md').read_bytes();assert sha(reg)==src['protocol']
    freeze(WIRE,text)
    terms=read(F/'products.json');assert sha((F/'products.raw').read_bytes())==terms['sha256']
    snapshot=dict(source={k:v for k,v in src.items() if k not in ('pid','node')},terminal=native,registration=reg.hex(),wire_sha256=sha(WIRE.read_bytes()),original_sha256=sha(text),products=terms,probes={})
    for u in [BASE,*T]:
        f=F/f'probe-{u}.json';snapshot['probes'][str(u)]=read(f) if f.is_file() else None
    freeze(INPUT,blob(snapshot))
def arm(rr,terms,instant,probe,ref):
    if not probe:return dict(state='missing_probe')
    bound=calibrated(probe,ref,instant,True)
    if bound['range_ms'] is None:return dict(state='unverified_clock',provider_states=[q['state'] for q in bound['samples']])
    lo,hi=bound['range_ms'];ph=at(instant,rr,FIVE,[lo,hi]);iod=public_checks(ph,terms)
    by={};acceptable={}
    for s,v in ph.items():
        parts={}
        for field in ('books','marks'):
            rows=v[field];qs=[q['message'] for q in rows]
            lag=[(instant*1e6-q.get('lts',q['ts']))/1000 for q in qs]
            causal=[(q['wall_ms']*1000-q['message']['ts'])/1000+lo for q in rows]
            change_order=any(q.get('lts',q['ts'])>q['ts'] for q in qs)
            parts[field]=dict(issues=v[field+'_errors'],observations=[r['sequence'] for r in rows],worst_age_ms=max(lag,default=None),min_receipt_after_publication_ms=min(causal,default=None),
                              older_than_3s=any(x>3000 for x in lag),future_update=any(x<0 for x in lag),unproven_publication=any(x<0 for x in causal),bad_native_order=change_order)
        directions=[d for d in (-1,1) if not iod[s][str(d)]['reasons']]
        if directions:acceptable[s]=directions
        parts['sides']={str(d):iod[s][str(d)] for d in (-1,1)};by[s]=parts
    options=[]
    for ss in combinations(sorted(acceptable),4):
        for orientation in product(*(acceptable[s] for s in ss)):
            side=dict(zip(ss,orientation));risk=cap_budget(ss,side,iod,terms)
            if risk:options.append(dict(sides=side,risk=risk))
    return dict(state='measured',offset=[lo,hi],probe_age_s=instant-probe['finish'][0]/1e9,per_coin=by,
                flexible=bool(options),fixed=any(set(q['sides'])==set(FIX) for q in options),options=options)

def classify(scored):
    all_={}
    for block in ('1','2','3','all'):
        select=scored if block=='all' else scored[(int(block)-1)*10:int(block)*10]
        by={}
        for name in ('phase34','phase012','all'):
            cases=[q for q in select if name=='all' or (q['t']%5>=3)==(name=='phase34')]
            counter=Counter(scheduled=len(cases));coins={a:{b:Counter() for b in ('books','marks')} for a in ('fresh','aging')}
            for event in cases:
                for mode in ('fresh','aging'):
                    arm_=event[mode]
                    if arm_['state']!='measured':continue
                    counter[mode+'_measured']+=1
                    for k in ('flexible','fixed'):counter[mode+'_'+k]+=int(arm_[k])
                    for p in arm_['per_coin'].values():
                        for field,cc in coins[mode].items():
                            row=p[field];cc['coin_snapshots']+=1;cc['passed']+=int(not row['issues']);cc['packets_observed']+=bool(row['observations'])
                            for reason in ('older_than_3s','future_update','unproven_publication','bad_native_order'):cc[reason]+=int(row[reason])
                if any(event[m]['state']!='measured' for m in ('fresh','aging')):counter['unavailable']+=1;continue
                key={(True,True):'both_pass',(False,False):'both_fail',(True,False):'fresh_only',(False,True):'aging_only'}[(event['fresh']['flexible'],event['aging']['flexible'])]
                counter[key]+=1
            by[name]=dict(counts=dict(counter),channel_counts=coins)
        all_[block]=by
    h=all_['all']['phase34']['counts'];l=all_['all']['phase012']['counts']
    return all_,bool(all(all_[str(b)]['phase34']['counts'].get('fresh_flexible',0)>0 for b in (1,2,3)) and h.get('fresh_measured',0) and l.get('fresh_measured',0) and h.get('fresh_flexible',0)*l['fresh_measured']>l.get('fresh_flexible',0)*h['fresh_measured'])
def analyze():
    snap=json.loads(gzip.decompress(INPUT.read_bytes()));src=snap['source'];raw=gzip.decompress(WIRE.read_bytes())
    assert sha(raw)==snap['original_sha256'] and sha(WIRE.read_bytes())==snap['wire_sha256']
    received=[json.loads(line) for line in raw.splitlines()]
    assert [r['sequence'] for r in received]==list(range(len(received))) and all(a['wall_ms']<=b['wall_ms'] and a['mono_us']<=b['mono_us'] for a,b in zip(received,received[1:]))
    assert received[-1]['message']['reason']=='deadline' and len(received)==snap['terminal']['records']
    norm=lambda s:s.replace(b'\r\n',b'\n')
    assert norm(bytes.fromhex(snap['registration']))==norm((ROOT/'paired_clock_protocol.md').read_bytes()) and sha(bytes.fromhex(snap['registration']))==src['protocol']
    result=[]
    for t in T:
        modes={k:arm(received,snap['products']['products'],t,snap['probes'][str(u)],src['reference']) for k,u in [('fresh',t),('aging',BASE)]}
        result.append(dict(t=t,**modes))
    counts,passed=classify(result)
    return dict(inputs_sha256=sha(INPUT.read_bytes()),wire_sha256=sha(WIRE.read_bytes()),cases=result,summary=counts,within_session_benchmark=passed,orders=0,account_pnl=None)
if __name__=='__main__':
    if '--seal' in sys.argv:capture()
    r=analyze();freeze(OUT,blob(r))
    print(sha(OUT.read_bytes()),'phase34',r['summary']['all']['phase34']['counts'],'others',r['summary']['all']['phase012']['counts'],'benchmark',r['within_session_benchmark'])
