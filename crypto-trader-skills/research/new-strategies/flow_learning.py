"""Supervised cost- and downside-adjusted order-flow classifier trained on separate months."""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from decimal import Decimal as D
import csv,gzip,io,json,math,sys
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from round6_inputs import BASE,fetch
from seasonal_room import read,save

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/flow-learning")
SPEC="dfb3cd7c89b53392298a2a509277a903a87243d6bb6a2a21b0f406d3ea862a4c"
MONTHS=(1,2,3,4,5,6,9,10)
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD","DOGEUSD")
FEE=.00089
SIGNALS=ROOT/"flow_learning_scores.json.gz"


def hashfile(p):return sha256(p.read_bytes()).hexdigest()


def assetfile(m):return ROOT/f"flow_learning_features_{m:02}.json.gz"


def schedule(m):
    def epoch(i):return int(datetime(2026,i,1,tzinfo=timezone.utc).timestamp())
    return range(epoch(m)+2100,epoch(m+1),3600)


def archive(m,s):
    sym=s+"T";name=f"{sym}-5m-2026-{m:02}.zip"
    url=f"{BASE}/monthly/klines/{sym}/5m/{name}"
    receipt=fetch((CACHE,url))
    if receipt["status"]!="verified":return s,receipt,{}
    data={}
    with ZipFile(CACHE/name) as z:
        file,=z.namelist()
        with z.open(file) as raw:
            for i,row in enumerate(csv.reader(io.TextIOWrapper(raw,encoding="utf8"))):
                if not i and row[0]=="open_time":continue
                t=int(row[0])//1000
                assert t%300==0 and t not in data and int(row[0])==1000*t and int(row[6])==1000*(t+300)-1
                o,c,q,b=map(D,(row[1],row[4],row[7],row[10]))
                assert min(o,c)>0 and 0<=b<=q
                data[t]=(o,c,q,b)
    out={}
    for t in schedule(m):
        six=[data.get(a) for a in range(t-2100,t-300,300)]
        feat=None;y=None
        if all(q and q[2]>0 for q in six):
            o,c,q,b=six[-1];pq=sum(row[2] for row in six[:-1]);pb=sum(row[3] for row in six[:-1])
            feat=[str(x) for x in (o,c,q,b,pq,pb)]
        if t in data and t+600 in data and min(data[t][2],data[t+600][2])>0:
            y=[str(data[a][0]) for a in (t,t+600)]
        out[str(t)]=[feat,y]
    return s,receipt,out


def capture_features():
    CACHE.mkdir(exist_ok=True,parents=True)
    with ThreadPoolExecutor(5) as pool:
        for m in MONTHS:
            f=assetfile(m)
            if f.exists():continue
            input_rows=list(pool.map(lambda s:archive(m,s),COINS))
            rows=[[t,[vals.get(str(t),[None,None]) for _,_,vals in input_rows]] for t in schedule(m)]
            save(f,dict(protocol=SPEC,coins=COINS,receipts={s:r for s,r,_ in input_rows},rows=rows))
            print(m,len(rows),f.stat().st_size,flush=True)


def sign(x):return (x>0)-(x<0)


def examples(months):
    for m in months:
        data=read(assetfile(m));assert data["protocol"]==SPEC and data["coins"]==list(COINS)
        assert [r[0] for r in data["rows"]]==list(schedule(m))
        for t,rows in data["rows"]:
            fs=[r[0] for r in rows]
            states=None
            if all(fs):
                intermediate=[]
                for f in fs:
                    o,c,q,b,pq,pb=map(D,f)
                    imbalance=2*b-q;d=sign(imbalance)
                    intermediate.append((d,abs(imbalance)>=D(".15")*q, d==sign(2*pb-pq),d==sign(c-o)))
                breadth=Counter(r[0] for r in intermediate)
                states=[(d,high,persist,price,bool(d and breadth[d]>=3)) for d,high,persist,price in intermediate]
            labels=[]
            for _,y in rows:
                if y is None:labels.append(None);continue
                a,b=map(D,y);r=float(b/a-1)
                labels.append([1e4*(side*r-FEE*(2+r)) for side in (1,-1)])
            yield t,states,labels


def sums():
    return [0.0]*7


def fit(months):
    acc=defaultdict(sums);days=set();count=0;support=0
    for t,states,labels in examples(months):
        if not states:continue
        count+=1
        for i,(state,values) in enumerate(zip(states,labels)):
            if values is None:continue
            support+=1;days.add(t//86400)
            sumrow=[1,*values,*[int(x>0) for x in values],*[max(0.,-50-x) for x in values]]
            for key in ((i,None),(i,state)):
                for j,num in enumerate(sumrow):acc[key][j]+=num
    return acc,dict(feature_clocks=count,asset_labels=support,utc_dates=len(days),months=list(months),states=len(acc)-5)


def forecast(acc,states):
    estimates=[]
    for i,state in enumerate(states):
        g=acc[(i,None)];local=acc.get((i,state),[0]*7)
        assert g[0]>0
        estimates.append([(x+50*a/g[0])/(local[0]+50) for x,a in zip(local[1:],g[1:])])
    means=[math.fsum(v[j] for v in estimates)/5 for j in range(6)]
    score=[means[j]-.25*means[j+4] for j in (0,1)]
    side=sign(score[0]-score[1]);return side,score,means


def evaluation(months,acc):
    out=[]
    for t,states,labels in examples(months):
        if not states:
            out.append(dict(t=t,side=0,admit=False,status="source_unknown"));continue
        side,score,means=forecast(acc,states);i=0 if side>0 else 1
        available=all(x is not None for x in labels)
        net=[math.fsum(x[j] for x in labels)/5 for j in (0,1)] if available else None
        win=[sum(x[j]>0 for x in labels)/5 for j in (0,1)] if available else None
        out.append(dict(t=t,side=side,admit=bool(side and score[i]>0),score_bp=score,mean_net_bp=means[:2],
                        mean_win=means[2:4],excess_downside_bp=means[4:],equal_weight_label_net_bp=net,
                        fraction_asset_labels_won=win,status=("direction" if side else "tie")))
    return out


def external(rows):
    out={}
    for filtered in (False,True):
        events=[x for x in rows if x["side"] and (x["admit"] or not filtered)]
        labeled=[x for x in events if x["equal_weight_label_net_bp"] is not None]
        name="admitted" if filtered else "all_directions";out[name]={}
        for arm in ("candidate","reverse","long"):
            ids=[0 if (x["side"] if arm=="candidate" else -x["side"] if arm=="reverse" else 1)>0 else 1 for x in labeled]
            vals=[x["equal_weight_label_net_bp"][i] for i,x in zip(ids,labeled)]
            s=dict(offered=len(events),priced=len(vals),active_dates=len({x["t"]//86400 for x in labeled}),net_wins=sum(x>0 for x in vals))
            if vals:
                s.update(mean_net_bp=math.fsum(vals)/len(vals),mean_predicted_asset_win=math.fsum(x["mean_win"][i] for i,x in zip(ids,labeled))/len(vals),
                   mean_observed_asset_win=math.fsum(x["fraction_asset_labels_won"][i] for i,x in zip(ids,labeled))/len(vals),
                   gross_direction_wins=sum(x["equal_weight_label_net_bp"][i]>x["equal_weight_label_net_bp"][1-i] for i,x in zip(ids,labeled)))
            out[name][arm]=s
    return out


def build():
    initial,fit_summary=fit((1,2,3,4));final,final_summary=fit((1,2,3,4,5,6))
    doc=dict(protocol=SPEC,inputs={assetfile(m).name:hashfile(assetfile(m)) for m in MONTHS},fits=[fit_summary,final_summary],blocks={},orders=0)
    for name,ms,a in (("validation",(5,6),initial),("september",(9,),final),("october",(10,),final)):
        rows=evaluation(ms,a);doc["blocks"][name]=dict(rows=rows,external=external(rows))
        print(name,len(rows),sum(x["admit"] for x in rows),flush=True)
    save(SIGNALS,doc)


if __name__=="__main__":
    assert sha256((ROOT/"flow_learning_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC
    if "--capture" in sys.argv:capture_features()
    build()
