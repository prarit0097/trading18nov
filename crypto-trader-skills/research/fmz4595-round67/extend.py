from pathlib import Path
from datetime import datetime,timezone
from zipfile import ZipFile
from hashlib import sha256
import gzip,json,csv,io,sys

root=Path(__file__).resolve().parent
prior=root.parent.parent/"round63"/"eth4910"
sys.path.insert(0,str(prior))
import stage4910 as reader
reader.ROOT=root
def epoch(day,hour=0,minute=0):
    return int(datetime(2026,9,day,hour,minute,tzinfo=timezone.utc).timestamp()*1000)
data=json.loads(gzip.decompress((root/"input4595.json.gz").read_bytes()))
begin=data["end"]
end=epoch(15,15,45)
depth=[]
cert={}
for day in ("11","12","13","14","15"):
    low=max(begin,epoch(int(day)))
    high=min(end,epoch(int(day)+1))
    top=8 if day=="15" else 1
    events,info=reader.book_archive(day,low,high,top)
    assert all(row[1] and row[2] for row in events)
    print(day, low, high, events[0][0], events[-1][0], len(events), flush=True)
    assert events[0][0]-low<30_000 and high-events[-1][0]<30_000
    info.update({"depth_levels":top,"window_from":low,"window_until":high})
    cert[day]=info
    depth+=events
assert begin<=depth[0][0]<end and depth[-1][0]<end
assert all(b[0]>=a[0] for a,b in zip(depth,depth[1:]))
tradepath=prior/"sep-trades.zip"
old_end=data["end"]
new=[]
with ZipFile(tradepath) as archive:
    name,=archive.namelist()
    with io.TextIOWrapper(archive.open(name),encoding="utf-8-sig") as stream:
        for row in csv.DictReader(stream):
            if row["instrument_name"]!=data["contract"]:continue
            t=int(row["created_time"])
            if not old_end<=t<end:continue
            assert row["source"]=="0" and row["side"] in ("buy","sell")
            new.append([t,int(row["trade_id"]),int(row["side"]=="buy"),reader.integer(row["price"],100),reader.integer(row["size"],1)])
new.sort()
assert len(new)>100 and len({a[1] for a in new})==len(new)
groups={}
for item in new:
    t,p,s=item[0]//60_000*60_000,item[3],item[4]
    x=groups.setdefault(t,[p,p,p,p,0])
    x[1]=max(x[1],p);x[2]=min(x[2],p);x[3]=p;x[4]+=s
check=0
for t,row in data["minutes"]:
    if not old_end<=t<end:continue
    if t in groups:assert row==groups[t],(t,row,groups[t])
    else:assert row[4]==0
    check+=1
maxgap=max(b[0]-a[0] for a,b in zip(depth,depth[1:]))
ref={"extension_from_ms":begin,"extension_to_ms":end,"books":cert,"new_depth_events":len(depth),
     "new_trades":len(new),"max_changed_book_event_interval_ms":maxgap,"official_minutes_matching_trades":check}
data["provenance"]["continuous_extension"]=ref
data["end"]=end
data["books"]+=depth
data["trades"]+=new
out=root/"input4595-extended.json.gz"
with gzip.GzipFile(out,"wb",mtime=0) as output:
    output.write(json.dumps(data,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode())
(root/"extension-receipt.json").write_text(json.dumps(ref,indent=2)+"\n",encoding="utf8")
print(len(depth),len(new),check,maxgap)
