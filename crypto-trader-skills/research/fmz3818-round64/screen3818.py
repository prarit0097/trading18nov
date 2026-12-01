import csv, gzip, json
from pathlib import Path
from datetime import datetime, timezone
from array import array
p=Path(__file__).parent
day=int(datetime(2021,8,1,tzinfo=timezone.utc).timestamp()*1e6)
markets={}
for f in sorted(p.glob('*quotes.csv.gz')):
    s=f.name.removesuffix('-quotes.csv.gz'); t=array('q'); ask=array('d'); bid=array('d')
    with gzip.open(f,'rt',newline='') as fh:
        rows=csv.reader(fh)
        next(rows)
        for _,_,ts,loc,an,ap,bp,bn in rows:
            if not ap or not bp or not an or not bn: continue
            at=max(int(ts),int(loc))
            if t and at<t[-1]: continue
            t.append(at); ask.append(float(ap)); bid.append(float(bp))
    markets[s]=(t,ask,bid)
    print(s,len(t),round((t[0]-day)/1e6),round((t[-1]-day)/1e6),flush=True)
from bisect import bisect_right
for start,stop in [(600,28200),(29400,57000),(58200,85800),(600,85800)]:
    for coin in ['BTC','ETH','TRX','LTC']:
        far=markets[coin+'-USDT-210924']; near=markets[coin+'-USDT-SWAP']
        linked=[]; open_n=close_n=0; details=[]; prev=0; step=0
        for cur_m in range(start*1000+100,stop*1000,8100):
            t=day+1000*cur_m
            fi=bisect_right(far[0],t)-1; ni=bisect_right(near[0],t)-1
            last=far[2][fi]-near[1][ni]
            if not linked:
                step=(far[2][fi]+near[1][ni])*.0025
                linked=[[last+step*(i-.5),False] for i in [-2,-1,0,1,2,3] if not (i<=0 and last+step*(i-.5)<=0)]
                prev=last
            if not last: continue
            while last>=linked[-1][0]:
                linked.append([linked[-1][0]+step,False])
            while last<=linked[0][0] and linked[0][0]-step>0:
                linked.insert(0,[linked[0][0]-step,False])
            for i,pair in enumerate(linked[:-1]):
                level,on=pair; up=linked[i+1]
                if prev<=level<last and not on:
                    pair[1]=True; open_n+=1; details.append([cur_m,'open',last,level])
                elif prev>=level>last and up[1]:
                    up[1]=False; close_n+=1; details.append([cur_m,'close',last,level])
            prev=last
        print(start,stop,coin,open_n,close_n,details[:5],flush=True)
