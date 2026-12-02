from collections import deque
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile
import csv,io,json,sys
d=Path(sys.argv[1])
start=1782864000000
end=start+720000
file=d/"issuer-trades.zip"
declared=json.loads((d/"capture-receipts.json").read_bytes())
assert sha256(file.read_bytes()).hexdigest()==declared["trades"]["sha256"]
window=[]
warmup=deque(maxlen=500)
seen=0
with ZipFile(file) as z,z.open(z.namelist()[0]) as f:
    for row in csv.DictReader(io.TextIOWrapper(f,encoding="utf-8-sig")):
        assert row["instrument_name"]=="BTC-USDT"
        t=int(row["created_time"])
        if t<=end:
            trade_id=int(row["trade_id"])
            assert 0<trade_id<2**53
            assert row["side"] in ("buy","sell") and row["source"] in ("0","1")
            assert float(row["price"])>0 and float(row["size"])>0
            target=warmup if t<start-250 else window
            target.append((t,trade_id,row["price"],row["size"],row["side"],row["source"]))
        seen+=1
assert len(warmup)==500
chosen=sorted([*warmup,*window],key=lambda t:t[:2])
assert len(chosen) and chosen[0][0]<start and chosen[-1][0]>=end-1500
assert all(b[0]>=a[0] and b[1]>a[1] for a,b in zip(chosen,chosen[1:]))
m=dict(full_venue_rows=seen,selected_rows=len(chosen),warmup_rows=len(warmup),
       missed_trade_ids=sum(max(0,b[1]-1-a[1]) for a,b in zip(chosen,chosen[1:])),
       first=chosen[0],last=chosen[-1])
p=d/"selected-trades.json"
raw=(json.dumps(chosen,separators=(",",":"))+"\n").encode()
p.write_bytes(raw)
m["trade_input_sha256"]=sha256(raw).hexdigest()
(d/"trade-validation.json").write_text(json.dumps(m,indent=2)+"\n",encoding="utf-8")
print(m)
