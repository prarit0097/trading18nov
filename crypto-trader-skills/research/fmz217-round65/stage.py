from pathlib import Path
from html import unescape
from hashlib import file_digest, sha256
from heapq import merge
import csv
import difflib
import gzip
import json
import re

root=Path(__file__).resolve().parent
markdown=(root/"217.md").read_text(encoding="utf8")
fence=chr(96)*3
source=markdown.split(fence+" cpp\n")[1].split("\n"+fence)[0]

def norm(value):
    return "\n".join(row.rstrip() for row in value.splitlines() if row.strip())

source_receipt={}
for archive in sorted(root.glob("20*.html")):
    page=archive.read_text(encoding="utf8")
    preserved,=[unescape(raw) for raw in re.findall(r"(?s)<pre[^>]*>(.*?)</pre>",page)
                if "futures/depth5:" in raw and "void main()" in raw]
    diff=list(difflib.unified_diff(norm(source).splitlines(),norm(preserved).splitlines()))
    source_receipt[archive.stem]={"source_sha256":sha256(norm(preserved).encode()).hexdigest(),"diff":diff,
                                  "archive":f"https://web.archive.org/web/{archive.stem}id_/https://www.fmz.com/strategy/163447"}
assert all(not source_receipt[stamp]["diff"] for stamp in ("20200926012959","20210118161901"))
original_hedge=source[source.index("enum State {"):source.index("inline unsigned char toHex")]
(root/"hedge.inc").write_text(original_hedge,encoding="utf8")
paths=[root.parent/"642"/"BTC-USD-190802-books.gz",root/"quarter-books.gz"]

def load(path,symbol):
    with gzip.open(path,"rt",newline="") as fh:
        for row in csv.DictReader(fh):
            assert row["exchange"]=="okex-futures" and row["symbol"]==symbol
            yield (int(row["local_timestamp"]),int(row["timestamp"]),row["bids[0].price"],row["bids[0].amount"],
                   row["asks[0].price"],row["asks[0].amount"])

archives={}
for path in paths + [root.parent/"642"/"BTC-USD-190802-trades.gz",root/"quarter-trades.gz"]:
    with path.open("rb") as f:
        archives[path.name]={"sha256":file_digest(f,"sha256").hexdigest(),"bytes":path.stat().st_size}
with (root/"frames.tsv").open("w", encoding="ascii",newline="") as out:
    counts=[0,0]
    starts=[None,None]
    ends=[None,None]
    events=( ((received,index,stamp,bid,bsize,ask,asize) for received,stamp,bid,bsize,ask,asize in load(path,symbol))
             for index,(path,symbol) in enumerate(zip(paths,("BTC-USD-190802","BTC-USD-190927"))) )
    def stream(index,path,symbol):
        for received, stamp, bid, bsize, ask, asize in load(path,symbol):
            yield received,index,stamp,bid,bsize,ask,asize
    for e in merge(stream(0,paths[0],"BTC-USD-190802"),stream(1,paths[1],"BTC-USD-190927"),key=lambda x:x[0]):
        receive,leg,stamp,bid,bsize,ask,asize=e
        assert not ends[leg] or receive>=ends[leg]
        counts[leg]+=1
        starts[leg]=starts[leg] or receive
        ends[leg]=receive
        if bid and ask and bsize and asize:
            out.write(" ".join(map(str,e))+"\n")
receipt={"source_archive_comparisons":source_receipt,
         "hedge_extract_sha256":sha256(original_hedge.encode()).hexdigest(),
         "archives":archives,
         "observation_counts":counts,
         "first_local_receive":starts,
         "last_local_receive":ends,
         "capture_symbols":["BTC-USD-190802","BTC-USD-190927"]}
(root/"provenance.json").write_text(json.dumps(receipt,indent=2,ensure_ascii=True)+"\n",encoding="utf8")
print(counts)
