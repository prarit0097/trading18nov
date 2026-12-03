"""Independently reconstruct every selected and missing second against the sealed market feed."""
from decimal import Decimal as D
from functools import lru_cache
import gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

from aligned_pair_checks import COINS, options, provider_bounds, violations
from quote_queue_checks import compare_money

ROOT=Path(__file__).resolve().parent


def verify(slot):
    source="aligned_pair_evidence.json.gz" if slot==1796276100 else f"quote_queue_{slot}.json.gz"
    raw=(ROOT/source).read_bytes()
    data=json.loads(gzip.decompress(raw))
    result=json.loads((ROOT/f"quote_opportunity_{slot}_results.json").read_bytes())
    assert result["source"]==sha256(raw).hexdigest()
    assert result["protocol"]==sha256((ROOT/"quote_opportunity_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    assert result["orders"]==0 and result["actual_net"] is None
    rows=data["books_and_controls"]
    books={s:[r for r in rows if r["kind"]=="book" and r["symbol"]==s] for s in COINS}
    controls=[r for r in rows if r["kind"]=="control"]
    run=data["run"]
    probes=run.get("probes") or {k:v["before"] for k,v in run["phases"].items()}

    @lru_cache(None)
    def classify(t,kind):
        try:
            lo,hi=provider_bounds(probes[kind],run["start"],t,True)
        except (ValueError,KeyError,AssertionError):
            return False,{}
        cutoff=t*1000
        meta=data["recorder"]
        if not meta["start_ms"]+hi < cutoff < meta["nominal_end_ms"]+lo:
            return False,{}
        seen=[r for r in controls if r["received_ms"]<=cutoff-lo]
        allowed=sum(r["event"]=="connection_open" for r in seen)==1
        allowed &= any(r["event"]=="subscribed" and r["received_ms"]+1<cutoff-hi and
                       any(c["name"]=="ob_l1" and set(c["symbols"])==set(COINS) for c in r["channels"]) for r in seen)
        allowed &= not any(r["event"] in ("book_stale","book_gap","connection_end","subscription_error") or
                           r["event"]=="invalid_market_message" and r.get("channel")=="ob_l1" for r in seen)
        feasible={}
        for s in COINS:
            prefix=[b for b in books[s] if b["received_ms"]<=cutoff-lo]
            feasible[s]=options(prefix,t,lo,hi)
            allowed &= not violations(feasible[s],t,(lo,hi))
            allowed &= all(a["exchange_us"]<=b["exchange_us"] and a["publish_us"]<=b["publish_us"] for a,b in zip(prefix,prefix[1:]))
        return allowed,feasible

    assert [row["t"] for row in result["table"]]==list(range(slot+26,slot+42))
    for row in result["table"]:
        t=row["t"]
        ok,at=classify(t,"entry")
        prior_ok,before=classify(t-2,"entry")
        entry_ok,entry=classify(t+1,"entry")
        exit_ok,exit_=classify(t+601,"exit")
        assert [row[k] for k in ("decision","entry","exit")]==[ok,entry_ok,exit_ok]
        sides={}
        if ok and prior_ok:
            for s in COINS:
                differences={D(b["bid_contracts"])-D(b["ask_contracts"]) for b in at[s]+before[s]}
                if min(differences)>0 or max(differences)<0:
                    sides[s]=1 if min(differences)>0 else -1
        assert row["direction"]==(sides if len(sides)==4 else None)
        expected="decision_missing" if not ok else "attempt_missing" if not entry_ok else "exit_missing" if not exit_ok else None
        if expected:
            assert row["status"]==expected and "oracle" not in row
            continue
        valid=[]
        for ds in product((1,-1),repeat=4):
            tag="".join("L" if d==1 else "S" for d in ds)
            arm=row["directions"][tag]
            compare_money(data["products"],arm,dict(zip(COINS,ds)),entry,exit_)
            if arm["status"]=="priced_public_endpoint":
                valid.append(arm)
        assert row["risk_pass"]==len(valid)
        assert row["status"]==("priced" if valid else "all_directions_vetoed")
        if valid:
            for kind in ("net","stress_net"):
                assert list(map(D,row["oracle"][kind]))==[max(D(a[kind][i]) for a in valid) for i in (0,1)]
        else:
            assert row["oracle"] is None
    print(slot,"checked 16 clock paths against UTC bounds and every applicable directional outcome")


if __name__=="__main__":
    for arg in sys.argv[1:]:
        verify(int(arg))
