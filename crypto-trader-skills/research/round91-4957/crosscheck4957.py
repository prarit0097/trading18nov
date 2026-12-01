"""Cross-check both costed scopes with independent floating-point accounting."""

from bisect import bisect_left
from decimal import Decimal as D
from math import isclose

import pandas as pd

from verify4957 import HOUR, SEED, archives, author, load


def rsi_with_ewm(rows):
    series=pd.Series({t:float(close) for t,(_,close) in rows.items()}).sort_index()
    movement=series.diff().dropna()
    up=movement.clip(lower=0)
    down=-movement.clip(upper=0)
    up.iloc[3]=up.iloc[:4].mean()
    down.iloc[3]=down.iloc[:4].mean()
    g=up.iloc[3:].ewm(alpha=.25,adjust=False).mean()
    l=down.iloc[3:].ewm(alpha=.25,adjust=False).mean()
    return 100*g/(g+l)


def summary(positions, market, size_factor):
    # Attribute funding by the first cohort exit not earlier than the source event.
    exits=[lot[1] for lot in positions]
    fund=[0.0]*len(positions)
    for t,rate in market['funding'].items():
        if t<=positions[0][0] or t>exits[-1]:
            continue
        idx=bisect_left(exits,t)
        fund[idx]=-positions[idx][2]*float(rate*market['mark'][t//HOUR*HOUR][0])+fund[idx]
    value=top=float(SEED)
    total_fees=total_funding=0.
    worst=0.
    wins=0
    for idx,(start,end,side,in_price,out_price) in enumerate(positions):
        qty=value*size_factor[idx]
        gross=(out_price-in_price)*side*qty
        fee=(in_price+out_price)*.0005*qty
        cash=fund[idx]*qty
        change=gross-fee+cash
        value+=change
        top=max(value,top)
        worst=max(worst,top-value)
        wins+=change>0
        total_fees+=fee
        total_funding+=cash
    return {'trades':len(positions),'net_wins':wins, 'net':value-float(SEED),'fees':total_fees,
            'funding':total_funding,'net_dd':worst}


def main():
    btc,_=archives()
    eth,_=archives('verified-eth-archive4957.json',6)
    publication,_,plots=author()
    packet=load('fmz-native-round91-4957-full-author-ledger.json')
    original=publication['trades'][:-1]
    base=float(SEED)
    source_btc=[]
    factor=[]
    for trade in original:
        side=1 if trade['e']['tp']=='le' else -1
        start,end=trade['e']['tm'],trade['x']['tm']
        p,q=float(trade['e']['p']),float(trade['x']['p'])
        quantity=float(trade['q'])
        factor.append(quantity/base)
        source_btc.append((start,end,side,p,q))
        base+=quantity*(q-p)*side
    btc_witness=summary(source_btc,btc,factor)

    start_series=rsi_with_ewm(btc['trade'])
    accept_series=rsi_with_ewm(eth['trade'])
    chart=pd.Series({r['value'][0]*1000:float(r['value'][1]) for r in plots})
    ratios=(chart*start_series.loc[chart.index])/accept_series.loc[chart.index]
    switched=ratios.gt(1).ne(ratios.shift().gt(1))
    switched.iloc[0]=False
    next_open=[(int(t)+HOUR,1 if ratios[t]>1 else -1) for t in ratios.index[switched] if t<ratios.index[-1]]
    alternate=[]
    factors=[]
    for (start,side),(end,_) in zip(next_open,next_open[1:]):
        alternate.append((start,end,side,float(eth['trade'][start][0]),float(eth['trade'][end][0])))
        factors.append(1/float(eth['trade'][start-HOUR][1]))
    eth_witness=summary(alternate,eth,factors)
    for measured,target in zip((btc_witness,eth_witness),packet['results'],strict=True):
        for key,value in measured.items():
            assert isclose(value,float(D(target[key])),rel_tol=1e-10,abs_tol=1e-5), (target['market'],key,value,target[key])
        print(target['market'],measured)


if __name__=='__main__':
    main()
