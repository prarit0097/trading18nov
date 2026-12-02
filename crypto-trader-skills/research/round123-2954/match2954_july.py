from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,UTC
from decimal import Decimal as D, ROUND_DOWN
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

root=Path(sys.argv[1])
seed=D("50000")
entry_day="2023-07-01"
exit_day="2023-08-17"

def timestamp(ms):
    return datetime.fromtimestamp(ms/1000,UTC).isoformat()

def sha(path):
    with path.open("rb") as blob:
        return hashlib.file_digest(blob,"sha256").hexdigest()

def path_for(kind,day):
    path=root/f"BTCUSDT-{kind}-{day}.zip"
    digest=sha(path)
    assert digest==path.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    return path,digest

def trigger(day, side, level):
    path, digest=path_for("aggTrades",day)
    with ZipFile(path) as z,z.open(z.namelist()[0]) as rows:
        assert rows.readline().strip()==b"agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker"
        prev=(-1,-1)
        for n,line in enumerate(rows,1):
            row=line.strip().split(b",")
            ident, at = int(row[0]),int(row[5])
            px=D(row[1].decode())
            assert (at,ident)>prev
            prev=at,ident
            if (side=="buy" and px>=level) or (side=="sell" and px<=level):
                return {"agg_trade_id":ident,"utc_ms":at,"time_utc":timestamp(at),"first_candidate_seen_at_row":n,
                        "price":str(px),"threshold":str(level),"is_buyer_maker":row[6].decode(),
                        "archive_sha256":digest}

def quotes(day, trigger_ms):
    path, digest=path_for("bookTicker",day)
    cuts=(trigger_ms,trigger_ms+20,trigger_ms+40,trigger_ms+100)
    last=[None]*len(cuts)
    previous_e = None
    base_quote = None
    regressions=0
    n=0
    with ZipFile(path) as z,z.open(z.namelist()[0]) as rows:
        assert rows.readline().strip()==b"update_id,best_bid_price,best_bid_qty,best_ask_price,best_ask_qty,transaction_time,event_time"
        for n,line in enumerate(rows,1):
            row=line.strip().split(b",")
            tx,event=int(row[5]),int(row[6])
            if event>max(cuts)+1000:
                break
            ident=int(row[0])
            if previous_e is not None and event<previous_e:
                regressions+=1
            previous_e=event
            if max(tx, event) <= cuts[0]:
                if base_quote is None or ident > int(base_quote[0]):
                    base_quote = row
                continue
            for index,cutoff in enumerate(cuts):
                if max(tx,event)<=cutoff and (last[index] is None or ident>int(last[index][0])):
                    last[index]=row
    packed=[]
    for cut, row in zip(cuts, last, strict=True):
        if base_quote is not None and (row is None or int(base_quote[0]) > int(row[0])):
            row = base_quote
        if row is None:
            packed.append({"cutoff_ms":cut,"quote":None})
            continue
        uid,bid,bids,ask,asks,tx,event=(r.decode() for r in row)
        assert D(bid)>0 and D(ask)>=D(bid)
        packed.append({"cutoff_ms":cut,"time_utc":timestamp(cut),"delay_ms":cut-trigger_ms,
                       "update_id":int(uid),"bid":bid,"bid_size":bids,"ask":ask,"ask_size":asks,
                       "transaction_ms":int(tx),"event_ms":int(event),"event_age_ms":cut-int(event)})
    return {"day":day,"archive_sha256":digest,"events_scanned":n,
            "event_clock_regressions":regressions,"clock_checks":packed}

with ThreadPoolExecutor(max_workers=2) as pool:
    incoming=pool.submit(trigger,entry_day,"buy",D("28442.10"))
    outgoing=pool.submit(trigger,exit_day,"sell",D("28549.90"))
    enter,exit_=incoming.result(),outgoing.result()
    print("triggers",enter,exit_,flush=True)
    a=pool.submit(quotes,entry_day,enter["utc_ms"])
    b=pool.submit(quotes,exit_day,exit_["utc_ms"])
    buybook,sellbook=a.result(),b.result()
buy=buybook["clock_checks"][2]
sell=sellbook["clock_checks"][2]
qty=(seed/D(buy["ask"])).quantize(D(".001"),rounding=ROUND_DOWN) if buy.get("ask") else None
capacity={"quantity_btc":str(qty),"entry_full_size":bool(qty and D(buy.get("ask_size","0"))>=qty),
          "exit_full_size":bool(qty and D(sell.get("bid_size","0"))>=qty)}
screen = Path(sys.argv[2])
scopes = json.loads(screen.read_bytes())
cohort = next(c for c in scopes["candidates"] if c["day"] == entry_day)
assert cohort["screens"][1] == cohort["screens"][3] and cohort["screens"][1]["exit"]["day"] == exit_day
assert qty is not None
assert int(buy["transaction_ms"]) <= buy["cutoff_ms"] and int(sell["transaction_ms"]) <= sell["cutoff_ms"]
report = {
    "id": 2954,
    "results": [],
    "coverage": [[2954, "Pending · July ZigZag candidate native quote capacity checked",
        f"The two Thursday week-availability variants agree on a July 2023 entry and August exit. At the 40 ms execution cut the archived ask shows {D(buy['ask_size']):.3f} BTC and the bid shows {D(sell['bid_size']):.3f} BTC versus {qty} BTC modeled size. This quote check does not assign fills or fees."]],
    "candidate_screen_sha256": sha(screen),
    "protocol_sha256": sha(root / "protocol.md"),
    "triggers": [enter, exit_],
    "native_quotes": [buybook, sellbook],
    "capacity_at_40ms": capacity,
    "model": "The clip assumes a 50,000 USDT flat paper account, qty default applied from the observed ask, a 0.001 BTC lot step, and an exchange-clock snapshot 40 ms after the trigger. No quote below the best bid was inferred. No orders or fees were simulated.",
    "sources": {"strategy": "https://www.fmz.com/strategy/430572",
                "archive": "https://github.com/binance/binance-public-data"},
}
(root/"round123-2954-july-native-quote-test.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
print(capacity,buy,sell,flush=True)
