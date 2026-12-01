from hashlib import sha256
from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent
BASE=ROOT/'archive'
DATES={'2022-06-01':['AUD','TRY'], '2022-07-01':['DAI','USDP','TUSD','BIDR','AUD','BRL']}
FEE=.00075
BID=[f'bids[{i}].price' for i in range(5)]
AMT=[f'bids[{i}].amount' for i in range(5)]
ASK='asks[0].price'
COLUMNS=['timestamp','local_timestamp',*BID,*AMT,ASK]


def read_archive(path, cols, inputs):
    verify=inputs[path.name]
    assert verify['http_status']==200, (path.name,verify)
    assert sha256(path.read_bytes()).hexdigest()==verify['sha256']
    records=pd.read_csv(path,usecols=[*cols,'symbol'])
    assert records.symbol.nunique()==1 and records.symbol.iloc[0]==path.name[11:].split('-')[0]
    return records


def read_book(day,symbol,inputs):
    path=BASE/f'{day}-{symbol}-book_snapshot_5.csv.gz'
    rows=read_archive(path,COLUMNS,inputs)
    times=np.maximum(rows.timestamp.to_numpy(),rows.local_timestamp.to_numpy())
    assert np.all(np.diff(times)>=0), path.name
    rows=rows.drop(columns=['timestamp','local_timestamp','symbol'])
    usable=rows.notna().all(axis=1)&(rows[ASK]>rows[BID[0]])&(rows[AMT]>0).all(axis=1)&(rows[BID]>0).all(axis=1)
    return times, rows[[*BID,*AMT,ASK]].to_numpy(), usable.to_numpy()


def threshold_level(book,target):
    cum=np.cumsum(book[:,5:10],axis=1)
    ix=np.minimum((cum <= target[:,None]).sum(axis=1),4)
    return book[np.arange(len(book)),ix],cum[:,-1]>=target


def route(day, cc, mid, input_files):
    m, h, t = 'ETH'+cc,'ETHBTC','BTC'+cc
    maker, last = (read_book(day,s,input_files) for s in (m,t))
    tape = read_archive(BASE/f'{day}-{m}-trades.csv.gz',
                        ['timestamp','local_timestamp','side','price','amount','id'],input_files)
    recv=np.maximum(tape.timestamp.values,tape.local_timestamp.values)
    assert np.all(np.diff(recv)>=0)
    grid=pd.Timestamp(day).value//1000+np.arange(172800,dtype=np.int64)*500_000
    market=[]
    usable=[]
    age=[]
    for times, rows, ok in [maker,mid,last]:
        tx=np.searchsorted(times,grid,side='right')-1
        market.append(rows[tx])
        usable.append((tx>=0)&ok[tx])
        age.append(grid-times[tx])
    a,b,c=market
    assert a.shape[1]==11
    prep_bid=a[:,0]*(1+FEE); prep_ask=a[:,-1]*(1-FEE)
    spread=(prep_ask-prep_bid)/prep_ask
    sellB, capB=threshold_level(b,np.ones(len(b)))
    sellC, capC=threshold_level(c,sellB)
    synthetic=sellB*sellC*(1-FEE)**2
    signal=(spread>=.005)&(synthetic>prep_bid*(1+.8*spread/2))
    clock=np.maximum.reduce(age)
    common=np.logical_and.reduce([*usable,capB,capC])
    out={'day':day,'route':[m,h,t],'available_book_rows':[len(maker[0]),len(mid[0]),len(last[0])],'maker_print_count':len(tape),'profiles':[]}
    for span in (500_000,5_000_000):
        mask=signal&common&(clock<=span)
        points=np.where(mask)[0]
        lops=[]
        look=(500_000,5_000_000,45_000_000)
        count={f'{limit}':0 for limit in look}
        touch={f'{limit}':0 for limit in look}
        volume={f'{limit}':0 for limit in look}
        best={}
        for i in points:
            setup=int(grid[i])
            armed=setup+40_000
            ts=int(np.searchsorted(recv,armed,'right'))
            for limit in look:
                end=int(np.searchsorted(recv,setup+limit,'right'))
                end=end if end>=ts else ts
                s=tape.iloc[ts:end]
                strict=(s.price<a[i,0])&(s.side=='sell')&(s.timestamp>armed)
                equal=(s.price<=a[i,0])&(s.side=='sell')&(s.timestamp>armed)
                val=float(s.loc[strict,'amount'].sum())
                qty_not_attributed=float(s.loc[equal,'amount'].sum())
                k=str(limit)
                count[k]+=int(val>0)
                touch[k]+=int(qty_not_attributed>0)
                volume[k]+=int(val>=1)
                old=best.get(k,{}).get('strict_volume',0)
                if val>old:
                    best[k]={'candidate_decision_us':setup,'maker_limit':float(a[i,0]),
                             'strict_volume':val,'prior_maker_ask':float(a[i,-1]),
                             'fee_adjusted_spread':float(spread[i]),
                             'price_witnesses':s.loc[strict,['timestamp','local_timestamp','price','amount','id']].to_dict('records')}
        out['profiles'].append({'age_max_us':span,'usable_polls':int((common&(clock<=span)).sum()),
                                'candidate_polls':int(mask.sum()),'strict_print_polls':count,'touch_or_strict_polls':touch,
                                'strict_volume_at_least_1eth':volume,'best_strict':best})
    print(day,cc,[(i['candidate_polls'],i['strict_volume_at_least_1eth']) for i in out['profiles']],flush=True)
    return out


if __name__=='__main__':
    inputs=json.loads((ROOT/'market-inputs1204.json').read_bytes())
    rows=[]
    for day, codes in DATES.items():
        middle=read_book(day,'ETHBTC',inputs)
        for code in codes:
            try:
                rows.append(route(day,code,middle,inputs))
            except (FileNotFoundError, AssertionError) as error:
                rows.append({'day':day,'route':['ETH'+code,'ETHBTC','BTC'+code],'missing_or_invalid':str(error)})
    result={'notes':'500 ms grid and last fully received book; candidate source Buy-only reversed orientation at original fee, spread and hedge quantity. Strict signed following trades are volume upper bounds until full native cancellation replay. Data after admission never enters signal.',
            'routes':rows}
    (ROOT/'market-screen1204.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf8',newline='\n')

