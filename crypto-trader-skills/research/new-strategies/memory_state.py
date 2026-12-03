"""Source prevalence and matched-pair enrollment, sealed before pricing."""
from collections import Counter,defaultdict,deque
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import gzip,json

ROOT=Path(__file__).resolve().parent
STUDY=ROOT/"memory_state_source.json.gz"
SCRATCH=Path("F:/Trade-research-scratch/openlot-census")
BEGIN,END=1795824000,1796169600
ASSETS=("BTCUSD","ETHUSD")
LABEL="nov28_dec02"
def read(path):return json.loads(gzip.decompress(path.read_bytes()))
def seal(path,data):
    if path.exists():
        assert read(path)==data
        return
    path.write_bytes(gzip.compress(json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode(),mtime=0))


def sources():
    market=defaultdict(dict);receipts={}
    for row in read(ROOT/"openlot_census_source_receipts.json.gz"):
        if row["block"]!=LABEL or row["s"] not in ASSETS or row["day"]>=END:continue
        p=SCRATCH/(sha256(row["url"].encode()).hexdigest()+".gz")
        raw=gzip.decompress(p.read_bytes());digest=sha256(raw).hexdigest();assert digest==row["sha256"]
        records=json.loads(raw)["result"];assert len(records)==row["n"]
        market[row["s"]].update((r["time"],r) for r in records);receipts[row["url"]]=digest
    allcfg=read(ROOT/"openlot_results.json.gz")["configs"];eligible={}
    for r in allcfg:
        if r["id"] in (5068,2078,4785,5364,5233) or not r["adverse_both_positive"] or not any(w["unsettled"] for w in r["windows"]):continue
        minute,coins=eligible.setdefault(r["id"],(r["minutes"],set()))
        coins.update(ASSETS if " + " in r["market"] else (r["market"],))
    assert len(eligible)==10
    peer=defaultdict(set)
    for r in read(ROOT/"openlot_census_entries.json.gz")["entries"]:
        if r["id"] not in eligible:continue
        n,coins=eligible[r["id"]]
        for segment in r["results"]:
            if segment["s"] in coins and segment["period"]==LABEL:
                assert "error" not in segment
                peer[segment["s"]].update(item[0]//1000+n*60 for item in segment["entries"])
    return market,receipts,peer,sorted(eligible)


def signal(series,peer):
    state=0;closes=deque(maxlen=14);clocks=[];counts=Counter();warm=[]
    for finish in range(BEGIN-7*86400+3600,END,3600):
        g=[series.get(u) for u in range(finish-3600,finish,300)]
        active=[b for b in g if b and b["volume"]>0]
        t=finish+300
        if not all(g) or not active:
            state=0;closes.clear();status="incomplete_or_inactive_hour";price=None
        else:
            price=F(str(active[-1]["close"]));closes.append(price)
            if len(closes)<14:status="missing_14_hours"
            else:
                dev=10000*(price-sum(closes)/14)/price
                if abs(dev)<3:state=1;status="long_boundary"
                elif abs(dev)>54:state=-1;status="short_boundary"
                else:status="interior" if state else "unseeded"
                if status=="interior" and t>=BEGIN:
                    clocks.append(dict(t=t,sign=state,deviation=str(dev),peer=any(t-3900<u<=t-300 for u in peer)))
        warm.append([finish,str(price) if price is not None else None])
        if BEGIN<=t<END:counts[status]+=1
    assert sum(counts.values())==96
    return clocks,dict(counts),warm


def matching(clocks):
    candidates=[]
    for lo in (r for r in clocks if r["sign"]==1):
        for sh in (r for r in clocks if r["sign"]==-1):
            a,b=F(lo["deviation"]),F(sh["deviation"]);diff=abs(abs(a)-abs(b))
            if a*b<0 or ((a==0)!=(b==0)) or diff>F(59,10):continue
            candidates.append((diff,max(lo["t"],sh["t"]),lo["t"],sh["t"]))
    used=set();matched=[]
    for diff,_,lt,st in sorted(candidates):
        if lt in used or st in used:continue
        matched.append([lt,st,str(diff)]);used.update((lt,st))
    return matched


def run():
    market,receipts,peer,families=sources();assets={}
    for s in ASSETS:
        clocks,counts,warm=signal(market[s],peer[s]);pairs=matching(clocks)
        lookup={r["t"]:r for r in clocks}
        assets[s]=dict(clocks=clocks,counts=counts,pairs=pairs,warm=warm,
                       peer_pair_count=sum(lookup[x]["peer"] and lookup[y]["peer"] for x,y,_ in pairs))
        print(s,counts,dict(Counter(r["sign"] for r in clocks)),len(pairs),"peer",assets[s]["peer_pair_count"])
    eligible=all(len(assets[s]["pairs"])>=3 for s in ASSETS)
    source=read(ROOT/"openlot_traces.json.gz")["traces"]["5068"]["results"][0]["source_sha256"]
    seal(STUDY,dict(assets=assets,receipts=receipts,peer_families=families,passes=eligible,
         source_sha256=source,protocol=sha256((ROOT/"memory_state_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()))
    return eligible


if __name__=="__main__":run()
