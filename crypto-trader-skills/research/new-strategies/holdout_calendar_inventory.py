"""Inventory dates from existing research packs; price levels and outcomes are never scored."""
from datetime import datetime,timedelta,timezone
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import parse_qs,urlparse

ROOT=Path(__file__).resolve().parent
OUT=ROOT/"holdout_calendar_inventory.json"
ISO=re.compile(r"^20[1-3]\d-[01]\d-[0-3]\d(?:$|T|\s)")
SELECTED={f"2025-{month:02}-{i:02}" for month in (9,11) for i in range(1,16)}
LOW=1546300800
HIGH=1830297600
TIMES={"t","time","timestamp","slot","start","end","decision","first","entry_time","exit_time","seen_at","received_at"}


def timestamp(x):
    if type(x) not in (int,float) or x<=0:
        return None
    while x>=10**12:
        x/=1000
    if LOW<=x<HIGH:
        return datetime.fromtimestamp(x,timezone.utc).date().isoformat()
    return None


def inventory(file):
    dates=set()
    referenced=set()
    request_overlap=set()
    def visit(x):
        if isinstance(x,dict):
            if "time" in x and any(k in x for k in ("open","close")):
                d=timestamp(x["time"])
                if d:
                    dates.add(d)
                return
            for k,v in x.items():
                if k.isdigit():
                    d=timestamp(int(k))
                    if d:
                        dates.add(d)
                if k in TIMES:
                    d=timestamp(v)
                    if d:
                        dates.add(d)
                if k=="url" and isinstance(v,str):
                    args=parse_qs(urlparse(v).query)
                    try:
                        lo,hi=[timestamp(int(args[n][0])) for n in ("start","end")]
                        if lo and hi:
                            request_overlap.update(day for day in SELECTED if lo<=day<=hi)
                    except (KeyError,TypeError,ValueError):
                        pass
                elif k=="raw" and isinstance(v,str) and v.lstrip().startswith("{"):
                    visit(json.loads(v))
                elif isinstance(v,(str,list,dict)):
                    visit(v)
        elif isinstance(x,list):
            if x and (d:=timestamp(x[0])):
                dates.add(d)
                if len(x)>1 and all(type(n) in (int,float) and timestamp(n) is not None for n in x):
                    dates.update(timestamp(n) for n in x)
                elif len(x)>1 and isinstance(x[1],(list,dict)):
                    for value in x[1:]:
                        visit(value)
            else:
                for v in x:
                    if isinstance(v,(str,list,dict)):
                        visit(v)
        elif isinstance(x,str) and ISO.match(x):
            referenced.add(x[:10])
    buf=file.read_bytes()
    if file.suffix==".gz":
        visit(json.loads(gzip.decompress(buf)))
    else:
        visit(json.loads(buf))
    return dict(source=file.name,sha256=sha256(buf).hexdigest(),timestamp_days=len(dates),
        first=min(dates) if dates else None,last=max(dates) if dates else None,
        target_timestamp_days=sorted(dates&SELECTED),target_explicit_dates=sorted(referenced&SELECTED),
        target_request_dates=sorted(request_overlap))


def main():
    import sys
    write="--write" in sys.argv
    if write:
        files=[p for p in ROOT.iterdir() if p.is_file() and not p.name.startswith("holdout_calendar")
               and "results" not in p.name and (p.name.endswith(".json.gz") or any(x in p.name for x in (
                   "registration.json","enrollment.json","manifest.json","endpoint_checks.json")))]
    else:
        files=[ROOT/r["source"] for r in json.loads(OUT.read_bytes())["files"]]
    rows=[inventory(p) for p in sorted(files)]
    old=ROOT/"residual_replication_enrollment.json"
    dates=json.loads(old.read_bytes())["frozen"]["eligible"]["nov_2025"]
    old_raw=Path("F:/Trade-research-scratch/residual_replication_capture.json.gz")
    prior=json.loads((ROOT/"residual_replication_results.json").read_bytes())
    header=json.loads((ROOT/"residual_replication_endpoint_checks.json").read_bytes())
    evidence=next(r for r in header if r["date"]=="2025-11-15")
    info=dict(enrolled_november_selected_dates=len(SELECTED.intersection(dates)),five_minute_response_rows_nov15=evidence["returned_rows"],
        full_raw_sha256=prior["capture_sha256"])
    if old_raw.exists():
        buf=old_raw.read_bytes()
        assert sha256(buf).hexdigest()==info["full_raw_sha256"]
        assert sum(len(v) for v in json.loads(gzip.decompress(buf))["nov_2025"].values())==0
    result=dict(files=rows,prior_testnet_november=info)
    if write:
        OUT.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    assert result==json.loads(OUT.read_bytes())
    print(len(rows),"prior files; overlap",[(r["source"],len(r["target_timestamp_days"]),len(r["target_explicit_dates"]),len(r["target_request_dates"])) for r in rows if any(r[k] for k in ("target_timestamp_days","target_explicit_dates","target_request_dates"))])


if __name__=="__main__":
    main()
