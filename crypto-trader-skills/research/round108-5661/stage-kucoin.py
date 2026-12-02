from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from urllib.request import urlopen

root=Path(sys.argv[1])
def fetch(month):
    day=f"2024-{month:02d}-01"
    url=f"https://datasets.tardis.dev/v1/kucoin-futures/trades/{day.replace('-','/')}/XBTUSDTM.csv.gz"
    name=day+".csv.gz"
    target=root/name
    if not target.exists():
        with urlopen(url,timeout=25) as response:
            assert response.status==200
            data=response.read(18_000_001)
        assert len(data)<=18_000_000 and data[:2]==b"\x1f\x8b"
        target.write_bytes(data)
    payload=target.read_bytes()
    assert payload[:2]==b"\x1f\x8b"
    return {"date_utc":day,"url":url,"file":name,"bytes":len(payload),"sha256":sha256(payload).hexdigest()}
with ThreadPoolExecutor(3) as pool:
    receipts=list(pool.map(fetch,range(4,7)))
report={"protocol_sha256":sha256((root/"protocol.md").read_bytes()).hexdigest(),"tapes":receipts}
(root/"archive-receipts.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
print([(t["date_utc"],t["bytes"]) for t in receipts])
