from collections import Counter
from decimal import Decimal as D
import gzip,hashlib,json,sys
from pathlib import Path
from zipfile import ZipFile

root=Path(sys.argv[1])
native=sorted(root.glob("native-*.gz"))
receipts=json.loads((root/"october1-alternate-book-receipts.json").read_bytes())
main=root/"date-close-quote-evidence.json"
entry=json.loads(main.read_bytes())["windows"][1]["entry"]
cut=entry["cutoff"]
counts=Counter()
bbo=[]
for receipt in receipts:
    if not receipt.get("sha256"):continue
    p=root/(receipt["label"]+".gz")
    with p.open("rb") as f: assert hashlib.file_digest(f,"sha256").hexdigest()==receipt["sha256"]
for path in native:
    with gzip.open(path,"rb") as f:
        for line in f:
            if not line.strip():continue
            stamp,raw=line.split(b" ",1)
            msg=json.loads(raw)
            data=msg.get("data",msg)
            kind=data.get("e") or msg.get("stream","unknown")
            counts[kind]+=1
            if kind!="bookTicker" or data.get("s")!="BTCUSDT":continue
            if data.get("E") is None or data.get("T") is None:continue
            bbo.append({"source_file":path.name,"collector":stamp.decode("ascii"),"exchange_event_ms":data["E"],
                        "transaction_ms":data["T"],"update_id":data["u"],"ask":str(data["a"]),"ask_size":str(data["A"]),
                        "bid":str(data["b"]),"bid_size":str(data["B"])})
past=[q for q in bbo if max(q["exchange_event_ms"],q["transaction_ms"])<=cut]
future=[q for q in bbo if max(q["exchange_event_ms"],q["transaction_ms"])>cut]
last=max(past,key=lambda q:q["update_id"]) if past else None
next_=min(future,key=lambda q:q["update_id"]) if future else None
top=[]
if last is not None:
    path=root/"BTCUSDT-aggTrades-2023-10-01.zip"
    with path.open("rb") as stream:
        assert hashlib.file_digest(stream,"sha256").hexdigest()==path.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    quote_time=max(last["exchange_event_ms"],last["transaction_ms"])
    with ZipFile(path) as z,z.open(z.namelist()[0]) as rows:
        assert rows.readline().startswith(b"agg_trade_id,")
        for raw in rows:
            row=raw.strip().split(b",")
            t=int(row[5])
            if t<quote_time:continue
            if t>cut:break
            if row[6]==b"false":
                top.append({"time_ms":t,"id":int(row[0]),"price":row[1].decode(),"qty":row[2].decode()})
report={"id":2954,"cutoff":cut,"packet_counts":dict(counts),"last_native_book_ticker":last,
        "first_following_native_book_ticker":next_,
        "buy_aggression_after_last_quote":len(top),
        "prints_higher_than_last_ask":sum(D(t["price"])>D(last["ask"]) for t in top) if last else None,
        "same_price_buy_volume":str(sum((D(t["qty"]) for t in top if D(t["price"])==D(last["ask"])),D(0))) if last else None,
        "primary_quote_summary_sha256":hashlib.sha256(main.read_bytes()).hexdigest(),
        "input_receipts_sha256":hashlib.sha256((root/"october1-alternate-book-receipts.json").read_bytes()).hexdigest()}
(root/"october1-independent-quote-boundary.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
print(report)
