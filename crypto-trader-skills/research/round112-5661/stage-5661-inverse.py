"""Stage the six predeclared public XBTUSDM print tapes."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen
from urllib.error import HTTPError

root=Path(sys.argv[1])
def fetch(month):
    day=f"2024-{month:02d}-01"
    url=f"https://datasets.tardis.dev/v1/kucoin-futures/trades/{day.replace('-','/')}/XBTUSDM.csv.gz"
    name=day+".csv.gz"
    target=root/name
    if not target.exists():
        with urlopen(url,timeout=25) as response:
            assert response.status==200
            data=response.read(20_000_001)
        assert len(data)<=20_000_000 and data[:2]==b"\x1f\x8b"
        target.write_bytes(data)
    data=target.read_bytes()
    return {"date_utc":day,"url":url,"file":name,"bytes":len(data),"sha256":sha256(data).hexdigest()}
with ThreadPoolExecutor(5) as workers:
    receipts=list(workers.map(fetch,range(2,8)))
out={"protocol_sha256":sha256((root/"protocol.md").read_bytes()).hexdigest(),"tapes":receipts}
(root/"archive-receipts.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8",newline="\n")
print([(r["date_utc"],r.get("bytes", r.get("status"))) for r in receipts])
