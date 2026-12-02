from bisect import bisect_right
from datetime import datetime,timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json
import sys
import pyarrow.parquet as pq

WINDOWS={"catalogue":(1796196599000,1796198399000),"nominal":(1796196600000,1796198400000)}
NS_PER_MS=1000000
CLOCKS={"trade_time":NS_PER_MS,"event_time":NS_PER_MS,"received_time":1}
PHASES=range(0,1000,100)
STRIKES={"BTCUSDT":Decimal("60000"),"ETHUSDT":Decimal("1700")}

def stamp(ms):
    return datetime.fromtimestamp(ms/1000,timezone.utc).isoformat(timespec="milliseconds")

def study(rows, clock, scale, start, end):
    # Stable tape order breaks equal recorded timestamps only within this model.
    start*=NS_PER_MS
    end*=NS_PER_MS
    trace=sorted((int(r[clock])*scale, int(r["received_time"]), i, Decimal(r["price"]))
                 for i,r in enumerate(rows))
    timeline=[row[0] for row in trace]
    initial=bisect_right(timeline,start)-1
    stop=bisect_right(timeline,end-1)
    assert 0<=initial<stop
    relevant=trace[initial:stop]
    assert relevant[0][0]<=start<=end
    value=Decimal(0)
    for idx,(tick,_,_,price) in enumerate(relevant):
        later=relevant[idx+1][0] if idx+1<len(relevant) else end
        value+=price*(later-max(start,tick))
    sampled={}
    worst_age=0
    for phase in PHASES:
        values=[]
        for moment in range(start+phase*NS_PER_MS,end,1000*NS_PER_MS):
            idx=bisect_right(timeline,moment)-1
            instant,_,_,price=trace[idx]
            assert instant<=moment
            worst_age=max(worst_age,moment-instant)
            values.append(price)
        assert len(values)==1800
        sampled[str(phase)]=str(sum(values)/len(values))
    return {
        "initial_available_print":stamp(trace[initial][0]//NS_PER_MS),
        "one_second_sample_phase_ms":sampled,
        "min_phase_average":str(min(Decimal(t) for t in sampled.values())),
        "max_phase_average":str(max(Decimal(t) for t in sampled.values())),
        "time_weighted_last_trade":str(value/(end-start)),
        "max_sample_staleness_ms":str(Decimal(worst_age)/NS_PER_MS),
    }

def main(source,out):
    report={}
    for symbol,strike in STRIKES.items():
        rows=[]
        hashes={}
        for hour in (7,8):
            path=source/f"{symbol}-{hour:02d}.parquet"
            raw=path.read_bytes()
            hashes[path.name]=sha256(raw).hexdigest()
            rows.extend(pq.read_table(path,columns=["symbol","trade_time","event_time","received_time","price"]).to_pylist())
        assert rows and all(r["symbol"]==symbol for r in rows)
        models={}
        for label,(start,end) in WINDOWS.items():
            modes={clock:study(rows,clock,scale,start,end) for clock,scale in CLOCKS.items()}
            modeled_values=[Decimal(m["time_weighted_last_trade"]) for m in modes.values()]
            modeled_values += [Decimal(v) for m in modes.values() for v in m["one_second_sample_phase_ms"].values()]
            models[label]={"start_inclusive_utc":stamp(start),"end_exclusive_utc":stamp(end),
                           "clock_results":modes,
                           "estimators_above_strike":sum(v>strike for v in modeled_values),
                           "estimators_equal_strike":sum(v==strike for v in modeled_values),
                           "estimators_below_strike":sum(v<strike for v in modeled_values)}
        report[symbol]={"source_unchanged_hashes":hashes,"strike":str(strike),"windows":models}
    out.write_text(json.dumps(report,indent=2)+chr(10),encoding="utf-8")
    for symbol,r in report.items():
        for label,n in r["windows"].items():
            print(symbol,label,n["estimators_above_strike"],n["estimators_below_strike"],
                  [(x,m["time_weighted_last_trade"]) for x,m in n["clock_results"].items()])

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
