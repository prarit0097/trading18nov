"""Build an exact publisher/real-market replay input for the one-shot command."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC,datetime,timedelta
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from math import gcd
import csv
import gzip
import json
from download4352 import ROOT,FEEDS,DAY,digest

OPEN=datetime.fromisoformat(DAY).replace(tzinfo=UTC)
CUT=int((OPEN+timedelta(seconds=60)).timestamp())*1000000
COINS=100000000
EXPECTED={"SYMBOL1":"TON_USDT.swap","SYMBOL2":"DOT_USDT.swap","VALUE":20,"DIRECTION":0}

def publisher(id):
    code=ROOT/f"{id}.md"
    md=code.read_bytes()
    html=(ROOT/f"author{id}.html").read_bytes()
    strategy = md.decode().split("\x60\x60\x60 javascript\n",1)[1].split("\n\x60\x60\x60",1)[0]
    raw,_=json.JSONDecoder().raw_decode(html.decode().split(".streamController.enqueue(",1)[1])
    payload=json.loads(raw)
    assert strategy in payload
    kind='[["SYMBOL1",' if id==4352 else '[["Interval",'
    params=json.loads(next(x for x in payload if isinstance(x,str) and x.startswith(kind)))
    values={r[0]:r[4]["default"] if len(r)>4 else r[3] for r in params}
    return strategy,values,{"document_sha256":sha256(md).hexdigest(),"source_sha256":sha256(strategy.encode()).hexdigest(),"html_sha256":sha256(html).hexdigest()}


def sampled(kind, market, reference):
    file=ROOT/reference["file"]
    assert digest(file)==reference["sha256"]
    current,future=None,None
    lot=0
    count=0
    with gzip.open(file,"rt",encoding="ascii",newline="") as text:
        for fill in csv.DictReader(text):
            assert (fill["exchange"],fill["symbol"]) == ("okex-swap",market)
            capture=int(fill["local_timestamp"])
            if capture<=CUT:
                current=fill
            else:
                if future is None:
                    future=fill
                if kind!="trades":
                    break
            count+=1
            if kind=="trades":
                q=D(fill["amount"])*COINS
                assert q==q.to_integral_value() and q>0
                lot=gcd(lot,int(q))
    assert current and future
    proof={"witness":current,"next_capture_us":int(future["local_timestamp"])}
    if kind=="trades":
        grain=D(lot)/COINS
        assert grain in (D(1),D(".1"),D(".01"))
        proof.update(observed_print_qty_grid=str(grain),amount_precision=max(0,-grain.as_tuple().exponent),signed_rows=count)
    return market,kind,proof


def main():
    code,defaults,orig=publisher(4352)
    assert defaults==EXPECTED
    assert orig["source_sha256"]=="c3008bf9bbb9f406cb058ae76361ac9a1d36342b567dc4039ea7875f85ea67d2"
    refs=json.loads((ROOT/"tapes4352.json").read_bytes())
    with ThreadPoolExecutor(5) as pool:
        jobs=[pool.submit(sampled,k,m,refs[f"{m}/{k}"]) for m in FEEDS for k in ("book_snapshot_5","trades","quotes")]
        rows={m:{} for m in FEEDS}
        for job in jobs:
            m,k,v=job.result()
            rows[m][k]=v
    for m,d in rows.items():
        trade=d["trades"]["witness"]
        assert trade["side"] in ("sell","buy") and trade["id"]
        depth=d["book_snapshot_5"]["witness"]
        assert D(depth["bids[0].price"])<D(depth["asks[0].price"])
    blob={"source":code,"publisher":orig,"defaults":defaults,"inputs":refs,"market_rows":rows,
          "day":DAY,"cut_us":CUT,"fmz":"OKX FUTURES_OKCoin live complete market catalog diagnostic",
          "contract_face_base_assumption_by_symbol":{"TON-USDT-SWAP":1,"DOT-USDT-SWAP":1}}
    (ROOT/"job4352.json").write_text(json.dumps(blob,ensure_ascii=True,indent=2)+"\n",encoding="utf8",newline="\n")
    print([(m,q["trades"]["witness"]["price"],q["trades"]["observed_print_qty_grid"],q["trades"]["signed_rows"]) for m,q in rows.items()])

if __name__=="__main__":
    main()
