"""Digitize the published #2326 chart against official Binance candles."""
from bisect import bisect_right
from collections import defaultdict
import csv
from datetime import datetime, UTC
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
from zipfile import ZipFile
from PIL import Image

ROOT = Path(__file__).parent
ARCH = Path("E:/coding/code/.pine-research/round12/magnifier-next/5211-public")
HOUR_ARCH = Path("E:/coding/code/.pine-research/round11-pine-refs/public")
HOUR=3_600_000
DAY=24*HOUR
MINUTE=60_000
START=int(datetime(2023,11,13,16,tzinfo=UTC).timestamp()*1000)
STOP=int(datetime(2023,12,13,16,tzinfo=UTC).timestamp()*1000)
IMAGE_SHA="44d5612eb0ad29c8669fcf23829d66b07657af31ea3c4a2f58af4acc74310b01"
RED = (255,168,168)
GREENS = {(76,175,80),(165,215,167),(210,235,211),(121,195,124)}


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def bars(pair, freq):
    directory=HOUR_ARCH if freq=="1h" else ARCH
    result={}
    for mo in ("2023-11","2023-12"):
        p=directory/f"{pair}-{freq}-{mo}.zip"
        assert digest(p)==p.with_suffix(".zip.CHECKSUM").read_text().split()[0]
        with ZipFile(p) as z:
            n,=z.namelist()
            for r in csv.reader(z.read(n).decode().splitlines()):
                if r[0].isdigit():
                    result[int(r[0])]=tuple(map(D,r[1:6]))
    return result


def fit(red, hours):
    projections=[]
    for t,x,values in red:
        if not values or t%DAY < 2*HOUR or t%DAY>21*HOUR:
            continue
        projections.append((float(hours[t//DAY*DAY][0]),median(values)))
    avx=sum(a for a,b in projections)/len(projections)
    avy=sum(b for a,b in projections)/len(projections)
    beta=sum((a-avx)*(b-avy) for a,b in projections)/sum((a-avx)**2 for a,b in projections)
    res=lambda p: avy+beta*(float(p)-avx)
    assert -0.065<beta<-0.063
    return res,beta,[(price,y)for price,y in projections]


def independent_axis(im):
    # The labeled horizontal price grid is a separate source of calibration.
    observed = []
    for i, approx in enumerate((371, 423, 474, 525, 577, 628, 679, 731, 782, 833)):
        counts = lambda y: sum(im.getpixel((x,y)) == (237,237,237) for x in range(60,1600))
        y = max(range(approx-2,approx+3),key=counts)
        assert counts(y) > 600
        observed.append((45600-800*i,y))
    a = sum(x for x,y in observed)/len(observed)
    b = sum(y for x,y in observed)/len(observed)
    beta = sum((x-a)*(y-b) for x,y in observed)/sum((x-a)**2 for x,y in observed)
    transform = lambda price: b+beta*(float(price)-a)
    assert all(abs(y-transform(x))<.65 for x,y in observed)
    return transform,beta,observed


def htf_events(base,hours, span=370, calendar=0, cont=False):
    first=min(base)
    last=max(base)+5*MINUTE
    per=span*MINUTE
    partition=[]
    if cont:
        anchor=calendar*MINUTE
        t=(first-anchor)//per*per+anchor
        while t<last:
            partition.append((t,t+per))
            t+=per
    else:
        offset=calendar*MINUTE
        t=(first-offset)//DAY*DAY+offset
        while t<last:
            for q in range(t, t+DAY, per):
                partition.append((q,min(q+per,t+DAY)))
            t+=DAY
    selected=[(a,b,base[b-5*MINUTE][3]) for a,b in partition if a>=first and (b-5*MINUTE) in base]
    begins=[x[0] for x in selected]
    ends=[x[1] for x in selected]
    book={}
    for t in hours:
        i,j=bisect_right(begins,t)-1,bisect_right(ends,t+HOUR)-1
        if i>=0 and j>=0:
            book[t]={"projected":selected[i][2],"confirmed":selected[j][2],"close":hours[t][3]}
    return book


def main():
    h=bars("BTCUSDT","1h")
    base=bars("BTCUSDT","5m")
    assert h[STOP-HOUR]==tuple(map(D,("41459.60","41979","41454","41960","34223.637")))
    p=ROOT/"fmz2326-author.png"
    assert digest(p)==IMAGE_SHA
    im=Image.open(p).convert("RGB")
    axis=[]
    for i in range(259):
        t=STOP-261*HOUR+i*HOUR
        x=50+6*i+3
        rr=[y for y in range(397,829) if im.getpixel((x,y))==RED]
        gg=[y for y in range(395,829) if im.getpixel((x,y)) in GREENS]
        axis.append((t,x,rr,gg))
    px,beta,grid=independent_axis(im)
    red_fit,red_beta,fit_points=fit([(t,x,rr) for t,x,rr,gg in axis],h)
    assert abs(beta-red_beta)<.0002
    m={}
    # The chart line is interpolated between candle-center timestamps.
    dvals={t:r[0] for t,r in h.items() if t%DAY==0}
    dd={}
    for offset in range(-12,13):
        matches=0
        total=0
        errs=[]
        for t,x,rr,gg in axis:
            if len(rr)>4 or not rr or int((t+offset*HOUR)%DAY/HOUR) in (23,0):
                continue
            dt=(t+offset*HOUR)//DAY*DAY
            yp=px(dvals[dt])
            err=min(abs(y-yp) for y in rr)
            matches+=err<=2.0
            total+=1
            errs.append(err)
        dd[offset]={"matched":matches,"sampled":total,"median_pixel_error":median(errs)}

    # Check only visible day-roll segments with a move large enough to distinguish phase.
    transitions = []
    for t,x,rr,gg in axis:
        if t%DAY != 23*HOUR or not rr:
            continue
        prior = dvals[t//DAY*DAY]
        next_open = dvals[(t+HOUR)//DAY*DAY]
        if abs(prior-next_open)>100:
            center = px((prior+next_open)/2)
            observed = min(rr,key=lambda v:abs(v-center))
            transitions.append({"before_hour":t,"axis_x":x,"midpoint_y":center,"observed_y":observed,
                "error":abs(observed-center)})
    opts={}
    for span,off,cont in [(370,0,False),(370,-480,False),(370,0,True),(360,0,False),(375,0,False),(240,0,False)]:
        q=htf_events(base,h,span,off,cont)
        for sem in ("confirmed","projected"):
            opts[f"{span}m-{off}-{cont}-{sem}"]={t:r[sem] for t,r in q.items()}
    opts["hourly_close"]={t:r[3] for t,r in h.items()}
    opts["hourly_open"]={t:r[0] for t,r in h.items()}
    for mins in (0,5,10,15,20,25,30,35,40,45,50,55,60,65,70,75):
        opts[f"subbar_close_{mins:02}m_from_hour_open"]={
            t:base[t+(mins-5)*MINUTE][3] for t in h if t+(mins-5)*MINUTE in base
        }
    for name,values in opts.items():
        matched=0
        n=0
        errs=[]
        for t,x,rr,gg in axis:
            if not gg:
                continue
            vp=(values[t]+values[t+HOUR])/2
            err=min(abs(y-px(vp)) for y in gg)
            errs.append(err)
            matched+=err<=2.0
            n+=1
        m[name]={"matched":matched,"sampled":n,"median_pixel_error":median(errs)}
    disputed_hour=STOP-22*HOUR
    disputed_x=1610-6*(STOP-HOUR-disputed_hour)//HOUR
    assert disputed_x==1484
    observed_higher_colors=[y for y in range(645,660) if im.getpixel((disputed_x,y)) in GREENS]
    disputed={
        "timestamp_utc":disputed_hour,"axis_x":disputed_x,
        "day_open":str(dvals[disputed_hour//DAY*DAY]),
        "hourly_close":str(h[disputed_hour][3]),
        "day_open_y":px(dvals[disputed_hour//DAY*DAY]), "hourly_close_y":px(h[disputed_hour][3]),
        "nearby_green_y":observed_higher_colors,
        "meaning":"Visible example where the sampled green stroke is below the red level while the public hourly close is above. The corresponding next-open reversal is present only in the portable hourly-clock replay."
    }
    out={"plot_y_beta":beta,"material_trace_difference":disputed,"price_axis_grid":grid,"red_fit_y_beta":red_beta,"red_transitions":transitions,"red_fit_sample_count":len(fit_points),"terminal_utc":STOP-HOUR,
         "red_utc_daily_open_phase_tests":dd,"green_candidate_line_fit":m}
    (ROOT/"fmz2326-raster-initial.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(out,indent=2))

if __name__=="__main__":
    main()
