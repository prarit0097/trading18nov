from pathlib import Path
from heapq import merge
from hashlib import file_digest
import csv
import gzip
import json

root=Path(__file__).resolve().parent
input_paths=[root.parent.parent/"642"/"BTC-USD-190802-books.gz",root.parent/"quarter-books.gz"]
contract=["BTC-USD-190802","BTC-USD-190927"]
end=1564639200000000
count=[0,0]
bad=[0,0]

def available(i,path):
    with gzip.open(path,"rt",newline="") as source:
        last=0
        for row in csv.DictReader(source):
            assert row["exchange"]=="okex-futures" and row["symbol"]==contract[i]
            receive, market=int(row["local_timestamp"]),int(row["timestamp"])
            if receive>end:
                break
            assert receive>=last
            last=receive
            values=[row[f"{side}[{n}].{field}"] for n in range(5)
                    for side in ("bids","asks") for field in ("price","amount")]
            try:
                prices=list(map(float, values))
            except ValueError:
                bad[i]+=1
                continue
            if not all(x>0 for x in prices) or not prices[0]<prices[2]:
                bad[i]+=1
                continue
            assert prices[0::4]==sorted(prices[0::4],reverse=True) and prices[2::4]==sorted(prices[2::4])
            count[i]+=1
            yield (receive,i,market,*values)

out=root/"frames5.tsv"
with out.open("w",encoding="ascii",newline="") as handle:
    for item in merge(*(available(i,p) for i,p in enumerate(input_paths)),key=lambda e:e[0]):
        handle.write(" ".join(map(str,item))+"\n")
with out.open("rb") as handle:
    digest=file_digest(handle,"sha256").hexdigest()
info={"rows":count,"incomplete_or_invalid":bad,"end_receive_us":end,"frames5_sha256":digest}
(root/"frames5.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf8")
print(info)
