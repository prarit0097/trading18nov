from pathlib import Path
from hashlib import sha256
from collections import defaultdict,Counter
import json,gzip,math,sys
SRC=Path(__file__).resolve().parent
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from tfo_release_checks import exponential
from holdout_calendar import utc_date
from btc_print_check_replay import leg
from reversal_price_cap_check import buy_caps
def load(p):return json.loads(gzip.decompress(p.read_bytes()))
def calc(segs):
 states={}
 for gr in segs:
    real=[];groups=[]
    for r in gr:
        if r[4]<=0:
            if real:groups.append(real);real=[]
        else:real.append(r)
    if real:groups.append(real)
    for g in groups:
        q=[r[3] for r in g];al=math.pi*math.sqrt(2)/8;b=math.exp(-al)
        gains=[(1-2*b*math.cos(al)+b*b)*b**n*math.sin(al*(n+1))/math.sin(al) for n in range(len(q))]
        forcing=[(p+(q[j-1] if j else 0))/2 for j,p in enumerate(q)]
        filt=[sum(gains[i-j]*forcing[j] for j in range(i+1)) for i in range(len(q))]
        eps=[e-sum(filt[max(i-14,0):i])/14 for i,e in enumerate(filt)]
        power=exponential([r*r for r in eps],2/34,0);osc=[x/math.sqrt(p) if p else 0 for x,p in zip(eps,power)]
        tr=[g[i][1]-g[i][2] if i==0 else max(g[i][1]-g[i][2],abs(g[i][1]-q[i-1]),abs(g[i][2]-q[i-1])) for i in range(len(q))]
        atr=exponential(tr,2/19,tr[0]);baseline=exponential(atr,2/19,atr[0]);eligible=False;pulses=set()
        for i in range(32,len(q)):
            if baseline[i]<=0:continue
            if osc[i]>=-.9:eligible=False
            elif osc[i-1]>=-.9:eligible=True
            if eligible and osc[i]>osc[i-1] and atr[i]>1.03*baseline[i]:
                pulses.add(i);eligible=False
            states[g[i][0]]=(i in pulses,osc[i],10000*(atr[i]-baseline[i])/q[i])
 return states
def run():
 inp=load(SRC/'tfo_date_inputs.json.gz');z=load(SRC/'tfo_date_results.json.gz');assert sha256((SRC/'tfo_date_inputs.json.gz').read_bytes()).hexdigest()==z['inputs'];terms=load(SRC/'openlot_802_market.json.gz')['products'];checks=0
 for label,block in z['blocks'].items():
    w=inp[label];s=calc(w['source_bars']);a=utc_date('2026-08-11' if label=='august' else '2026-11-11');cand={e['t']:e for e in block['events']};founds=set();cnt=Counter()
    for t in range(a+259200,a+864000,300):
        if t%3600 not in (300,1200,2100):continue
        k=t-1200
        if k not in s:cnt['unknown_source']+=1;continue
        pulse,osc,bp=s[k]
        if not pulse:cnt['no_first_pulse']+=1;continue
        founds.add(t);e=cand[t];assert math.isclose(osc,e['source']['tfo'],abs_tol=1e-8) and math.isclose(bp,e['source']['excess_bp'],abs_tol=1e-8) and e['ok']==(bp>26.7)
        cnt['qualified' if bp>26.7 else 'insufficient_range_surprise']+=1
    assert set(cand)==founds and cnt==block['states'] and sum(cnt.values())==504
    for venue,v in w['windows'].items():
        tape={s:{r[0]:r for r in rs} for s,rs in v.items()}
        for arm,data in block['models']['mechanical'][venue].items():
            for trial in data['events']:
                t=trial['t'];r=trial['standalone'];ds=1 if arm=='candidate' else -1
                if r['status']=='modeled':
                    vals=[]
                    for sy in ('BTCUSD','ETHUSD','SOLUSD','XRPUSD'):
                        st,legrow=leg(tape,terms[venue][sy],sy,t,ds);assert st=='modeled';vals.append(legrow['net']);checks+=1
                    assert math.isclose(sum(vals),r['net'],abs_tol=1e-8)
        assert not any(x['status']=='compatible' for x in block['caps'][venue])
 t=1795191600
 assert [e['t'] for e in z['blocks']['november']['events'] if e['ok']]==[t]
 vols={s:next((r[5] for r in rows if r[0]==t),None) for s,rows in inp['november']['windows']['demo'].items()}
 assert [vols[s] for s in ('BTCUSD','ETHUSD','SOLUSD','XRPUSD')]==[6186,2129,110,0]
 assert all(not any(r[0] in (t-60,t) for r in rows) for s,rows in inp['november']['windows']['production'].items())
 print(dict(clocks=1008,eligible=1,priced_gated=0,priced_mechanical_control_legs=checks,nov_unpriceable='demo XRP zero volume, production receipt missing'))
if __name__=='__main__':run()
