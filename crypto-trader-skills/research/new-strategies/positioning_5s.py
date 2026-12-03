"""Probe and audit five-second public Delta tapes at the prior positioning clocks."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
import gzip
import json
import sys
import time

from collect import BASE
from positioning_minute import candidates, RESULTS, PRIOR

ROOT=Path(__file__).resolve().parent
CACHE=Path("F:/Trade-research-scratch/positioning_5s")
ARCHIVE=ROOT/"positioning_5s_tape.json.gz"
OUTPUT=ROOT/"positioning_5s_results.json"
NAMES=("BTCUSD","ETHUSD","MARK:BTCUSD","MARK:ETHUSD")


def get(job):
    t,s=job
    path=CACHE/f"{t}-{s.replace(':','-')}.json"
    if path.exists():return json.loads(path.read_bytes())
    query=dict(symbol=s,resolution="5s",start=t,end=t+604)
    for attempt in range(3):
        try:
            with urlopen(BASE+"?"+urlencode(query),timeout=18) as response:
                code=response.status; body=json.load(response)
            break
        except HTTPError as err:
            if err.code<500 and err.code!=429:
                code=err.code;body=json.load(err);break
            if attempt==2:raise
        except OSError:
            if attempt==2:raise
        time.sleep(2**attempt)
    rows=[]; error=body.get("error")
    if code==200:
        assert body["success"] is True and error is None
        for v in body["result"]:
            u=v["time"]; a,h,l,c=[v[i] for i in ("open","high","low","close")]
            assert u%5==0 and t<=u<=t+600 and 0<l<=min(a,c)<=max(a,c)<=h
            vol=v.get("volume") or 0
            assert vol>=0
            rows.append([u,a,h,l,c,vol])
        rows.sort();assert len({v[0] for v in rows})==len(rows)
    result=dict(query=query,http=code,error=error,rows=rows)
    raw=json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    path.write_bytes(raw)
    return result


def collect(probe=False):
    CACHE.mkdir(exist_ok=True,parents=True)
    frozen=list(candidates()); ticks=sorted({x[2] for x in frozen})
    probes=[min(x[2] for x in frozen if x[0]==m) for m in ("july","august")]
    with ThreadPoolExecutor(4) as pool:
        bounded=list(pool.map(get,[(t,s) for t in probes for s in NAMES]))
        supported={v["query"]["symbol"] for v in bounded if v["http"]==200}
        print([(v["query"]["symbol"],v["query"]["start"],v["http"],v["error"],len(v["rows"])) for v in bounded],flush=True)
        if probe:return
        checks=list(pool.map(get,[(t,s) for t in ticks for s in sorted(supported)]))
        control=list(pool.map(get,[(1795442700,s) for s in ("BTCUSD","ETHUSD")]))
    keyed={(v["query"]["start"],v["query"]["symbol"]):v for v in bounded+checks}
    payload=dict(probe_clocks=probes,prior_attempts=len(frozen),unique_clocks=ticks,streams=sorted(supported),positive_control=control,
                 receipts=[keyed[k] for k in sorted(keyed)])
    raw=json.dumps(payload,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    ARCHIVE.write_bytes(gzip.compress(raw,mtime=0))


def score():
    """Record unknown pricing for every attempt after checking all requested evidence."""
    raw=ARCHIVE.read_bytes(); payload=json.loads(gzip.decompress(raw))
    received={(v["query"]["start"],v["query"]["symbol"]):v for v in payload["receipts"]}
    prior=json.loads(RESULTS.read_bytes())
    attempts={(m,name,t):sides for m,name,t,sides,_,_ in candidates()}
    assert set(attempts)=={(v["month"],v["rule"],v["slot"]) for v in prior["observations"]}
    times=sorted({t for _,_,t in attempts})
    assert times==payload["unique_clocks"] and len(attempts)==48 and len(times)==41
    for t in times:
        for s in ("BTCUSD","ETHUSD"):
            v=received[t,s]
            assert v["query"]==dict(start=t,end=t+604,resolution="5s",symbol=s)
            if v["http"]!=200 or v["error"] is not None or v["rows"]:
                raise ValueError("Historical availability changed; inspect individual bars before scoring")
    for t in payload["probe_clocks"]:
        for s in ("MARK:BTCUSD","MARK:ETHUSD"):
            v=received[t,s]
            assert v["http"]==400 and v["error"]["code"]=="bad_schema"
            assert v["error"]["context"]["schema_errors"][0]["message"]=="5s resolution is supported only for BTCUSD, ETHUSD"
    controls={}
    for q in payload["positive_control"]:
        assert q["http"]==200 and q["rows"]
        sym=q["query"]["symbol"]; t=q["query"]["start"]
        points={r[0]:r for r in q["rows"]}
        controls[sym]=dict(rows=len(points),volume_positive=sum(v[5]>0 for v in points.values()),
                           entry=points.get(t),deadline=points.get(t+600))
    groups={}
    records=[]
    for r in prior["observations"]:
        grp=groups.setdefault(r["rule"],dict(attempts=0,one_minute_mark_priced=0,one_minute_mark_known_net=0,
                                              paired_five_second_baskets=0,paired_net=None))
        grp["attempts"]+=1; net=r["mark_trigger"]["net"]
        if net is not None:
            grp["one_minute_mark_priced"]+=1;grp["one_minute_mark_known_net"]+=net
        sides=attempts[r["month"],r["rule"],r["slot"]]
        assert set(sides)=={"BTCUSD","ETHUSD","SOLUSD","XRPUSD"} and all(d in (-1,1) for d in sides.values())
        records.append(dict(month=r["month"],rule=r["rule"],slot=r["slot"],sides=sides,one_minute_mark_net=net,
                            five_second_entry="no_BTC_or_ETH_bars",five_second_exit="no_BTC_or_ETH_bars",
                            mark_trigger="unsupported_resolution",five_second_gross=None,five_second_net=None))
    return dict(source=BASE,price_step_seconds=5,expected_bars_per_complete_window=121,
                archive_sha256=sha256(raw).hexdigest(),original_attempts_sha256=sha256(PRIOR.read_bytes()).hexdigest(),
                prior_minute_sha256=sha256(RESULTS.read_bytes()).hexdigest(),
                historical_accepted_queries=2*len(times),historical_accepted_rows=0,
                qualified_five_second_baskets=0,by_rule=groups,positive_control=controls,observations=records,
                basket_return=None,orders=0)


if __name__=="__main__":
    if len(sys.argv)!=2 or sys.argv[1] not in ("probe","capture","score","verify"):
        raise SystemExit("Use probe, capture, score or verify")
    mode=sys.argv[1]
    if mode in ("probe","capture"):collect(probe=mode=="probe")
    elif mode=="score":
        OUTPUT.write_text(json.dumps(score(),sort_keys=True,separators=(",",":"),allow_nan=False)+"\n",encoding="utf8")
    else:
        assert score()==json.loads(OUTPUT.read_bytes())
        print("Verified all 48 recorded opportunities and 41 distinct market clocks.")
