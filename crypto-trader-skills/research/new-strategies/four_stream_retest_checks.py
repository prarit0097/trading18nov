"""Independently classify the closed trade/mark retest on each registered clock."""
from collections import Counter,defaultdict
from datetime import datetime,timezone
from hashlib import sha256
import gzip
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def signed_retest(rows, sign):
    # Reflect all prices for a short and apply the same long-side inequalities.
    normalized=[(low,high,close) if sign==1 else (-high,-low,-close) for _,high,low,close in rows]
    lo=min(l for l,h,c in normalized[:15])
    hi=max(h for l,h,c in normalized[:15])
    burst=normalized[15:20]
    revisit=normalized[20:]
    return (hi>lo and burst[-1][2]>hi and min(x[0] for x in burst)>=lo and
            min(x[2] for x in revisit)>hi and lo<min(x[0] for x in revisit)<=hi)


def verify(cache):
    result=json.loads(gzip.decompress((ROOT/"four_stream_retest_results.json.gz").read_bytes()))
    for name,block in result["blocks"].items():
        tape=defaultdict(dict)
        for response in block["feature_sources"]:
            symbol=response["symbol"]
            if symbol.removeprefix("MARK:") not in ("BTCUSD","ETHUSD"):
                continue
            raw=gzip.decompress((cache/(sha256(response["url"].encode()).hexdigest()+".gz")).read_bytes())
            assert sha256(raw).hexdigest()==response["raw_sha256"]
            rows=json.loads(raw)["result"]
            assert len(rows)==response["rows"]
            for r in rows:
                assert r["time"] not in tape[symbol]
                o,h,l,c=(r[k] for k in ("open","high","low","close"))
                if 0<l<=min(o,c)<=max(o,c)<=h and (symbol.startswith("MARK:") or (r.get("volume") or 0)>0):
                    tape[symbol][r["time"]]=(o,h,l,c)
        start=int(datetime(2026,7 if name=="july" else 11,14 if name=="july" else 25,tzinfo=timezone.utc).timestamp())
        counts,paired=Counter(),Counter()
        for minute in range(7*1440):
            if minute%60 not in (5,20,35):
                continue
            t=start+60*minute
            votes={}
            for s,series in tape.items():
                times=range(t-26*60,t-60,60)
                if all(u in series for u in times):
                    batch=[series[u] for u in times]
                    assert len(batch)==25
                    votes[s]=set(sign for sign in (-1,1) if signed_retest(batch,sign))
            if len(votes)!=4:
                counts["anchor_path_missing"]+=1
                continue
            for s in ("BTCUSD","ETHUSD"):
                if votes[s]&votes["MARK:"+s]:
                    paired[s]+=1
            if set.intersection(*votes.values()):
                raise AssertionError("Newly found shared retest requires protected repricing")
            counts["no_common_retest"]+=1
        assert counts==block["counts"] and not block["signals"] and sum(counts.values())==504
        for mode in block["variants"].values():
            for venue in mode.values():
                for arm in venue["arms"].values():
                    assert not arm["events"]
                    for path in ("standalone","account"):
                        assert arm[path]["closed"]==0 and all(x is None for x in arm[path]["totals"].values())
                for matched in venue["matched"].values():
                    assert matched["n"]==0 and matched["control_net"] is matched["candidate_net"] is None
        print(name,dict(counts),"matched single-anchor confirmations",dict(paired))
    assert result["account_orders"]==0 and result["account_pnl"] is None


if __name__=="__main__":
    import argparse
    parse=argparse.ArgumentParser()
    parse.add_argument("--cache",type=Path,default=Path("F:/Trade-research-scratch/seasonal-room/production"))
    verify(parse.parse_args().cache)
