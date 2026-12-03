"""Seal public data and input hashes for the preregistered five-coin portfolio study."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path

import jump_recovery as j
from jump_roster_capture import SYMS, job
from seasonal_room import save

ROOT=Path(__file__).resolve().parent
SPEC="2f766fb3313fb11d7d620f9bb436c12e731e703534f811d15faa709cf0932379"
BLOCKS={"june":"2026-06-02","august":"2026-08-04"}


def grid(first):
    start=j.utc(first)
    return list(range(start+2160,start+5*86400,3600))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def freeze():
    assert sha256((ROOT/"vwap_roster_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()==SPEC


def direction(t,spot):
    anchor=t-360
    rows=[spot["BTCUSD"].get(k) for k in range(anchor-7200,anchor,300)]
    trigger=spot["BTCUSD"].get(anchor)
    if trigger is None or any(r is None or min(r[3:5])<=0 for r in rows+[trigger]):return None,None
    vwap=sum(D(str(r[3])) for r in rows)/sum(D(str(r[4])) for r in rows)
    op,close=D(str(trigger[1])),D(str(trigger[2]))
    return (1 if op<vwap<close else -1 if close<vwap<op else 0),float(vwap)


def capture(label,first):
    times=grid(first);lo=j.utc(first)
    dest=ROOT/f"vwap_roster_{label}_external.json.gz"
    compact={s:[] for s in SYMS};refs=[]
    jobs=[(s[:-3],day) for s in SYMS for day in range(lo-86400,lo+5*86400,86400)]
    with ThreadPoolExecutor(6) as executor:
        for coin,rows,ref in executor.map(j.spot,jobs):
            compact[coin+"USD"].extend(r for r in rows if times[0]-7560<=r[0]<times[-1]);refs.append(ref)
    save(dest,dict(protocol=SPEC,series=compact,receipts=refs));spot={s:{r[0]:r for r in rows} for s,rows in compact.items()}
    signals=[t for t in times if direction(t,spot)[0] in (-1,1)]
    print(label,"scheduled",len(times),"crosses",len(signals),flush=True)
    wanted=defaultdict(set)
    for t in times:
        for s in SYMS:
            k=t-420;wanted[s,k//86400].add(k)
    for t in signals:
        for s in SYMS:
            for k in range(t-60,t+601,60):wanted[s,k//86400].add(k)
            for k in range(t,t+600,60):wanted["MARK:"+s,k//86400].add(k)
    for venue in j.VENDORS:
        requests=[(venue,s,"1m",stamps) for (s,day),stamps in sorted(wanted.items())]
        series=defaultdict(list);receipts=[]
        with ThreadPoolExecutor(5) as ex:
            for ref,rows in ex.map(job,requests):
                series[ref["symbol"]].extend(rows);receipts.append(ref)
        path=ROOT/f"vwap_roster_{label}_{venue}.json.gz"
        save(path,dict(protocol=SPEC,external_sha256=digest(dest),receipts=receipts,series=series))
        print(venue,label,"archive",path.stat().st_size,flush=True)


if __name__=="__main__":
    freeze()
    for label,date in BLOCKS.items():capture(label,date)
