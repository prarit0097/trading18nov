"""Audit the four March residual attempts using the venue's finer public candle data."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen
import argparse
import gzip
import json

from collect import BASE

ROOT = Path(__file__).resolve().parent
TAPE = ROOT / "residual_5s_inputs.json.gz"
OUTPUT = ROOT / "residual_5s_results.json"
SYMBOLS = ("BTCUSD","ETHUSD","SOLUSD","XRPUSD")
SERIES = [prefix+s for s in SYMBOLS for prefix in ("","MARK:")]


def fetch(job):
    t, symbol = job
    url = BASE+"?"+urlencode(dict(symbol=symbol,resolution="5s",start=t,end=t+604))
    try:
        with urlopen(url,timeout=15) as response:
            code, raw = response.status, response.read()
    except HTTPError as error:
        code,raw = error.code,error.read()
    return dict(t=t,symbol=symbol,url=url,status=code,body_sha256=sha256(raw).hexdigest(),
                received=datetime.now(timezone.utc).isoformat(),body=raw.decode("utf8"))


def capture(times):
    with ThreadPoolExecutor(4) as pool:
        records=list(pool.map(fetch,[(times[0],s) for s in SERIES]))
        supported=[r["symbol"] for r in records if r["status"]==200 and json.loads(r["body"]).get("success") is True]
        records.extend(pool.map(fetch,[(t,s) for t in times[1:] for s in supported]))
    with TAPE.open("xb") as dst:
        dst.write(gzip.compress(json.dumps(records,separators=(",",":")).encode(),mtime=0))


def audit():
    source=ROOT/"residual_newdays_results.json"
    march=json.loads(source.read_bytes())["blocks"]["march"]
    attempts={row["entry"]:row for row in [*march["baskets"],*march["unresolved"]]}
    rows=json.loads(gzip.decompress(TAPE.read_bytes()))
    result={}
    for rec in rows:
        t,s=rec["t"],rec["symbol"]
        assert t in attempts and s in SERIES and sha256(rec["body"].encode()).hexdigest()==rec["body_sha256"]
        body=json.loads(rec["body"])
        if rec["status"]!=200:
            finding=dict(http_status=rec["status"],error=body.get("error"))
        else:
            if body.get("success") is not True:
                raise ValueError("Unexpected success status")
            bars={r["time"]:r for r in body["result"] if t<=r["time"]<=t+600}
            if len(bars)!=len(body["result"]) or any(k%5 for k in bars):
                raise ValueError("Duplicate, outside-range or off-grid five-second records")
            covered=[(k,r) for k,r in bars.items() if r.get("volume",0)>0]
            finding=dict(bars=len(bars),expected=121,positive_volume_bars=len(covered),
                         entry=bars.get(t),deadline=bars.get(t+600))
            leg=next((r for r in attempts[t].get("legs",[]) if r["symbol"]==s.removeprefix("MARK:")),None)
            if leg:
                finding["original_trade_candle_leg"]={k:leg[k] for k in ("side","entry_price","exit_price","stop","target","reason")}
                if s.startswith("MARK:") and len(bars)==121:
                    before=[bars[k] for k in sorted(bars) if k<t+600]
                    if leg["side"]>0:
                        stop=next((r["time"] for r in before if r["low"]<=leg["stop"]),None)
                        target=next((r["time"] for r in before if r["high"]>=leg["target"]),None)
                    else:
                        stop=next((r["time"] for r in before if r["high"]>=leg["stop"]),None)
                        target=next((r["time"] for r in before if r["low"]<=leg["target"]),None)
                    finding.update(first_stop_bin=stop,first_target_bin=target)
        bucket=result.setdefault(str(t),{})
        if s in bucket:
            raise ValueError("Repeated receipt")
        bucket[s]=finding
    return dict(source_sha256=sha256(source.read_bytes()).hexdigest(),tape_sha256=sha256(TAPE.read_bytes()).hexdigest(),
                scheduled_attempts=sorted(attempts),observations=result,account_fills=0,account_net=None)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--collect",action="store_true")
    args=parser.parse_args()
    if args.collect:
        march=json.loads((ROOT/"residual_newdays_results.json").read_bytes())["blocks"]["march"]
        capture(sorted(x["entry"] for x in [*march["baskets"],*march["unresolved"]]))
    result=audit()
    OUTPUT.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8")
    for t,markets in result["observations"].items():
        print(t,{s:(r.get("bars"),r.get("positive_volume_bars"),r.get("http_status")) for s,r in markets.items()})
