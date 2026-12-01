from datetime import UTC,datetime
from pathlib import Path
import csv,hashlib,io,json
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
M=60000
M10=10*M
TICK_Q={"BTCUSDT":.1,"ETHUSDT":.01}


def e(d):return int(datetime.fromisoformat(d).replace(tzinfo=UTC).timestamp()*1000)
def utc(x):return datetime.fromtimestamp(x/1000,UTC).isoformat()
def md(path):return hashlib.file_digest(path.open("rb"),"sha256").hexdigest()


def readzip(name):
    p=ROOT/name
    assert md(p)==p.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    with ZipFile(p) as z:
        return [r for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r[0].isdigit()]


def probes(sym):
    raw={int(r[0]):tuple(map(float,r[1:6])) for m in ('09','10') for r in readzip(f'{sym}-1m-2023-{m}.zip')}
    def aggregate(seq):
        group=list(seq)
        return (group[0][0],max(x[1] for x in group),min(x[2] for x in group),group[-1][3],sum(x[4] for x in group))
    bars={t:aggregate(raw[j] for j in range(t,t+M10,M)) for t in sorted(raw) if t%M10==0}
    q=json.loads((ROOT/f"{sym}-q-10m.json").read_bytes())
    sq=10**q["detail"]["quotePrecision"]
    repub={v[0]:(*(n/sq for n in v[1:5]),v[5]/1000) for v in q["data"]}
    shared=sorted(set(bars)&set(repub))
    diffs=[(utc(k),bars[k][:4],repub[k][:4]) for k in shared if bars[k][:4]!=repub[k][:4]]
    print(sym,'exact OHLC',len(shared)-len(diffs),'of',len(shared),'sample disparities',diffs[:4])
    return raw,bars,repub


def signals(bars,ema_mode):
    psar=None; up=None; ep=None; af=.02; nxt=None; ema=None; vol=None; avr_g=None; avr_l=None
    hist=[]; mlines=[]; pl=[]; ranges=[]; gains=[]; losses=[]; out=[]
    for i,(ts,(o,h,l,c,_)) in enumerate(bars):
        cl=[r[1][3] for r in bars[max(0,i-34):i+1]]
        prev=cl[-2] if i else c
        ma_range=max(h-l,abs(h-prev),abs(l-prev))
        ranges.append(ma_range)
        atr=(sum(ranges)/14 if i==13 else (13*vol+ma_range)/14 if i>=14 else None)
        vol=atr
        delta=c-prev
        gains.append(max(0,delta)); losses.append(max(0,-delta))
        if i==5: avr_g=sum(gains)/5; avr_l=sum(losses)/5
        if i>5: avr_g=(4*avr_g+gains[-1])/5; avr_l=(4*avr_l+losses[-1])/5
        rsi=100-100/(1+avr_g/avr_l) if i>=5 and avr_l else 100 if i>=5 else None
        if len(cl)>=26:
            mac=sum(cl[-12:])/12-sum(cl[-26:])/26
            mlines.append(mac)
            if len(mlines)>=9: hist.append(mac-sum(mlines[-9:])/9)
        if ema is None:
            if ema_mode=="first":ema=c
            elif i==9:ema=sum(cl[-10:])/10
        else: ema=2/11*c+9/11*ema
        ma=sum(cl[-17:])/17 if i>=16 else None
        pl.append(ema-ma if ma is not None else None)
        if i>0:
            first=False
            ph,plow=bars[i-1][1][1:3]
            psar=nxt
            if i==1:
                up=c>prev
                ep=h if up else l
                initial=plow if up else ph
                psar=initial+.02*(ep-initial)
                first=True
            if up and psar>l:
                first=True; up=False; psar=max(ep,h); ep=l; af=.02
            elif not up and psar<h:
                first=True; up=True; psar=min(ep,l); ep=h; af=.02
            if not first:
                if up and h>ep: ep=h; af=min(af+.02,.2)
                elif not up and l<ep: ep=l; af=min(af+.02,.2)
            if up:
                psar=min(psar,plow)
                if i>1: psar=min(psar,bars[i-2][1][2])
            else:
                psar=max(psar,ph)
                if i>1: psar=max(psar,bars[i-2][1][1])
            nxt=psar+af*(ep-psar)
        side=0
        if len(hist)>0 and pl[-2] is not None:
            if up and pl[-1]>0>=pl[-2] and hist[-1]>0 and rsi>72: side=1
            if not up and pl[-1]<0<=pl[-2] and hist[-1]<0 and rsi<23: side=-1
        out.append((ts,o,h,l,c,atr,side))
    return out


def sim(rows,start,end,balance,clock,pxstyle,fee,basis):
    pnl=0; orders=[]; pos=0; price=None; pending=None
    for ts,o,h,l,c,atr,side in rows:
        if not start<=ts<end: continue
        if clock=='next' and pending:
            new,tag=pending; pending=None
            px=o+pxstyle*(new if not pos else -pos)
            if pos:pnl+=(px-price)*pos
            orders.append((ts,'long' if (not pos and new==1) else 'short' if (not pos and new==-1) else 'exit',round(px,6),tag))
            pos=new; price=px if new else None
        if pos:
            floating=(c-price)*pos-(price*fee if basis=="fee-embedded" else 0)
            early=floating<0 and abs(floating/(balance+pnl-fee*sum(x[2] for x in orders)))>.01
            opp=side==-pos
            # The source multiplier is 5 * 100,000 ticks; no ordinary true range can reach its bracket inside this scope.
            if early or opp:pending=(0,'equity' if early else 'opposite')
        elif side:
            pending=(side,'signal')
        if clock=='current' and pending:
            new,tag=pending; pending=None
            px=c+pxstyle*(new if not pos else -pos)
            if pos:pnl+=(px-price)*pos
            orders.append((ts+M10,'long' if (not pos and new==1) else 'short' if (not pos and new==-1) else 'exit',round(px,6),tag))
            pos=new;price=px if new else None
    return orders,round(pnl,8),pos


def run():
    allset={}
    for sym in ('BTCUSDT','ETHUSDT'):
        raw,official,q=probes(sym)
        print('PUBLISHER_TERMINAL',sym,[(utc(t),tuple(x[:4]),x[4]) for t,x in official.items() if x[:4]==(26885.4,26888.6,26882.2,26885.6)])
        scores=[]
        for name,prices in [('binance',official),('FMZ',q)]:
            for local in (0,8):
                start=e('2023-09-16')-local*3600000;end=e('2023-10-16')-local*3600000
                for seed in (0,34,100,300):
                    s=start-seed*M10
                    if s<min(prices):continue
                    bars=[(k,prices[k]) for k in range(s,end,M10)]
                    for ema in ('first','sma'):
                        rows=signals(bars,ema)
                        triggers=[(utc(t),d) for t,_,_,_,_,_,d in rows if start<=t<end and d]
                        for balance in (1000,50000):
                            for clock in ('current','next'):
                                for offset in (0,.001):
                                    orders,pnl,pos=sim(rows,start,end,balance,clock,offset,.0001,'close')
                                    cost=round(sum(x[2] for x in orders)*.0001,8)
                                    z={'name':name,'local_display_offset':local,'seed':seed,'ema':ema,'start':start,'end':end,
                                       'balance':balance,'clock':clock,'offset':offset,'gross':pnl,'commission':cost,'pos':pos,
                                       'orders':[(utc(x[0]),*x[1:]) for x in orders],'fills':len(orders),'signals':triggers}
                                    scores.append(z)
        s=sorted(scores,key=lambda x:(abs(x['fills']-10),abs(x['gross']-526.79),abs(x['commission']-26.70066)))
        allset[sym]=s
        print(sym,'best')
        for x in s[:8]: print(tuple(x[k] for k in ('name','local_display_offset','seed','ema','balance','clock','offset','fills','gross','commission','pos')),x['orders'][:3])
    (ROOT/'model3820.json').write_text(json.dumps(allset,indent=2)+'\n',encoding='utf8',newline='\n')


if __name__=='__main__':run()
