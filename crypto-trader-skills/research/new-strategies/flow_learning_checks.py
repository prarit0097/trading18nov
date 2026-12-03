"""Independent validation of closed-bar samples, trained forecasts and chronology."""
from collections import defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from statistics import fmean
from zipfile import ZipFile
import csv,gzip,io,json,math,sys

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/flow-learning")
COINS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD","DOGEUSD")
MONTHS=[1,2,3,4,5,6,9,10]


def read(p):return json.loads(gzip.decompress(p.read_bytes()))


def same(a,b):assert math.isclose(a,b,rel_tol=1e-9,abs_tol=1e-8),(a,b)


def wire(src,m,rows):
    for i,s in enumerate(COINS):
        r=src["receipts"][s];name=r["url"].split("/")[-1]
        assert r["url"]==f"https://data.binance.vision/data/futures/um/monthly/klines/{s}T/5m/{s}T-5m-2026-{m:02}.zip"
        if r["status"]=="unavailable":
            assert all(row[1][i]==[None,None] for row in rows);continue
        assert sha256((CACHE/name).read_bytes()).hexdigest()==r["sha256"]==(CACHE/(name+".CHECKSUM")).read_text().split()[0]
        with ZipFile(CACHE/name) as z:
            csvname,=z.namelist()
            with z.open(csvname) as f:
                data={}
                for row in csv.reader(io.TextIOWrapper(f,encoding="utf8")):
                    if not row[0].isdigit():continue
                    t=int(row[0])//1000
                    assert t not in data and t*1000==int(row[0]) and (t+300)*1000-1==int(row[6])
                    data[t]=tuple(D(row[j]) for j in (1,4,7,10))
        for t,coins in rows:
            bar=data.get(t-600);prior=[data.get(t-600-j*300) for j in range(1,6)]
            feat,label=coins[i]
            if not bar or not bar[2] or any(not b or not b[2] for b in prior):assert feat is None
            else:assert list(map(D,feat))==[*bar,sum(b[2] for b in prior),sum(b[3] for b in prior)]
            if all(u in data and data[u][2] for u in (t,t+600)):assert list(map(D,label))==[data[t][0],data[t+600][0]]
            else:assert label is None


def sample(data):
    states=[];labels=[]
    for feat,y in data:
        if feat:
            o,c,q,b,pq,pb=map(D,feat);signed=b-(q-b);prior=pb-(pq-pb)
            ternary=lambda x:(x>0)-(x<0)
            states.append((ternary(signed),abs(signed)*100>=15*q,ternary(signed)==ternary(prior),ternary(signed)==ternary(c-o)))
        else:states.append(None)
        if y:
            a,b=map(Fraction,y);labels.append(tuple(float((side*(b-a)-(a+b)*Fraction(89,100000))*10000/a) for side in (1,-1)))
        else:labels.append(None)
    if any(x is None for x in states):return None,labels
    full=[(*state,state[0]!=0 and sum(a[0]==state[0] for a in states)>=3) for state in states]
    return full,labels


def profiles(time_rows):
    values=defaultdict(list)
    for t,obs in time_rows:
        states,labels=sample(obs)
        if states:
            for coin,(state,x) in enumerate(zip(states,labels)):
                if x is not None:
                    for key in ((coin,state),(coin,None)):
                        values[key].append([*x,int(x[0]>0),int(x[1]>0),max(0.,-50-x[0]),max(0.,-50-x[1])])
    means={k:list(map(fmean,zip(*rs))) for k,rs in values.items()}
    return {k:(len(v),means[k]) for k,v in values.items()}


def run(raw):
    scores=read(ROOT/"flow_learning_scores.json.gz");records={}
    assert scores["orders"]==0 and scores["protocol"]==sha256((ROOT/"flow_learning_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    for m in MONTHS:
        p=ROOT/f"flow_learning_features_{m:02}.json.gz";data=read(p);rr=data["rows"]
        assert sha256(p.read_bytes()).hexdigest()==scores["inputs"][p.name]
        if raw:wire(data,m,rr)
        assert [t for t,_ in rr]==list(range(int(datetime(2026,m,1,tzinfo=timezone.utc).timestamp())+2100,int(datetime(2026,m+1,1,tzinfo=timezone.utc).timestamp()),3600))
        records[m]=rr
    for i,(tr,tests) in enumerate(((MONTHS[:4],{"validation":[5,6]}),(MONTHS[:6],{"september":[9],"october":[10]}))):
        old=[x for m in tr for x in records[m]]
        f=profiles(old);info=scores["fits"][i]
        assert sum(f[(i,None)][0] for i in range(5))==info["asset_labels"]
        for b,months in tests.items():
            new=[x for m in months for x in records[m]]
            assert old[-1][0]+600<new[0][0]-2100
            for (t,obs),actual in zip(new,scores["blocks"][b]["rows"],strict=True):
                assert actual["t"]==t
                states,ys=sample(obs)
                if not states:
                    assert not actual["side"] and not actual["admit"];continue
                terms=[]
                for j,state in enumerate(states):
                    n,vec=f.get((j,state),(0,[0]*6));_,global_mean=f[(j,None)]
                    terms.append([(g*50+n*l)/(50+n) for g,l in zip(global_mean,vec)])
                pred=list(map(fmean,zip(*terms)));score=[pred[h]-pred[h+4]/4 for h in (0,1)]
                side=(score[0]>score[1])-(score[1]>score[0]);use=side!=0 and max(score)>0
                assert actual["side"]==side and actual["admit"]==use
                for src,want in zip(actual["score_bp"]+actual["mean_net_bp"]+actual["mean_win"]+actual["excess_downside_bp"],score+pred):same(src,want)
                if all(y is not None for y in ys):
                    for j in (0,1):same(actual["equal_weight_label_net_bp"][j],fmean(y[j] for y in ys))
            print(b,len(new),"out-of-fit clocks; independently reconstructed features, labels, support, forecasts and cost gate")


if __name__=="__main__":run("--raw" in sys.argv)
