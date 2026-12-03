"""Verify witness timing and the original volatility rule without using future returns."""
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
import gzip
import json
import sys

from aligned_pair_checks import COINS, provider_bounds

ROOT=Path(__file__).resolve().parent
LOCAL=Path("F:/Trade-research-scratch/vol-queue")
BASE="https://cdn-ind.testnet.deltaex.org/v2/history/candles?"
PROTO="f3a03b477f89b403231a39131221011d3a7a8061f17574078e80be8452fbe8b5"
ORIGINAL="8214eb6e7b6298c759030a0fe21ff2efcbf00dc6daa8710025d7deb938f04f12"
GRID=(1796278800,1796279700,1796281500)
Q=dict(zip(COINS,map(D,(".003",".03","3","3"))))
STATES={"missing_history","inactive_history","opposing_anchors","zero_forecast","below_cost","signal"}


def original_feature(slot,raw):
    if raw is None:return dict(state="unknown",reason="missing_decision")
    source=json.loads(raw,parse_float=D)
    if source["status"]=="in_progress":return dict(state="unknown",reason="missing_decision")
    if source["status"] not in STATES:return dict(state="unknown",reason=source["status"])
    parts=source["receipts"]
    assert set(parts)==set(COINS)|{"MARK:"+s for s in COINS}
    periods=list(range(slot-3900,slot,300))
    for s,doc in parts.items():
        assert doc["url"]==BASE+urlencode(dict(symbol=s,resolution="5m",start=slot-3900,end=slot-1))
        assert slot+1<=doc["requested"]<=doc["received"]<=source["finished"]<=slot+30
        assert len(doc["body_sha256"])==64 and all(c in "0123456789abcdef" for c in doc["body_sha256"])
        assert all(b["time"] in periods for b in doc["bars"])
    room=0;directions={}
    for s in COINS:
        rows=sorted(parts[s]["bars"],key=lambda b:b["time"])
        if [b["time"] for b in rows]!=periods:return dict(state="unknown",reason="missing_trade_bars")
        assert all(0<b["low"]<=min(b["open"],b["close"])<=max(b["open"],b["close"])<=b["high"] for b in rows)
        if min(r["volume"] for r in rows)<3:return dict(state="unknown",reason="insufficient_trade_volume")
        points=[rows[i]["open"] for i in (0,2,4,6,8,10,12)]
        gross=sum(abs(x-y) for x,y in zip(points[1:],points))
        turnover=points[0]+points[-1]+2*sum(points[1:-1])
        room+=Q[s]*(gross-D(".00089")*turnover)
        directions[s]=(points[-1]>points[-2])-(points[-1]<points[-2])
    return dict(state="selected" if room>0 else "declined",trailing_net=str(room),directions=directions)


def check_witness(slot,w):
    assert slot in GRID and w["slot"]==slot and w["protocol"]==PROTO and w["registration"]==ORIGINAL
    assert w["started"][1]<=w["observed"][1] and w["started"][0]<=w["observed"][0]
    assert w["started"][0]>=(slot+12)*10**9
    raw=w["payload"]
    if raw is not None:
        assert w["started"][0]<(slot+13)*10**9 and sha256(raw.encode()).hexdigest()==w["sha256"]
        doc=json.loads(raw,parse_float=D)
        if "finished" in doc:assert doc["finished"]<=D(w["observed"][0])/10**9
    return original_feature(slot,raw)


def source_live(slot):
    local=LOCAL/str(slot)
    reg=json.loads((local/"registered.json").read_bytes())
    assert reg["slot"]==slot and reg["protocol"]==PROTO and reg["at"][0]<(slot-35)*10**9
    w=json.loads((local/"witness.json").read_bytes())
    feature=check_witness(slot,w)
    return w,feature


def timing(slot,evidence,w):
    run=evidence["run"]
    try:high=provider_bounds(run["probes"]["entry"], run["start"],slot+30,True)[1]
    except (AssertionError,KeyError,ValueError):return False
    end=(slot+30)*1000
    read_ms=D(w["observed"][0])/10**6
    # Both processes' monotonic readings have the same Windows system timebase.
    # A wall-clock step between the witness and book recorder would invalidate the join.
    if any(abs((v[0]-run["start"][0])-(v[1]-run["start"][1]))>10**7 for v in (w["started"],w["observed"])):return False
    if w["started"][0]>=(slot+13)*10**9 or abs((w["observed"][0]-w["started"][0])-(w["observed"][1]-w["started"][1]))>10**7:return False
    upper=D(high.numerator)/D(high.denominator)
    if read_ms+upper>=end:return False
    if not w["payload"]:return False
    doc=json.loads(w["payload"],parse_float=D)
    return "finished" in doc and doc["finished"]*1000+upper<end


def read_source(slot,packed):
    choices=[ROOT/f"vol_queue_{slot}_witness.json",LOCAL/str(slot)/"witness.json"]
    w=json.loads(next(f for f in choices if f.exists()).read_bytes())
    if all(f.exists() for f in choices):
        private=json.loads(choices[-1].read_bytes())
        assert all(w[k]==v for k,v in private.items())
    return w,check_witness(slot,w),timing(slot,packed,w)


def compare_feature(saved,expected):
    assert saved["state"]==expected["state"]
    if "trailing_net" in expected:
        assert D(saved["trailing_net"])==D(expected["trailing_net"]) and saved["directions"]==expected["directions"]
    else:assert saved.get("reason")==expected.get("reason")

def queue_books(slot,e):
    from aligned_pair_checks import options,violations
    source=e["books_and_controls"]; run=e["run"]
    coins={s:[r for r in source if r.get("symbol")==s and r["kind"]=="book"] for s in COINS}
    ctrl=[r for r in source if r["kind"]=="control"]
    def snap(utc,name):
        try: limits=provider_bounds(run["probes"][name],run["start"],utc,True)
        except (AssertionError,KeyError,ValueError):return False,{}
        lo,hi=limits;prefix=[r for r in ctrl if r["received_ms"]<=utc*1000-lo]
        good=sum(r["event"]=="connection_open" for r in prefix)==1
        good &= any(r["event"]=="subscribed" and r["received_ms"]+1<utc*1000-hi and
                   any(ch["name"]=="ob_l1" and set(ch["symbols"])==set(COINS) for ch in r["channels"]) for r in prefix)
        good &= not any(r["event"] in ("connection_end","subscription_error","book_stale","book_gap") or
                        r["event"]=="invalid_market_message" and r.get("channel")=="ob_l1" for r in prefix)
        feasible={}
        for s in COINS:
            hist=[q for q in coins[s] if q["received_ms"]<=utc*1000-lo]
            feasible[s]=options(hist,utc,lo,hi)
            good &= not violations(feasible[s],utc,limits)
            good &= all(a["publish_us"]<=b["publish_us"] and a["exchange_us"]<=b["exchange_us"] for a,b in zip(hist,hist[1:]))
        return good,feasible
    for t in range(slot+30,slot+41):
        if snap(t,"entry")[0]:
            ok,a=snap(t+1,"entry");ex,b=snap(t+601,"exit")
            return t,a if ok and ex else None,b if ok and ex else None
    return None,None,None


def audit(slot):
    from quote_queue_checks import compare_money
    spec=(ROOT/"vol_queue_protocol.md").read_bytes().replace(b"\r\n",b"\n")
    assert sha256(spec).hexdigest()==PROTO
    reg=json.loads((ROOT/"vol_forward_registration.json").read_bytes())
    assert slot in reg["spec"]["clocks"] and reg["registered"]<reg["spec"]["clocks"][0]
    tfile=ROOT/f"quote_queue_{slot}.json.gz"
    if not tfile.exists():tfile=ROOT/f"vol_queue_{slot}_native.json.gz"
    raw=tfile.read_bytes();market=json.loads(gzip.decompress(raw))
    projection=ROOT/f"vol_queue_{slot}_witness.json"
    saved=json.loads((ROOT/f"vol_queue_{slot}_results.json").read_bytes())
    assert saved["protocol"]==PROTO and sha256(projection.read_bytes()).hexdigest()==saved["witness_sha256"]
    if slot not in GRID:
        assert slot==1796277900 and saved["witness_status"]=="discovery_without_pre_entry_witness"
        w=json.loads(projection.read_bytes());assert w["observed"] is None and w["role"]=="discovery"
        assert sha256(w["payload"].encode()).hexdigest()==w["sha256"]
        feature=original_feature(slot,w["payload"]);admissible=True
    else:
        w,feature,admissible=read_source(slot,market)
        assert w["role"]=="confirmation" and w["registered_at"][0]<(slot-35)*10**9
        assert ("observed_before_queue" if admissible else "missing_or_late_witness")==saved["witness_status"]
    assert saved["role"]==w["role"] and saved["source_sha256"]==w.get("sha256") and saved["queue_source_sha256"]==sha256(raw).hexdigest()
    compare_feature(saved["source"],feature)
    doc=json.loads(w["payload"]) if w["payload"] else {}
    assert doc.get("finished")==saved["source_finished"]
    signs=feature.get("directions",{})
    tag="".join("L" if signs[s]>0 else "S" for s in COINS) if admissible and feature["state"]=="selected" and signs and all(signs.values()) else None
    assert saved["direction"]==tag
    t,entry,exit_=queue_books(slot,market)
    assert saved["queue_decision"]==t and saved["orders"]==0 and saved["account_pnl"] is None
    for key,label in (("long","LLLL"),("candidate",tag),("mirror",tag.translate(str.maketrans("SL","LS")) if tag else None)):
        if entry is None or label is None:assert saved[key] is None
        else:
            sides={s:1 if d=="L" else -1 for s,d in zip(COINS,label)}
            compare_money(market["products"],saved[key],sides,entry,exit_)
    print(slot,w["role"],feature["state"],tag,"UTC decision",t,"candidate",saved["candidate"])


if __name__=="__main__":
    for arg in sys.argv[1:]:audit(int(arg))
