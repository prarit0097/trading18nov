from pathlib import Path
import gzip,json,math,sys
from collections import Counter
from decimal import Decimal as D,ROUND_CEILING
from hashlib import sha256
ROOT=Path(__file__).resolve().parent;SRC=ROOT
sys.path[:0]=[str(SRC),str(SRC.parents[1])]
from btc_print_check_replay import leg
from holdout_calendar import COINS,utc_date
def load(p):return json.loads(gzip.decompress(p.read_bytes()))
def run():
    z=load(ROOT/'reversal_transfer_results.json.gz');p=load(ROOT/'reversal_transfer_inputs.json.gz');src=load(ROOT/'reversal_transfer_source.json.gz');terms=load(SRC/'openlot_802_market.json.gz')['products']
    assert all(sha256((ROOT/name).read_bytes()).hexdigest()==z[k] for k,name in [('source','reversal_transfer_source.json.gz'),('inputs','reversal_transfer_inputs.json.gz')])
    checked=prefixcount=pricelegs=0;nr=[]
    for label,block in src['blocks'].items():
        snaps=block['snapshots'];prefixcount+=len(snaps);events={r['t']:r['anchors'] for r in block['events']};counts=Counter();day=utc_date('2026-08-14' if label=='august' else '2026-11-14')
        assert len(block['clocks'])==504 and len({c['t'] for c in block['clocks']})==504
        for c in block['clocks']:
            t=c['t'];assert day<=t<day+604800 and t%3600 in (300,1200,2100)
            unknown=False;current={}
            for sym,obs in c['source'].items():
                if 'missing' in obs:unknown=True;continue
                a=snaps[obs['before']]['open'];b=snaps[obs['after']]['open'];closed=snaps[obs['after']]['lastClosed']
                first=sum((D(str(x[1])) for x in a),D(0));last=sum((D(str(x[1])) for x in b),D(0))
                assert all(x[-1]<t-1200 for x in a) and all(x[-1]<=t-1200 for x in b)
                assert [first,last]==[D(obs['inventory_before']),D(obs['inventory_after'])]
                if first*last>=0:continue
                side=1 if last>0 else -1;names={1:('Long1','Long2'),-1:('Short1','Short2')}[side]
                named=[x for x in b+closed if x[0] in names and x[-1]==t-1200 and side*x[1]>0]
                if not named or not any(side*x[1]>0 for x in b):continue
                qty=sum(abs(D(str(x[1]))) for x in named);ref=sum(abs(D(str(x[1])))*D(str(x[2])) for x in named)/qty
                current[sym]=side,ref
            signs={s for s,_ in current.values()}
            kind='missing_source' if unknown else 'opposed_anchors' if len(signs)>1 else 'signal' if signs else 'no_reversal'
            assert kind==c['verdict'];counts[kind]+=1;checked+=1
            if kind=='signal':
                assert current=={s:(r['side'],D(r['reference'])) for s,r in events[t].items()}
            else:assert t not in events
        assert counts==block['counts']
        for venue,w in p[label]['windows'].items():
            tape={s:{r[0]:r for r in rs} for s,rs in w.items()};q=z['blocks'][label]
            for arm,model in q['venues'][venue]['arms'].items():
                for trial in model['events']:
                    t=trial['t'];srcside=next(iter(events[t].values()))['side'];ds=1 if arm=='all_long' else srcside if arm=='candidate' else -srcside;v=trial['standalone']
                    if v['status']!='modeled':continue
                    pnl=[]
                    for s in COINS:
                        typ,res=leg(tape,terms[venue][s],s,t,ds);assert typ=='modeled';pnl.append(res['net']);pricelegs+=1
                    assert math.isclose(sum(pnl),v['net'],abs_tol=1e-8)
            for a in q['caps'][venue]:
                if a['status'] not in ('compatible_buy_open','incompatible_open','sell_limit_unknown'):continue
                if a['side']==-1:assert a['status']=='sell_limit_unknown';continue
                failed=[]
                for s in COINS:
                    t=a['t'];tick=D(terms[venue][s]['tick_size']);ask=D(str(tape[s][t-60][4]))*D('1.0003');cap=(ask/tick).to_integral_value(rounding=ROUND_CEILING)*tick+tick*10
                    if D(str(tape[s][t][1]))>cap:
                        failed.append(s);assert D(a['failures'][s]['cap'])==cap and (D(str(tape[s][t][3]))>cap)==a['failures'][s]['no_compatible_print']
                assert set(failed)==set(a['failures']) and (a['status']=='compatible_buy_open')==(not failed)
    print(dict(verified_scheduled=checked,unique_truncated_states=prefixcount,priced_arm_legs=pricelegs))
if __name__=='__main__':run()
