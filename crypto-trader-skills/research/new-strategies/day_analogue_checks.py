"""Rebuild the frozen dates, directions and stressed votes without the strategy's fit or predict."""
from collections import Counter
from hashlib import sha256
import json
from math import isclose, log

import numpy as np

from day_analogue import ROOT, SYMBOLS, TRAIN, TEST, DAY
from collect import utc
from round7_replay import deserialize, index


def rows(data, block):
    file, key, start, days = block
    tape = index(data[file][key])
    for t in range(utc(start),utc(start)+days*DAY-600,300):
        if t%3600 not in (300,1200,2100):
            continue
        vec, costs, ends = [], [], []
        for symbol in SYMBOLS:
            traded = tape[symbol].get(t-300)
            mark = tape["MARK:"+symbol]
            history = [mark.get(k) for k in range(t-2100,t,300)]
            if not traded or traded["volume"]<=0 or not all(history):
                break
            prices = [bar["close"] for bar in history]
            path = [log(b)-log(a) for a,b in zip(prices,prices[1:])]
            vec.extend((sum(path[-2:]), sum(path[:4]), sum(map(abs,path))/6))
            costs.append(traded["close"])
            ends.append((mark[t]["open"],mark[t+600]["open"]) if t in mark and t+600 in mark else None)
        if len(vec)==12:
            yield t,vec,np.array(costs),np.array(ends) if all(ends) else None


def main():
    ref=json.loads((ROOT/"day_analogue_results.json").read_bytes())
    data={}
    for name,h in ref["source_sha256"].items():
        raw=ROOT/name
        assert sha256(raw.read_bytes()).hexdigest()==h
        data[name]=deserialize(raw)
    library=[v for block in TRAIN for v in rows(data,block) if v[3] is not None]
    times=np.array([r[0] for r in library])
    features=np.array([r[1] for r in library])
    changes=np.array([r[3][:,1]/r[3][:,0]-1 for r in library])
    dates=times//DAY
    assert len(np.unique(dates))==ref["training_dates"] and len(times)==ref["training_rows"]
    assert max(times)+600 == ref["last_training_endpoint"] < min(utc(b[2]) for b in TEST)
    iqr=np.quantile(features,.75,axis=0)-np.quantile(features,.25,axis=0)
    scale=np.where(iqr==0,1,iqr)
    units=np.array([.003,.03,3.,3.])
    for block in TEST:
        reference=ref["blocks"][block[1]]
        hist=Counter()
        signals=[]
        endpoint_marks=[]
        for t,vec,close,endpoints in rows(data,block):
            dist=np.square(features/scale-np.array(vec)/scale).sum(axis=1)
            rank=np.lexsort((times,dist))
            visited=set()
            chosen=[]
            for k in rank:
                if dates[k] in visited:
                    continue
                visited.add(dates[k])
                chosen.append(k)
                if len(chosen)==22:
                    break
            sides=np.sign(np.median(changes[chosen[:11]],axis=0))
            if 0 in sides:
                continue
            v=changes[chosen[11:]]
            implied_exit=close*(1+v)
            pnl=((implied_exit-close)*sides*units-(implied_exit+close)*units*.001335).sum(axis=1)
            wins=int(sum(pnl>0))
            hist[wins]+=1
            if wins>=6 and sum(pnl)>0:
                signals.append(t)
            if endpoints is not None:
                gross=((endpoints[:,1]-endpoints[:,0])*sides*units).sum()
                cost=(endpoints.sum(axis=1)*units*.00089).sum()
                endpoint_marks.append(gross-cost)
        assert {int(k):v for k,v in reference["validation_win_counts"].items()}==dict(hist)
        assert [r["t"] for r in reference["signals"]]==signals
        watch=reference["marks"]["all_candidates"]
        assert watch["n"]==len(endpoint_marks) and watch["wins"]==sum(x>0 for x in endpoint_marks)
        assert isclose(sum(endpoint_marks),watch["net_usd"],abs_tol=1e-6)
        print(block[1],dict(sorted(hist.items())),len(signals),"admitted")


if __name__=="__main__":
    main()
