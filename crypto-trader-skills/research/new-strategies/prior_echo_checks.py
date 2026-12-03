"""Recompute the paired movement gate and original four-leg stress totals independently."""
from collections import Counter
from decimal import Decimal as D
import json,gzip,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent


def get(p):return json.loads(gzip.decompress(p.read_bytes()))
def check():
    asset=ROOT/'prior_echo_data.json.gz'
    assert hashlib.sha256(asset.read_bytes()).hexdigest()=='1c55df13a2d4eff4e1422a53802e619ea3c5476aedccd676d851ed20ddd5a1e4'
    counts=Counter();pairs=[];num=0
    for key,b in get(asset).items():
        family,period=key.split('_')
        prefix='reversal_price' if family=='original' else 'reversal_transfer'
        origin=get(ROOT/(prefix+'_results.json.gz'))['blocks'][period]['venues']
        for row in b['rows']:
            estimates=[];t=row['t'];num+=1
            amount={}
            for v in ('demo','production'):
                high=low=0.;usable=True
                for s,items in row['prior'][v].items():
                    quantity=float(items[0]);a,c=items[1:]
                    if not a or not c or min(a[2],c[2])<3:
                        usable=False;continue
                    assert c[0]==t-60 and a[0]==t-120
                    high+=quantity*c[1];low+=quantity*a[1]
                estimates.append(row['side']*(high-low)-.001335*(high+low) if usable else None)
                for arm in ('candidate','reversed'):
                    hits=[r['standalone'] for r in origin[v]['arms'][arm]['events'] if r['t']==t]
                    assert len(hits)==1
                    ref=hits[0];saved=row['returns'][v][arm]
                    assert saved['status']==ref['status']
                    if ref['status']!='modeled':continue
                    gross=sum(D(str(z['gross'])) for z in ref['legs'].values())
                    charges=sum(D(str(z['fee']))+D(str(z['drag'])) for z in ref['legs'].values())
                    amount[v,arm]=gross-D('1.5')*charges
                    assert abs(amount[v,arm]-D(str(saved['stress'])))<D('1e-8') and abs(gross-charges-D(str(saved['net'])))<D('1e-8')
            state='unknown' if any(a is None for a in estimates) else 'confirmed' if all(a>0 for a in estimates) else 'declined'
            counts[state]+=1
            if ('demo','candidate') in amount:
                assert ('production','candidate') in amount
                ca=[amount[v,'candidate'] for v in ('demo','production')]
                assert (ca[0]>0)==(ca[1]>0);pairs.append(ca)
                if t==1795619100:assert estimates[0] is None and abs(estimates[1]+1.7199978735)<1e-8
    assert num==73 and counts=={'declined':12,'unknown':61} and len(pairs)==7 and sum(x[0]>0 for x in pairs)==1
    assert abs(sum(x[0] for x in pairs)+D('10.308302091'))<D('1e-8')
    assert abs(sum(x[1] for x in pairs)+D('10.2588253215'))<D('1e-8')
    print('Verified 73 source-clock joins, 7 matched native closes, all 7 matching P&L signs, 0 prior confirmations.')


if __name__=='__main__':check()
