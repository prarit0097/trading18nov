"""Independent exhaustive cost bound plus a minute-resolution funding publication diagnostic."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
import sys
from urllib.parse import urlencode

from carry_window import BASE,ROOT,PACK,REPORT,WARM,UNITS,blocks,get,market,result,warmup

MINUTES=ROOT/"carry_window_minutes.json.gz"


def verify(collect):
    funding=json.loads(gzip.decompress(PACK.read_bytes()))
    products={s:result(funding[s]) for s in UNITS}
    tape=market(funding,products);warmup(tape,False)
    record=json.loads(REPORT.read_bytes())
    assert sha256(PACK.read_bytes()).hexdigest()==record["source_sha256"]
    assert sha256(WARM.read_bytes()).hexdigest()==record["warmup_sha256"]
    jobs={}
    for label,(a,b) in blocks().items():
        for s in UNITS:
            q=urlencode(dict(symbol="FUNDING:"+s,resolution="1m",start=a-9*3600,end=a+600))
            jobs[f"minute-{label}-{s}"]=BASE+"/history/candles?"+q
    if collect and not MINUTES.exists():
        with ThreadPoolExecutor(max_workers=3) as pool:data=dict(pool.map(get,jobs.items()))
        with MINUTES.open("xb") as f:f.write(gzip.compress(json.dumps(data,sort_keys=True,separators=(",",":")).encode(),mtime=0))
    p=json.loads(gzip.decompress(MINUTES.read_bytes())); assert set(p)==set(jobs)
    diagnostics={};checks=updates=0
    for label,(a,b) in blocks().items():
        hist=record["blocks"][label]["rows"]
        assert [r["t"] for r in hist]==list(range(a,b,3600))
        seen={s:0 for s in UNITS}
        for row in hist:
            h=row["t"];car=[];expense=[]
            for s,n in UNITS.items():
                f,i,trade=[tape[label,s,k] for k in ("funding","index","trade")]
                rate=max(abs(x) for u in (h-3600,h) for x in f[u])
                idx=max(x for u in (h-3600,h) for x in i[u])
                px=min(x for u in (h-3600,h) for x in trade[u])
                car.append(n*rate*idx*D(".01"));expense.append(n*px*(D(".00059")+D(".00030"))*2)
                if f[h-3600][3]!=f[h][3]:
                    assert h%int(products[s]["product_specs"]["rate_exchange_interval"])==0
                    updates+=1;seen[s]+=1
            assert abs(sum(car)-D(row["max_usd"]))<D("1e-18") and abs(sum(expense)-D(row["cost_lower_usd"]))<D("1e-16")
            assert sum(car)<sum(expense)
            checks+=1
        diag={}
        for s in UNITS:
            key=f"minute-{label}-{s}";assert p[key]["url"]==jobs[key]
            bars=result(p[key]);m={r["time"]:D(str(r["close"])) for r in bars}
            assert len(m)==len(bars) and all(a-9*3600<=k<=a+600 and k%60==0 for k in m)
            # Use last minute already closed at least 60 seconds before entry; no settlement known from these values.
            prior=a-420
            before=m.get(prior);at=m.get(a);after=m.get(a+60)
            diag[s]=dict(lagged_prior=before,at_boundary=at,after=after,prior_available=before is not None,
                         values_differ=(before!=at if None not in (before,at) else None),changes_within_block=seen[s])
        diagnostics[label]=diag
    print(checks,"verified; hourly rate changes",updates,"all on eight-hour grid.")
    print(json.dumps(diagnostics,default=str,sort_keys=True))


if __name__=="__main__":verify("--collect" in sys.argv)
