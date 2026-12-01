"""Digitize the public FMZ author chart's daily signed position history."""
from bisect import bisect_right
from datetime import UTC, datetime
import json
from PIL import Image
import sys

sys.dont_write_bytecode=True
from replay_fmz5530_r88 import DAY, ROOT, STOP, PNG_SHA, h, write, stamp

X_TICKS=(111,251,391,517,657,792,932,1068,1208,1348,1483,1623)
LONG=(160,164,239)
SHORT=(245,133,160)
GRAY=(204,214,235)

def clock(im):
    assert tuple(x for x in range(28,1708) if im.getpixel((x,1807))==GRAY)==X_TICKS
    ys=[*[(2023,m) for m in range(1,12)]]
    dates=[stamp(y,m,1)//DAY for y,m in [(2022,12),*ys]]
    days_center=sum(dates)/len(dates)
    x_center=sum(X_TICKS)/len(X_TICKS)
    slope=sum((t-days_center)*(x-x_center) for t,x in zip(dates,X_TICKS))/sum((t-days_center)**2 for t in dates)
    atlas=lambda t:x_center+slope*(t/DAY-days_center)
    assert all(abs(atlas(d*DAY)-x)<.71 for d,x in zip(dates,X_TICKS))
    return atlas,slope,dates

def scan(im,x):
    colors=[im.getpixel((x,y)) for y in range(1673,1705)]
    l=colors.count(LONG)
    s=colors.count(SHORT)
    if max(l,s)<8:
        return 0
    assert l>=s+3 or s>=l+3,(x,l,s)
    return 1 if l>s else -1

def compare(im,atlas,orders,hour_phase=0):
    calendar=list(range(stamp(2022,11,14),stamp(2023,11,20),DAY))
    dates=[x["time"] for x in orders]
    sides=[x["side"] for x in orders]
    models={}
    phases={}
    for dif in range(-24,25,3):
        mismatches=[]
        unknown=0
        seen=[]
        for t in calendar:
            x=round(atlas(t+dif*DAY/24))
            idx=bisect_right(dates,t+hour_phase*DAY/24)-1
            model=sides[idx] if idx>=0 else 0
            if not 28<=x<1708:
                continue
            seen_side=scan(im,x)
            if not seen_side and model:
                unknown+=1
                continue
            if seen_side!=model:
                mismatches.append({"day":t,"x":x,"raster_side":seen_side,"model_side":model})
            seen.append((t,seen_side,model))
        phases[str(dif)]={"compared":len(seen),"mismatch":len(mismatches),"unknown":unknown,"differences":mismatches}
        models[str(dif)]=seen
    return phases,models

def main():
    file=ROOT/"fmz5530-author.png"
    assert h(file)==PNG_SHA
    im=Image.open(file).convert("RGB")
    assert im.size == (1750,1899)
    atlas,slope,d=clock(im)
    result={"x_pixels_per_utc_day":slope,"axis_ticks":[[x,t*DAY] for x,t in zip(X_TICKS,d)],"profiles":{}}
    raw=json.loads((ROOT/"fmz5530-replay.json").read_bytes())["market"]["BTCUSDT"]
    for name,profile in [("prewarmed",raw["primary"]),*raw["other"].items()]:
        phases,rows=compare(im,atlas,profile["orders"])
        result["profiles"][name]={"phase_checks":phases}
        top=min(phases,key=lambda k:(phases[k]["mismatch"],phases[k]["unknown"],-phases[k]["compared"]))
        result["profiles"][name]["best_phase_for_daily_positions"]={"hours":int(top),**phases[top]}
        result["profiles"][name]["matched_days_at_best_phase"]=rows[top]
        print(name,"best",top,{k:v for k,v in phases[top].items() if k!="differences"},"first diffs",[datetime.fromtimestamp(o["day"]/1000,UTC).isoformat() for o in phases[top]["differences"][:10]],flush=True)
    write("fmz5530-raster.json",result)

if __name__=="__main__":
    main()
