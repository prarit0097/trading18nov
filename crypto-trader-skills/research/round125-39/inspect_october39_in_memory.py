import datetime as dt
import hashlib
import io
import json
import sys
from pathlib import Path

root, decoder=map(Path,sys.argv[1:3])
sys.path[:0]=[str(decoder),str(root/"readers")]
import duckdb
import fsspec
import requests
import zstandard

def sha(b):return hashlib.sha256(b).hexdigest()
def utc(t):
    s,n=divmod(t,10**9)
    return dt.datetime.fromtimestamp(s,dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")+f".{n:09d}Z"
main=json.loads((root/"october-object-receipts.json").read_bytes())
early=json.loads((root/"october-previous-object-receipts.json").read_bytes())
fs=fsspec.filesystem("memory")
c=duckdb.connect()
c.register_filesystem(fs)
c.execute("SET threads=1")
f="memory://venue.parquet"
reuse="--reuse-previous" in sys.argv[3:]
cached = json.loads((root/"october-anchor-receipts.json").read_bytes()) if reuse else []
rows=[]
for x in main[:2]+([] if reuse else early):
    if x["hour"]==21:
        path=root/f"oct21_{x['symbol']}.zst"
        z=path.read_bytes()
    else:
        with requests.get(x["public_url"],stream=True,timeout=(8,19)) as q:
            q.raise_for_status()
            z=q.raw.read(x["wire_bytes"]+1,decode_content=False)
    assert len(z)==x["wire_bytes"] and z.startswith(bytes.fromhex("28b52ffd"))
    nt=0
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(z)) as src,fs.open(f,"wb") as dest:
        while buf:=src.read(1048576):
            nt+=len(buf)
            assert nt<=180_000_000
            dest.write(buf)
    digest=sha(z)
    del z
    try:
        groups=c.execute("SELECT event_type,COUNT(*),MIN(received_time),MAX(received_time),MIN(first_update_id),MAX(final_update_id) FROM read_parquet(?) GROUP BY 1 ORDER BY 1",[f]).fetchall()
        small=[]
        for kind,n,lo,hi,u0,u1 in groups:
            small.append({"type":kind,"rows":n,"first_receipt":utc(lo),"last_receipt":utc(hi),"first_update_id_min":u0,"last_update_id_max":u1})
        part={**x,"compressed_sha256":digest,"decoded_in_memory_bytes":nt,"events":small,"genuine_anchor_available":any(i[0]=="snapshot" for i in groups)}
        if x["hour"]==21:
            sql="""WITH p AS (
                    SELECT received_time,first_update_id,final_update_id,MIN(file_row_number) AS pos
                    FROM read_parquet(?,file_row_number=true)
                    WHERE event_type='update' AND received_time BETWEEN 1760130780000000000 AND 1760131800000000000
                    GROUP BY 1,2,3
                  ), m AS (
                    SELECT *, lag(final_update_id) OVER(ORDER BY pos) AS previous_final
                    FROM p
                  )
                  SELECT COUNT(*), COUNT(*) FILTER(WHERE first_update_id>previous_final+1),
                         MIN(received_time) FILTER(WHERE first_update_id>previous_final+1)
                  FROM m WHERE received_time>=1760130840000000000"""
            n,g,fg=c.execute(sql,[f]).fetchone()
            gaps=c.execute(sql.split("SELECT COUNT(*)")[0]+"SELECT received_time,previous_final,first_update_id,final_update_id FROM m WHERE received_time>=1760130840000000000 AND first_update_id>previous_final+1 ORDER BY received_time",[f]).fetchall()
            assert len(gaps)==g
            part["target_segment_continuity"]={"update_messages":n,"forward_id_gaps":g,"first_gap_receipt_utc":utc(fg) if fg else None,"gaps":[{"receipt_utc":utc(t),"previous_final":last,"next_first":first,"next_final":end} for t,last,first,end in gaps]}
        rows.append(part)
        print(x["hour"],x["symbol"],small,part.get("target_segment_continuity"),flush=True)
    finally:
        fs.rm(f)
rows.extend(x for x in cached if x["hour"]==20)
path=root/"october-anchor-receipts.json"
path.write_text(json.dumps(rows,indent=2)+"\n")
