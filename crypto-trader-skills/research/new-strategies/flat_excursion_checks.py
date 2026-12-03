"""Independent portable reconstruction of 672 clocks, modeled brackets and account drawdown."""
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_CEILING
from hashlib import sha256
from math import isclose
from pathlib import Path
import json, gzip
from btc_print_check_replay import SYMBOLS, leg, match

HERE=Path(__file__).resolve().parent


def read(name):
    return json.loads(gzip.decompress((HERE/name).read_bytes()))


def sides(states, frame, t):
    qualified={}
    for symbol, keys in frame.items():
        if 'unknown' in keys:
            return None
        prior, current = [states[k] for k in keys['prefixes']]
        lots = prior['open']
        closures=current['lastClosed']
        if not lots or current['open'] or len(lots)!=len(closures):
            continue
        if sorted(lots)!=sorted(row[:4] for row in closures):
            continue
        assert all(row[3]<row[5]==t-2100 for row in closures)
        qs=[D(str(c[1])) for c in closures]
        if sum(v>0 for v in qs) not in (0,len(qs)):
            continue
        (invested,returned)=[sum(abs(q)*D(str(c[column])) for q,c in zip(qs,closures,strict=True)) for column in (2,4)]
        old_side=1 if qs[0]>0 else -1
        if (returned-invested)*old_side>(invested+returned)*D('0.001335'):
            qualified[symbol]=-old_side
    return qualified


def run():
    def file(x):return 'flat_excursion_'+x+'.json.gz'
    src=read(file('states'));market=read(file('inputs'));out=read(file('results'))
    terms=read('openlot_802_market.json.gz')['products']
    for key in ('states','inputs'):
        assert sha256((HERE/file(key)).read_bytes()).hexdigest()==out[key]
    checked=legs=offered=0
    for label,source in src['blocks'].items():
        p=out['blocks'][label];data=source['states'];base=int(datetime(2026,8 if label=='august' else 11,14,tzinfo=timezone.utc).timestamp())
        expected={};counts=Counter()
        for t in range(base+300,base+7*86400,1800):
            observed=sides(data,source['clocks'][str(t)],t);checked+=1
            key='unknown' if observed is None else 'no_signal' if not observed else 'conflict' if len(set(observed.values()))>1 else 'signal'
            counts[key]+=1
            if key=='signal':expected[t]=observed
        assert expected=={e['t']:{s:x['side'] for s,x in e['anchors'].items()} for e in p['events']} and counts==p['counts']
        offered+=len(expected)
        for v,venue in p['venues'].items():
            tape={s:{row[0]:row for row in arr} for s,arr in market[label]['windows'][v].items()}
            for a,m in venue['arms'].items():
                total=hi=dd=0.;suspended=False
                standalone=[]
                for i,ev in enumerate(m['events']):
                    t=ev['t'];side=next(iter(expected[t].values()));side=1 if a=='all_long' else side if a=='candidate' else -side
                    for group in ('standalone','account'):
                        row=ev[group]
                        if group=='account':
                            if suspended:assert row['status']=='suspended'
                            if row['status']=='unresolved_exit':suspended=True
                        if row['status']!='modeled':continue
                        temp=[]
                        for s in SYMBOLS:
                            st,res=leg(tape,terms[v][s],s,t,side)
                            assert st=='modeled';temp.append(res)
                            for k in ('entry','exit','reason','exit_evidence_clock'):
                                assert row['legs'][s][k]==res[k]
                            if group=='standalone':legs+=1
                        for k in ('gross','fee','drag','net'):
                            match(row[k],sum(l[k] for l in temp))
                        match(row['stress'],row['gross']-1.5*(row['fee']+row['drag']))
                        if group=='account':
                            total+=row['net'];hi=max(hi,total);dd=max(dd,hi-total)
                        else:
                            standalone.append(row['net'])
                            if a=='candidate':
                                if side<0:assert venue['caps'][i]=='sell_limit_unknown'
                                else:
                                    ok=True
                                    for s in SYMBOLS:
                                        tick=D(str(terms[v][s]['tick_size']))
                                        cap=(D(str(tape[s][t-60][4]))*D('1.0003')/tick).to_integral_value(rounding=ROUND_CEILING)*tick+tick*10
                                        ok=ok and D(str(tape[s][t][1]))<=cap
                                    assert venue['caps'][i]==('compatible_buy_open' if ok else 'incompatible_buy_open')
                match(m['account']['terminal_net'],None if suspended else total);match(m['account']['terminal_dd'],None if suspended else dd)
                match(m['standalone']['totals']['net'],sum(standalone) if standalone else None)
    # Conditional break-even for the only admitted native basket without a four-leg exit.
    v = out['blocks']['november']['venues']['demo']['arms']['candidate']['events'][0]
    t = v['t']
    data = v['standalone']['legs']
    assert data['SOLUSD']['status'] == 'missing_active_deadline'
    prices = {r[0]:r for r in market['november']['windows']['demo']['SOLUSD']}
    assert prices[t+600][5] == 1 and D(str(prices[t][1])) == D('74.1296')
    qty = 3 * D(terms['demo']['SOLUSD']['contract_value'])
    for scale, expected in ((D(1),D('74.05619430')), (D('1.5'),D('74.19692933'))):
        known = sum(D(str(r['gross'])) - scale*(D(str(r['fee']))+D(str(r['drag']))) for r in data.values() if r['status']=='modeled')
        rate = scale*D('0.00089')
        price = (qty*D(str(prices[t][1]))*(1+rate)-known)/(qty*(1-rate))
        assert abs(price-expected)<D('0.00000001')
    print(dict(registered_clocks=checked,offers=offered,independently_priced_arm_legs=legs))


if __name__=='__main__':run()
