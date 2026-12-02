from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json,sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request,urlopen
import gzip

root=Path(sys.argv[1])
config=[]
for d in ("quotes","book_snapshot_5","book_snapshot_25"):
    config.append((d,"https://datasets.tardis.dev/v1/binance-futures/"+d+"/2023/10/01/BTCUSDT.csv.gz",200_000_000 if d=="quotes" else 250_000_000))
channels=[{"channel":x,"symbols":["btcusdt"]} for x in ("bookTicker","depthSnapshot","depth")]
for offset in (1334,1335,1336):
    search=urlencode({"from":"2023-10-01","offset":offset,"filters":json.dumps(channels,separators=(",",":"))})
    config.append((f"native-{offset}","https://api.tardis.dev/v1/data-feeds/binance-futures?"+search,6_000_000))
def acquire(entry):
    label,url,cap=entry
    row={"label":label,"url":url}
    try:
        with urlopen(Request(url,headers={"Accept-Encoding":"gzip"}),timeout=19) as response:
            row["http_status"]=response.status
            row["content_length"]=int(response.headers.get("Content-Length") or 0)
            # Use one bounded normalized feed and direct native files. Probe other data types without retaining large downloads.
            if label.startswith("book_snapshot"):
                row["body_prefix_hex"]=response.read(12).hex()
                return row
            path=root/(label+".gz")
            with path.open("wb") as output:
                while block:=response.read(1048576):
                    output.write(block)
                    assert output.tell()<=cap
            row["size"]=path.stat().st_size
            row["sha256"]=sha256(path.read_bytes()).hexdigest()
            with gzip.open(path,"rb") as stream:
                row["first_line_prefix"]=stream.readline()[:360].decode(errors="replace")
    except HTTPError as e:
        row["http_status"]=e.code
    except (URLError, TimeoutError) as e:
        row["error"]=type(e).__name__
    return row
with ThreadPoolExecutor(max_workers=6) as pool:
    out=list(pool.map(acquire,config))
(root/"october1-alternate-book-receipts.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8",newline="\n")
print([(x["label"],x.get("http_status"),x.get("size"),x.get("content_length"),x.get("first_line_prefix","")[:70]) for x in out])
