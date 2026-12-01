"""Digitize the FMZ price and factor tracks against the archived contract replay."""
import json
from pathlib import Path
from statistics import median
import sys
from PIL import Image
sys.dont_write_bytecode=True
from probe_fmz3828_r92 import HOUR, ROOT, START, STOP, candles, dt, h, save

PIC="45fda41522a7554234cf6c42cdfae5c34fd6e0aeed804b7c7a010ec52e321598"
COLOR={
    "PredictedPrice":{(255,235,59),(255,237,82),(255,238,90)},
    "Üst Band":{(255,82,82),(255,0,0),(255,92,92)},
    "Alt Band":{(0,230,118),(23,232,130),(16,231,126),(146,244,196),(144,244,195)},
}
WARM=350

def axis(image):
    grid=[]
    for j,y in enumerate((369,430,491,553,614,675,736,798)):
        rows=[bb for bb in range(y-2,y+3) if sum(image.getpixel((x,bb))==(246,246,246) for x in range(285,1590))>480]
        assert len(rows) in (1,2)
        grid.append((115000-5000*j,(rows[0]+rows[-1])/2))
    xb=sum(x for x,y in grid)/len(grid)
    yb=sum(y for x,y in grid)/len(grid)
    dev=sum((x-xb)*(y-yb) for x,y in grid)/sum((x-xb)**2 for x,y in grid)
    get=lambda p:yb+dev*(float(p)-xb)
    return get,grid

def colors(im,col,allowed,y0=400,y1=801):
    return [y for y in range(y0,y1) if im.getpixel((col,y)) in allowed]

def main():
    pp=ROOT/"fmz-author.png"
    assert h(pp)==PIC
    image=Image.open(pp).convert("RGB")
    assert image.size==(1849,1881)
    represent,grid=axis(image)
    xdata=json.loads((ROOT/"r92-3828-pine-swap-probe.json").read_bytes())["BTCUSDT"]["tape"]["350-0.03"]
    vals={x.get("title"):x["values"] for x in xdata["plots"]}
    assert all(k in vals for k in COLOR)
    idx_total=STOP-HOUR
    end_x=1669
    marks={k:[(x,colors(image,x,v)) for x in range(201,1660,8)] for k,v in COLOR.items()}
    estimates={}
    for k,lst in marks.items():
        estimates[k]={}
        for offset in range(-4,5):
            for px in range(-2,3):
                mis=[]
                for xx,ys in lst:
                    if not ys:
                        continue
                    t1=idx_total+((xx-end_x-px)//8+offset)*HOUR
                    bar=(t1-START)//HOUR+WARM
                    fraction=((xx-(end_x+px))%8)/8
                    if bar+1>=len(vals[k]): continue
                    q=vals[k][bar]*(1-fraction)+vals[k][bar+1]*fraction
                    mis.append(min(abs(y-represent(q)) for y in ys))
                estimates[k][(offset,px)]={"within_2":sum(d<2 for d in mis),"n":len(mis),"median":median(mis)}
        top=sorted(estimates[k].items(),key=lambda c:c[1]["median"])[:5]
        print(k,top,flush=True)
    data,_=candles("BTCUSDT")
    assert tuple(map(str,data[idx_total][:4]))==("99382.30","99746.60","98916.30","98943.40")
    signal_px=133
    at=idx_total-(end_x-signal_px)//8*HOUR
    print("native estimated signal time",dt(at),"bar",data[at],flush=True)
    save("r92-3828-raster-price-bands.json",{"image_sha256":PIC,"grid":grid,
          "candle_x_last":end_x,"nominal_marker_px":signal_px,"nominal_marker_utc_ms":at,
          "calibrations":{k:{str(q):z for q,z in v.items()} for k,v in estimates.items()}})
if __name__=="__main__":
    main()
