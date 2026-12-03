"""Reconcile portable minute masks, per-day clocks and optionally all sealed raw replies."""
from base64 import b64decode
from collections import Counter,defaultdict
from datetime import datetime,timezone
from decimal import Decimal
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent


def minute_numbers(encoded):
    buf=b64decode(encoded,validate=True)
    assert len(buf)==180
    return {idx for idx in range(1440) if buf[idx//8] & 2**(idx%8)}


def main():
    packed=(HERE/"holdout_calendar_coverage.json.gz").read_bytes()
    summary=json.loads((HERE/"holdout_calendar_results.json").read_bytes())
    assert sha256(packed).hexdigest()==summary["evidence_sha256"]
    receipt=json.loads(gzip.decompress(packed))
    assert receipt["protocol"]==summary["protocol_sha256"]
    sets=defaultdict(lambda:defaultdict(dict))
    totals=Counter()
    raw_root=Path("F:/Trade-research-scratch/holdout-calendar-2025") if "--raw" in sys.argv else None
    for rec in receipt["records"]:
        venue,s,kind,t=[rec[k] for k in ("venue","s","kind","start")]
        assert rec["status"]=="ok"
        stamp=datetime.fromtimestamp(t,timezone.utc).date().isoformat()
        month=stamp[:7]+"-01"
        dates=minute_numbers(rec["valid_mask"])
        assert len(dates)==rec["valid_minutes"]
        active=minute_numbers(rec["active3_mask"]) if kind=="trade" else dates
        if kind=="trade":
            assert len(active)==rec["active3_minutes"] and active<=dates
            totals[month,venue,s,"trade_active3"]+=len(active)
        totals[month,venue,s,kind]+=len(dates)
        if raw_root:
            raw=gzip.decompress((raw_root/f"{venue}_{kind}_{s}_{t}.gz").read_bytes())
            assert sha256(raw).hexdigest()==rec["raw_sha256"]
            minute_rows=json.loads(raw,parse_float=Decimal)["result"]
            assert len(minute_rows)==len(dates)==rec["source_rows"]
            assert len(minute_rows) in (0,1440)
            independent=set()
            check_active=set()
            for r in minute_rows:
                ts=r["time"]
                assert ts%60==0 and t<=ts<t+86400
                i=(ts-t)//60
                assert i not in independent
                independent.add(i)
                o,h,l,c=[Decimal(str(r[k])) for k in ("open","high","low","close")]
                assert 0<l<=o<=h and l<=c<=h
                if kind=="mark" or Decimal(str(r["volume"]))>=3:
                    check_active.add(i)
            assert dates==independent and active==check_active
        base=t//60
        sets[month][venue].setdefault((s,kind),set()).update(base+i for i in active)
    assert len(receipt["records"])==480
    for month,v in summary["blocks"].items():
        start=int(datetime.fromisoformat(month).replace(tzinfo=timezone.utc).timestamp())//60
        sets[month]["both"]={k:sets[month]["demo"][k]&vals for k,vals in sets[month]["production"].items()}
        for venue,series in sets[month].items():
            endpoint=set.intersection(*(v for (s,k),v in series.items() if k=="trade"))
            both=set.intersection(*series.values())
            counts=Counter()
            for i,day in enumerate(v["daily"]):
                utc=start+i*1440
                c=Counter()
                for j in range(1440):
                    if j%60 not in (5,20,35):
                        continue
                    minute=utc+j
                    c["endpoint"]+=int({minute,minute+10}<=endpoint)
                    c["all_11"]+=int(set(range(minute,minute+11))<=both)
                    c["warmup_65_plus_all_11"]+=int(minute-65>=start and set(range(minute-65,minute+11))<=both)
                assert dict(c)==day[venue]
                counts.update(c)
            assert dict(counts)==v["portfolio"][venue]
        for name,data in v["symbol_coverage"].items():
            venue,s=name.split("_")
            for field in ("trade","trade_active3","mark"):
                assert totals[month,venue,s,field]==data[field]
    print("Reconciled 480 sealed responses, 30 daily checks and both venues' matching clocks; raw rechecked:",bool(raw_root))


if __name__=="__main__":
    main()
