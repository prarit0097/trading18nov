from datetime import datetime
from pathlib import Path
from hashlib import sha256
from zipfile import ZipFile
from urllib.request import Request,urlopen
from io import BytesIO
from collections import Counter
from decimal import Decimal as D
import gzip,json

p=Path(__file__).resolve().parent
cut=lambda x:int(datetime.fromisoformat(x).timestamp())*1000
begin=cut("2025-10-10T21:13:58+00:00")
end=cut("2025-10-10T21:30:04+00:00")
url="https://quote-saver.bycsi.com/orderbook/spot/ETHBTC/2025-10-10_ETHBTC_ob200.data.zip"
with urlopen(Request(url,headers={"Accept-Encoding":"identity","User-Agent":"Mozilla/5.0"}),timeout=35) as rez:
    raw=rez.read(24_000_001)
    etag=rez.headers.get("ETag")
assert len(raw)==23_348_235
stats=Counter()
updates=Counter()
book={"b":{},"a":{}}
clock=0
last=None
window=[]
anchor=None
anchor_shelf=None
initial_meta={}
with ZipFile(BytesIO(raw)) as z:
    member=z.infolist()[0]
    assert len(z.infolist())==1
    with z.open(member) as src:
        for number,line in enumerate(src,1):
            e=json.loads(line)
            t=e["ts"]
            assert e["topic"]=="orderbook.200.ETHBTC" and e["data"]["s"]=="ETHBTC"
            assert 0<=t-e["cts"]<2000
            assert t>=clock
            clock=t
            data=e["data"]
            kind=e["type"]
            stats[kind]+=1
            if t> end: break
            if t>=begin and anchor is None:
                assert initial_meta and last
                anchor={"sequence_id":last["data"]["u"],"seq":last["data"]["seq"],"ts":last["ts"],"cts":last["cts"],"last_line_before":number-1,"bids":sorted(book["b"].items(),reverse=True)[:200],"asks":sorted(book["a"].items())[:200]}
                anchor_shelf={key:[(str(price),str(size)) for price,size in anchor.pop(key)] for key in ("bids","asks")}
            if t>=begin:
                window.append(line)
            if kind=="snapshot":
                for case in book.values(): case.clear()
                initial_meta={"line":number,"ts":t,"update_id":data["u"],"sha256":sha256(line).hexdigest()}
            elif last is not None:
                jump=data["u"] - last["data"]["u"]
                updates[jump]+=1
            else:
                raise AssertionError("Missing source snapshot")
            for side,entries in book.items():
                for px,qx in data[side]:
                    price,size=D(px),D(qx)
                    if size==0:
                        entries.pop(price,None)
                    else:
                        entries[price]=size
            last=e
assert anchor and window and json.loads(window[-1])["ts"]>=end-5000
bounded=gzip.compress(b"".join(window),mtime=0)
(p/"bybit-issuer-anchored-window.jsonl.gz").write_bytes(bounded)
report={"issuer_zip":{"url":url,"etag":etag,"bytes":len(raw),"sha256":sha256(raw).hexdigest(),
                     "member":member.filename,"member_crc32":hex(member.CRC),"member_uncompressed_bytes":member.file_size},
        "native_source_snapshot":initial_meta,"derived_prefix_anchor":{**anchor,**anchor_shelf},"prefix_state_convention":"Apply issuer 200-level absolute native deltas chronologically from opening snapshot. Retain top 200 of reconstructed prefix as of last row before fixed target window.",
        "native_updates_id_difference_counts":dict(sorted(updates.items())),"event_types":dict(stats),"source_rows_read":number,
        "target_raw_file":"bybit-issuer-anchored-window.jsonl.gz","target_raw_sha256":sha256(bounded).hexdigest(),"target_raw_rows":len(window),"target_raw_bytes":len(bounded)}
(p/"bybit-issuer-anchored-window.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
print("BYBIT",report["native_source_snapshot"],{k:v for k,v in anchor.items() if k!="bids" and k!="asks"},stats,updates.most_common(5),number,len(window),len(bounded),flush=True)
