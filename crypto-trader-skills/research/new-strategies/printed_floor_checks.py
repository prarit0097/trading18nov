"""Independent tick-grid reconstruction via the earlier verified four-coin leg checker."""
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from hashlib import sha256
import gzip, json
from pathlib import Path
from math import isclose
from btc_print_check_replay import leg, SYMBOLS

ROOT=Path(__file__).resolve().parent


def same(a,b):
    assert isclose(a,b,abs_tol=1e-8), (a,b)


def main():
    inp=ROOT/'printed_floor_inputs.json.gz'
    pack=json.loads(gzip.decompress(inp.read_bytes()))
    pub=json.loads(gzip.decompress((ROOT/'printed_floor_results.json.gz').read_bytes()))
    assert sha256(inp.read_bytes()).hexdigest()==pub['source_sha256']
    count=legs=ticks=0
    for k,b in pack.items():
        rb=pub['blocks'][k]
        assert (b['offers'],len(b['data']))==(rb['offers'],len(rb['events']))
        for e,r in zip(b['data'],rb['events'],strict=True):
            t=e['t'];assert r['t']==t;count+=1
            totals={p:[] for p in ('all','floor')};conds=[]
            for s in SYMBOLS:
                a=e['assets'][s];saved=r['legs'][s];q,tick=D(a['quantity']),D(a['tick']);legs+=1
                trade={int(k):[int(k),v[0],v[1],v[2],v[0],v[3]] for k,v in a['trade'].items()}
                mark={int(k):[int(k),v[0],v[1],v[2],v[0],0] for k,v in a['mark'].items()}
                tape={s:trade,'MARK:'+s:mark};prod=dict(tick_size=str(tick),contract_value=str(q/3))
                op,hi,lo=(D(str(x)) for x in trade[t][1:4]);floor=(D(str(a['prior']))/tick).to_integral_value(rounding=ROUND_CEILING)*tick
                assert floor==D(saved['floor_price'])
                metrics=(op>=floor,hi>=floor,lo>=floor);conds.append(metrics)
                assert metrics==tuple(saved[k] for k in ('open_pass','any_print','all_prints'))
                lower=(lo/tick).to_integral_value(rounding=ROUND_CEILING);upper=(hi/tick).to_integral_value(rounding=ROUND_FLOOR)
                pools={p:[] for p in totals};unknown={p:0 for p in totals}
                for n in range(int(lower),int(upper)+1):
                    x=D(n)*tick;flags=('all','floor') if x>=floor else ('all',)
                    trade[t][1]=str(x);ticks+=1
                    status, original=leg(tape,prod,s,t,-1)
                    if status!='modeled':
                        for p in flags:unknown[p]+=1
                        continue
                    end=trade[original['exit_evidence_clock']];previous=end[1]
                    prices=[]
                    for abs_idx in (2,3):
                        end[1]=end[abs_idx]
                        _,v=leg(tape,prod,s,t,-1)
                        prices.append((v['net'],v['gross']-1.5*(v['fee']+v['drag'])))
                    end[1]=previous
                    for p in flags:pools[p].append(prices)
                for p in pools:
                    assert saved[p]['missing']==unknown[p] and saved[p]['ticks']==len(pools[p])+unknown[p]
                    for j,x in enumerate(('net','stress')):
                        if pools[p]:
                            bounds=(min(row[0][j] for row in pools[p]),max(row[1][j] for row in pools[p]))
                            for v,w in zip(bounds,saved[p]['bounds'][x],strict=True):same(v,w)
                    totals[p].append(saved[p])
            for i,op in enumerate(('open_pass','any_print','all_prints')):assert r[op]==all(c[i] for c in conds)
            for p,rows in totals.items():
                if any(not a['ticks'] or a['missing'] for a in rows):assert r[p] is None
                else:
                    for x in ('net','stress'):
                        for m in (0,1):same(r[p][x][m],sum(a['bounds'][x][m] for a in rows))
    print(dict(offers=sum(b['offers'] for b in pack.values()),priced_native_shorts=count,checked_legs=legs,checked_entry_ticks=ticks))


if __name__=='__main__':main()
