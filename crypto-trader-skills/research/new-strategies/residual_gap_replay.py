"""Diagnose the single missing mark on the original 05:35 clock without rewriting it."""
from hashlib import sha256
import gzip
import json
import sys
import time
from urllib.request import urlopen

from abstention_verified import INPUT,ROOT,encoded,unpack
from residual_forward import BASE,STREAMS
from residual_newdays import propose,engine
from round7_replay import index

T=1796276100
NAME="MARK:BTCUSD"
URL=BASE+"/history/candles?symbol=MARK%3ABTCUSD&resolution=5m&start="+str(T-3900)+"&end="+str(T-1)
PACK=ROOT/"residual_gap_response.json.gz"
RESULT=ROOT/"residual_gap_result.json"


def original():
    data=json.loads(gzip.decompress(INPUT.read_bytes()))
    row=next(r for r in data["rows"] if r["t"]==T)
    receipt=unpack(row["decision"])
    assert receipt["status"]=="incomplete_response" and list(receipt["errors"])==[NAME]
    assert set(receipt["receipts"])==set(STREAMS)-{NAME}
    return row["decision"]["sha256"],receipt


def fetch(digest):
    requested=time.time()
    assert requested>T+30
    with urlopen(URL,timeout=10) as response:
        raw=response.read()
    receipt=dict(original_sha256=digest,requested=requested,received=time.time(),url=URL,
                 body=raw.decode(),sha256=sha256(raw).hexdigest())
    with PACK.open("xb") as out:
        out.write(gzip.compress(encoded(receipt),mtime=0))


def evaluate():
    digest,receipt=original()
    if "--capture" in sys.argv and not PACK.exists():
        fetch(digest)
    back=json.loads(gzip.decompress(PACK.read_bytes()))
    assert back["original_sha256"]==digest and T+30<back["requested"]<=back["received"]
    assert back["url"]==URL and sha256(back["body"].encode()).hexdigest()==back["sha256"]
    returned=json.loads(back["body"])
    assert returned["success"] is True
    bars=sorted(returned["result"],key=lambda b:b["time"])
    assert [b["time"] for b in bars]==list(range(T-3900,T,300))
    assert all(0<b["low"]<=min(b["open"],b["close"])<=max(b["open"],b["close"])<=b["high"] for b in bars)
    raw={s:v["bars"] for s,v in receipt["receipts"].items()}
    raw[NAME]=bars
    state,proposal=propose(index(raw),T,json.loads(engine.PRODUCTS.read_bytes())["products"])
    return dict(slot=T,original_status=receipt["status"],original_errors=receipt["errors"],original_sha256=digest,
                late_receipt_sha256=back["sha256"],seconds_after_deadline=back["received"]-T-30,
                reconstructed_state=state,reconstructed_sides=proposal[0] if proposal else None,
                timely_signal=None,orders=0)


if __name__=="__main__":
    result=evaluate()
    if "--capture" in sys.argv and not RESULT.exists():
        RESULT.write_bytes(encoded(result)+b"\n")
    assert result==json.loads(RESULT.read_bytes())
    print(result)
