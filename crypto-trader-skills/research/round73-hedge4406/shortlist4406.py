from pathlib import Path
from datetime import datetime,timezone
import csv,gzip,json,io
import numpy as np

here=Path(__file__).resolve().parent
old=here.parent.parent/'round59'/'4406'
days=['2023-12-01','2024-01-01','2024-07-01']
L=25_000
close_delay=700_000+2*L
fee_open_threshold=1000
fee_close_threshold=200
nowISO=lambda n:datetime.fromtimestamp(int(n)/1e6,timezone.utc).isoformat()
def read_named(name):
    data=[]
    with gzip.open(old/name,'rt',newline='') as f:
        reader=csv.reader(f)
        headers=next(reader)
        k=[headers.index(x) for x in ('timestamp','local_timestamp','bid_price','ask_price','bid_amount','ask_amount')]
        for r in reader:
            q0,q1,*vals=[r[x] for x in k]
            if all(vals):
                data.append((max(int(q0),int(q1)),*map(float,vals)))
    a=np.array(data,dtype='float64')
    assert np.all(np.diff(a[:,0])>=0)
    return a
def state(times,a,b):
    ai=np.searchsorted(a[:,0],times,side='right')-1
    bi=np.searchsorted(b[:,0],times,side='right')-1
    av,bv=a[ai],b[bi]
    valid=(ai>=0)&(bi>=0)&(times-av[:,0]<=500_000)&(times-bv[:,0]<=500_000)
    spreadOpen=av[:,1]-bv[:,2]
    spreadClose=av[:,2]-bv[:,1]
    state=np.select([valid&(spreadOpen>10.0),valid&(spreadClose<2.0)],[1,-1],default=0)
    return state, av,bv,valid
out=[]
for day in days:
    a=read_named(f'{day}-okex-swap-BTC-USDT-SWAP-quotes.csv.gz')
    b=read_named(f'{day}-binance-futures-BTCUSDT-quotes.csv.gz')
    d=int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()*1_000_000)
    t=np.arange(d,d+86_400_000_000-3_000_000,700_000,dtype='int64')
    st,aa,bb,good=state(t,a,b)
    sn,a2,b2,g2=state(t+close_delay,a,b)
    m=good&g2&(st!=0)&(sn==-st)
    found=np.flatnonzero(m)
    print(day,'pairs',len(found),flush=True)
    for k in found[:75]:
        start=t[k]
        first={'time_us':int(start),'time_utc':nowISO(start),'branch':'opening' if st[k]>0 else 'close_named',
          'book_bbo':{'okx':[float(x) for x in aa[k]],'binance':[float(x) for x in bb[k]]}}
        nxt=start+close_delay
        later={'time_us':int(nxt),'time_utc':nowISO(nxt),'branch':'opening' if sn[k]>0 else 'close_named',
           'book_bbo':{'okx':[float(x) for x in a2[k]],'binance':[float(x) for x in b2[k]]}}
        out.append({'day':day,'source_open_then_close_named':bool(st[k]>0),'first':first,'second':later})
print('Native close candidates',len(out),flush=True)
(here/'pair-shortlist4406.json').write_bytes((json.dumps(out,indent=2)+'\n').encode())
