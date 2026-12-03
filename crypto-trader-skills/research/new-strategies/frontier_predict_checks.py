"""Independent first-appearance chronology and rank-sum AUC check using committed xlsx snapshots."""
from bisect import bisect_left
from collections import Counter, defaultdict
from decimal import Decimal
from fractions import Fraction
from itertools import groupby
import json

from frontier_predict import BOOK, HERE, PATH, TIP, git, workbook


def audit():
    expected=json.loads((HERE/"frontier_predict_results.json").read_bytes())
    archive=sorted((int(t)*10**9, c) for t,c in (s.split() for s in git("log","--format=%ct %H",TIP,"--",PATH).decode().splitlines()))
    assert len({t for t,_ in archive})==len(archive)
    first_seen={}
    previous=set()
    for t,revision in archive:
        now={}
        for row in workbook(git("show",revision+":"+PATH)):
            key=(row["symbol"],row["t"])
            assert row["end"]<t
            val=(row["end"],row["gross"],row["fee"],row["funding"])
            now[key]=val
            if key in first_seen:
                assert first_seen[key][1:]==val
            else:
                first_seen[key]=(t,*val)
        assert previous<=now.keys()
        previous=set(now)
    allrows=workbook(BOOK.read_bytes())
    baskets=defaultdict(list)
    for item in allrows:baskets[item["t"]].append(item)
    samples=[]
    for decision, basket in sorted(baskets.items()):
        diffs=[]
        for item in basket:
            priors=sorted([(end, (gross+fund>fee or -gross-fund>fee))
                           for (symbol,_),(admitted,end,gross,fee,fund) in first_seen.items()
                           if symbol==item["symbol"] and admitted<decision])
            if len(priors)<4 or priors[-4][0]==priors[-3][0]:break
            recent=sum(flag for _,flag in priors[-3:])
            total=sum(flag for _,flag in priors)
            diffs.append(Fraction(recent,3)-Fraction(total,len(priors)))
        if len(diffs)!=len(basket):continue
        score=sum(diffs)/len(diffs)
        common=max(sum(r["gross"]+r["funding"]-r["fee"] for r in basket),
                   sum(-r["gross"]-r["funding"]-r["fee"] for r in basket))
        amount=sum(r["net"] for r in basket)
        samples.append((score,common>0,amount))
    outcome=Counter((s>0,y) for s,y,_ in samples)
    exp=expected["all"]
    assert [outcome[k] for k in [(True,True),(True,False),(False,True),(False,False)]]==list(exp["confusion"].values())
    assert sum(pnl for score,_,pnl in samples if score>0)==Decimal(str(exp["dollars"]["actual"]["selected"]))
    ordered=sorted(samples,key=lambda r:r[0])
    ranksum=Fraction()
    prev=0
    for _,original in groupby(ordered,key=lambda r:r[0]):
        group=list(original)
        avg_rank=Fraction(2*prev+1+len(group),2)
        ranksum+=sum(y for _,y,_ in group)*avg_rank
        prev+=len(group)
    ones=sum(y for _,y,_ in samples)
    rank_auc=(ranksum-Fraction(ones*(ones+1),2))/(ones*(len(samples)-ones))
    assert abs(float(rank_auc)-exp["auc"])<1e-12
    assert len(samples)==exp["reasons"]["scored"]
    print("Independent first-appearance chronology, unchanged verified cohorts, common-side ceiling, selected actual net and tied-rank AUC match.")


if __name__=="__main__":
    audit()

