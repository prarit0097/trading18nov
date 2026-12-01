from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from statistics import median
from csv import reader
from zipfile import ZipFile
import json

import numpy as np
from PIL import Image

BASE=Path(__file__).resolve().parent
PUBLIC=BASE/"public"
HOUR=3_600_000
DAY=24*HOUR
WEEK=7*DAY


def stamp(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()*1000)


def iso(t):
    return datetime.fromtimestamp(t/1000,timezone.utc).isoformat()


ANCHOR=stamp("2023-04-13")
PRIMARY_Y_BASE=809
PRICE_PER_ROW=28000/442
PHASE_SCOPE=(stamp("2022-06-16"),stamp("2023-04-21"))


def load_market(pattern):
    market={}
    for p in sorted(PUBLIC.glob(pattern)):
        with ZipFile(p) as z:
            for r in reader(z.read(z.namelist()[0]).decode("ascii").splitlines()):
                if r[0].isdigit():
                    market[int(r[0])]=tuple(float(x) for x in r[1:5])
    return market


def combine(rows):
    return rows[0][0],max(r[1] for r in rows),min(r[2] for r in rows),rows[-1][3]


def week_state(market, sample_phase, step=WEEK):
    first=min(market)
    last=max(market)
    beginning=(first-sample_phase)//step*step+sample_phase
    calendar={}
    for t in range(beginning,last-step,step):
        ticks=[market.get(x) for x in range(t,t+step,HOUR)]
        if all(x is not None for x in ticks):
            calendar[t]=combine(ticks)
    direction=0
    contexts={}
    for t,candle in calendar.items():
        prior = calendar.get(t-step)
        if not prior:
            continue
        value,next_direction=pivot(prior,candle,direction)
        contexts[t]=(value,next_direction)
        direction=next_direction
    return calendar,contexts


def pivot(prior,current,previous_direction):
    po,ph,pl,pc=prior
    co,ch,cl,cc=current
    if pc>=po and cc<=co:
        return max(ph,ch) if previous_direction!=-1 else None,-1
    if pc<=po and cc>=co:
        return min(pl,cl) if previous_direction!=1 else None,1
    return None,previous_direction


def orange_raster():
    p=Image.open(PUBLIC/"chart2954.png").convert("RGB").load()
    line={}
    for x in range(135,1440):
        y=[k for k in range(642,812) if p[x,k] in {(255,150,0),(255,177,64)}]
        if y:
            line[x]=median(y)
    assert len(line)==879
    return line


def weekly_spline(line):
    xs=np.array(list(line))
    ys=np.array(list(line.values()))
    out=[]
    for phase in range(42):
        knots=np.arange(phase,1530,42)
        A=np.zeros((len(xs),len(knots)))
        for i,x in enumerate(xs):
            upper=int(np.searchsorted(knots,x,side="right"))
            lower=upper-1
            weight=(x-knots[lower])/42
            A[i,lower],A[i,upper]=1-weight,weight
        vals=np.linalg.lstsq(A,ys,rcond=None)[0]
        prediction=A@vals
        final={"grid_phase_px":phase,
               "mean_abs_error_px":round(float(np.mean(np.abs(ys-prediction))),6),
               "max_abs_error_px":round(float(np.max(np.abs(ys-prediction))),6)}
        slopes=[]
        for i,k in enumerate(knots[1:-1],start=1):
            if knots[i-1]<xs[0] or knots[i+1]>xs[-1]:
                continue
            previous,now,nxt=vals[i-1:i+2]
            turn=now*2-previous-nxt
            if abs(turn)>4:
                date_utc=iso(ANCHOR+round((int(k)-1609)/6)*DAY)[:10]
                slopes.append({"x":int(k),"date":date_utc,"approx_y":round(float(now),4),
                               "approx_price":round(PRIMARY_Y_BASE*PRICE_PER_ROW+16000-float(now)*PRICE_PER_ROW,2),
                               "slope_change_px":round(float(turn),4)})
        final["significant_turns"]=slopes
        out.append(final)
    out.sort(key=lambda r:r["mean_abs_error_px"])
    assert out[0]["grid_phase_px"]==13 and out[0]["max_abs_error_px"]<1
    assert all(datetime.fromisoformat(p["date"]).weekday()==3 for p in out[0]["significant_turns"])
    return out


def watch_gates(market, sample_phase, source_mode, calendar, contexts, hour_gate, step=WEEK):
    gates={}
    for t in range(*PHASE_SCOPE,WEEK):
        now=t+hour_gate*HOUR
        at=(now-sample_phase)//step*step+sample_phase
        previous=at-step
        if previous not in contexts:
            continue
        if source_mode=="previous_confirmed":
            selected=contexts[previous][0]
            data_close=at
        elif source_mode=="current_historical_lookahead":
            if at not in contexts:
                continue
            selected=contexts[at][0]
            data_close=at+step
        elif source_mode!="current_developing":
            raise ValueError(source_mode)
        if source_mode=="current_developing":
            rows=[market.get(i) for i in range(at,now,HOUR)]
            if not rows or not all(v is not None for v in rows):
                continue
            selected,_=pivot(calendar[previous],combine(rows),contexts[previous][1])
            data_close=now
        if selected is not None:
            gates[t]={"price":selected,"retrieval_clock":iso(now),"data_end_exclusive":iso(data_close)}
    return gates


def compare(gates, line, x_phase):
    anchor=[(1609+(t-ANCHOR)//DAY*6+x_phase,
             PRIMARY_Y_BASE-(v["price"]-16000)/PRICE_PER_ROW)
            for t,v in gates.items()]
    errs=[]
    for (x1,y1),(x2,y2) in zip(anchor,anchor[1:]):
        for x in range(x1,x2):
            if x not in line:
                continue
            p=y1+(y2-y1)*(x-x1)/(x2-x1)
            errs.append(abs(p-line[x]))
    if len(errs)<800:
        return None
    return {"pixels":len(errs),"mean_abs_error":round(sum(errs)/len(errs),6),
            "median_abs_error":round(median(errs),6),"within3":sum(e<=3 for e in errs),
            "maximum_error":round(max(errs),6)}


def main():
    market=load_market("BTCUSDT-1h-*.zip")
    actual=orange_raster()
    spectrum=weekly_spline(actual)
    candidates=[]
    for step in (WEEK,DAY):
        for phase in range(step//HOUR):
            s=phase*HOUR
            calendar,contexts=week_state(market,s,step)
            for mode in ("previous_confirmed","current_historical_lookahead","current_developing"):
                for hr in (-8,0,8,16,24):
                    anchors=watch_gates(market,s,mode,calendar,contexts,hr,step)
                    for shift in (-1,0,1,2):
                        score=compare(anchors,actual,shift)
                        if score:
                            candidates.append({**score,"gate_day":"Thursday",
                                               "gate_hour_after_00utc":hr,"context_hour_bins":step//HOUR,
                                               "context_phase_from_epoch_hours":phase,"mode":mode,"x_phase":shift,
                                               "bars":[[iso(t),v] for t,v in anchors.items()]})
    candidates.sort(key=lambda x:(-x["within3"],x["mean_abs_error"]))
    output={"spline":spectrum[:12],
            "compared_candidates":len(candidates),
            "best_by_capture":candidates[:12]}
    for mode in ("previous_confirmed","current_historical_lookahead","current_developing"):
        output[mode]=next((x for x in candidates if x["mode"]==mode),None)
    p=BASE/"r92-zigzag-clock-sensitivity.json"
    b=(json.dumps(output,indent=2)+"\n").encode()
    p.write_bytes(b)
    print(len(candidates),sha256(b).hexdigest())
    for x in candidates[:10]:
        print({k:v for k,v in x.items() if k!="bars"})


if __name__=="__main__":
    main()
