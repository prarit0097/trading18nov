"""Validate official candle bodies, requested windows and independent risk/exit calculations."""
from collections import defaultdict
from datetime import datetime, timezone
from fractions import Fraction
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlparse

from r6_session_transport_checks import inspect, matched
from r6_session_transport import load

ROOT=Path(__file__).resolve().parent
ASSETS=("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
STREAMS=set(ASSETS)|{"MARK:"+s for s in ASSETS}
VENUES={"demo":"cdn-ind.testnet.deltaex.org","production":"api.india.delta.exchange"}
CACHE=Path("F:/Trade-research-scratch/event-lending-market")


def digest(path):return sha256(path.read_bytes()).hexdigest()


def verify(raw):
    registry=ROOT/"event_lending_signals.json";market=ROOT/"event_lending_market.json.gz"
    product=ROOT/"shock_recovery_inputs.json.gz";result=ROOT/"event_lending_model_results.json.gz"
    src=load(market);decision=load(registry);out=load(result);props=load(product)
    assert digest(registry)==src["registry_sha256"]==out["registry_sha256"] and digest(market)==out["market_sha256"]
    assert digest(product)==src["product_archive_sha256"] and digest(ROOT/"event_lending_chain.json.gz")==src["chain_sha256"]
    assert out["orders"]==0
    eligible={name:r["tradable"] for name,r in decision["blocks"].items() if r["state"]=="verified"}
    want={minute for ts in eligible.values() for t in ts for minute in range(t-60,t+601,60)}
    for venue,pages in src["venues"].items():
        tape=defaultdict(dict);queried=defaultdict(set)
        assert venue in VENUES
        for q in pages:
            url=urlparse(q["url"]);params=parse_qs(url.query)
            assert url.scheme=="https" and url.hostname==VENUES[venue] and url.path=="/v2/history/candles"
            assert q["resolution"]=="1m" and params["resolution"]==["1m"] and params["symbol"]==[q["symbol"]] and q["symbol"] in STREAMS
            a,b=(int(params[k][0]) for k in ("start","end"))
            minutes=set(range(a,b+1,60))
            assert minutes<=want and not minutes&queried[q["symbol"]]
            queried[q["symbol"]]|=minutes
            rows=q["rows"]
            assert len(rows)==len({r[0] for r in rows}) and all(r[0] in minutes and 0<r[3]<=min(r[1],r[4])<=max(r[1],r[4])<=r[2] and r[5]>=0 for r in rows)
            if raw:
                original=gzip.decompress((CACHE/venue/(sha256(q["url"].encode()).hexdigest()+".gz")).read_bytes())
                assert sha256(original).hexdigest()==q["response_sha256"]
                doc=json.loads(original);assert doc["success"] and len(doc["result"])==q["source_rows"]
                recovered=sorted([r[k] for k in ("time","open","high","low","close")]+[r.get("volume") or 0] for r in doc["result"] if r["time"] in minutes)
                assert sorted(rows)==recovered
            tape[q["symbol"]].update({r[0]:r for r in rows})
        assert all(queried[s]==want for s in STREAMS)
        for month,times in eligible.items():
            block=out["blocks"][month]
            assert block["tradable"]==times and block["source_status"]=="verified"
            rows=[dict(t=t,sides=dict.fromkeys(ASSETS,-1)) for t in times]
            v=block["venues"][venue]
            for e in rows:
                t=e["t"];window=set(range(t-60,t+601,60))
                assert v["observed_minutes_of_12"][str(t)]=={s:len(window&set(tape[s])) for s in STREAMS}
                activity=v["offer_activity"][str(t)]
                for epoch,field in ((t-60,"prior_contract_volume"),(t,"entry_contract_volume")):
                    assert activity[field]=={s:(tape[s][epoch][5] if epoch in tape[s] else None) for s in ASSETS}
                floor=activity["minimum_notional_margin_before_fees_at_prior_close"]
                if any(not n for n in activity["prior_contract_volume"].values()):assert floor is None
                else:
                    amount=sum(Fraction(3,5)*Fraction(str(tape[s][t-60][4]))*Fraction(props[venue+"_products"][s]["contract_value"]) for s in ASSETS)
                    assert amount==Fraction(floor)
            for walk in (False,True):
                run="chronological" if walk else "standalone"
                fills={}
                for label,arm in (("short","candidate"),("long","long")):
                    book=v["policies"][label];stats=book["summary"][run]
                    fills[label]=inspect(rows,tape,props[venue+"_products"],book,arm,walk)
                    dates=sorted({datetime.fromtimestamp(t,timezone.utc).date().isoformat() for t in fills[label]})
                    assert stats["active_utc_dates"]==dates
                    assert stats["win_rate_known"]==(sum(n>0 for n in fills[label].values())/len(fills[label]) if fills[label] else None)
                matched(fills["short"],fills["long"],v["matched"][run])
        print(venue,len(pages),"native venue responses,",len(want),"unique queried minutes across",len(STREAMS),"streams, matched arms replayed")
    for month,r in decision["blocks"].items():
        if r["state"]!="verified":assert out["blocks"][month]=={"source_status":"unknown","venues":None}


if __name__=="__main__":verify("--raw" in sys.argv)
