from bisect import bisect_right
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import json
import sys

UTC = timezone.utc

def ema(values, span):
    out=[values[0]]
    weight=2/(span+1)
    for value in values[1:]:
        out.append(weight*value+(1-weight)*out[-1])
    return out

def sma(values, span):
    result=[]
    for index in range(len(values)):
        window=values[index+1-span:index+1] if index+1>=span else []
        result.append(sum(window)/span if len(window)==span and None not in window else None)
    return result

def wilder_rsi(values, span):
    deltas=[b-a for a,b in zip(values,values[1:])]
    gain=sum(max(d,0) for d in deltas[:span])/span
    loss=sum(max(-d,0) for d in deltas[:span])/span
    out=[None]*span
    for i in range(span-1,len(deltas)):
        if i>=span:
            gain=(gain*(span-1)+max(deltas[i],0))/span
            loss=(loss*(span-1)+max(-deltas[i],0))/span
        out.append(100-100/(1+gain/loss) if loss else (100.0 if gain else None))
    assert len(out)==len(values)
    return out

def trigger(rows,smoothing):
    times, values=zip(*rows)
    macd=[a-b for a,b in zip(ema(values,12),ema(values,26))]
    macd_signal=sma(macd,9)
    rsi=wilder_rsi(values,14)
    stoch=[]
    for i,value in enumerate(rsi):
        w=rsi[i-13:i+1] if i>=13 else []
        if len(w)!=14 or None in w or max(w)==min(w):
            stoch.append(None)
        else:
            stoch.append(100*(value-min(w))/(max(w)-min(w)))
    stoch_signal=sma(stoch,smoothing)
    stoch_average=sma(stoch_signal,smoothing)
    return [(t,m>=s and k>=d) for t,m,s,k,d in zip(times,macd,macd_signal,stoch_signal,stoch_average)
            if s is not None and k is not None and d is not None]

CASES = {
    1013: ("USOIL", "2023-08-12T00:00:00", "2023-09-11T00:00:00", 60, 14, True),
    2248: ("USOIL", "2023-11-14T00:00:00", "2023-11-15T10:00:00", 3, 3, False),
    3845: ("XNGUSD", "2024-01-09T00:00:00", "2024-01-16T00:00:00", 1, 3, False),
    4021: ("XNGUSD", "2023-08-13T00:00:00", "2023-09-12T00:00:00", 60, 3, True),
}
DURATIONS = {"D1": timedelta(days=1), "H4": timedelta(hours=4)}

def load_inputs(folder):
    series = {}
    hashes = {}
    for path in sorted(folder.glob("*.source.json")):
        raw = path.read_bytes()
        collection=json.loads(raw)
        market, interval = collection["symbol"], collection["timeframe"].upper()
        if market not in {"USOIL","XNGUSD"} or interval not in DURATIONS:
            continue
        rows=series.setdefault((market,interval),{})
        for entry in collection["data"]:
            moment=datetime.strptime(entry["Timestamp"],"%Y.%m.%d %H:%M:%S").replace(tzinfo=UTC)
            assert 0<entry["Low"]<=min(entry["Open"],entry["Close"])<=max(entry["Open"],entry["Close"])<=entry["High"]
            price=entry["Close"]
            if moment in rows:
                assert rows[moment]==price,(path.name,moment,rows[moment],price)
            rows[moment]=price
        hashes[path.name]=sha256(raw).hexdigest()
    return series,hashes

def compare(series):
    result={}
    for case,(market,first,last,minutes,smoothing,inverse) in CASES.items():
        start=datetime.fromisoformat(first).replace(tzinfo=UTC)
        end=datetime.fromisoformat(last).replace(tzinfo=UTC)
        step=timedelta(minutes=minutes)
        observed={}
        summaries={}
        for offset in (0,2):
            inputs=[]
            pre={}
            for interval in DURATIONS:
                bars=sorted((opened+DURATIONS[interval]-timedelta(hours=offset),close)
                            for opened,close in series[market,interval].items())
                dates=[t for t,_ in bars]
                anchor=bisect_right(dates,start)-1
                assert anchor>=0
                first=anchor
                while first and dates[first]-dates[first-1]<=timedelta(hours=72):
                    first-=1
                last=anchor
                while last+1<len(dates) and dates[last+1]-dates[last]<=timedelta(hours=72):
                    last+=1
                assert end<=dates[last]+timedelta(hours=72),(case,interval,end,dates[last])
                pre[interval]=anchor-first+1
                assert pre[interval]>=51,(case,interval,pre[interval])
                signals=trigger(bars[first:last+1],smoothing)
                inputs.append(([at for at,_ in signals],[v for _,v in signals]))
            selected=[]
            for i in range(1,(end-start)//step+1):
                decision_time=start+i*step
                chosen=[]
                for timestamps,values in inputs:
                    j=bisect_right(timestamps,decision_time)-1
                    assert j>=0 and timestamps[j]<=decision_time,(case,offset,decision_time)
                    chosen.append(values[j])
                day,h4=chosen
                selected.append("none" if day!=h4 else ("short" if day==inverse else "long"))
            observed[offset]=selected
            summaries[offset]={"bars_closed_before_start":pre,"states":dict(Counter(selected))}
        changed=sum(a!=b for a,b in zip(observed[0],observed[2],strict=True))
        result[case]={"interval_minutes":minutes,"instrument":market,
                      "number_of_chart_decisions":len(observed[0]),"changed_selections":changed,
                      "assumed_server_utc_offsets_hours":summaries}
    return result

if __name__=="__main__":
    data,hashes=load_inputs(Path(sys.argv[1]))
    result=compare(data)
    Path(sys.argv[2]).write_text(json.dumps({"validated_files_sha256":hashes,"strategy_diagnostics":result},indent=2)+chr(10),encoding="utf-8")
    for case,row in result.items():
        print(case,row["changed_selections"],row["number_of_chart_decisions"],row["assumed_server_utc_offsets_hours"])
