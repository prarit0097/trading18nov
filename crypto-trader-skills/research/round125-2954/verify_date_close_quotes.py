from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC
from decimal import Decimal as D, ROUND_DOWN
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

root, previous = map(Path, sys.argv[1:])
seed = D("50000")
catalog = {
    "2023-06-21": (root, "28442.10", "buy"),
    "2023-07-01": (previous / "round123/zigzag2954", None, "sell"),
    "2023-10-01": (root, "27480.10", "buy"),
    "2023-11-01": (previous / "round122/zigzag2954", None, "sell"),
}
base = "https://data.binance.vision/data/futures/um/daily"
trade_cols = b"agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker"
quote_cols = b"update_id,best_bid_price,best_bid_qty,best_ask_price,best_ask_qty,transaction_time,event_time"

def dt(ms):
    return datetime.fromtimestamp(ms/1000,UTC).isoformat()

def sha(path):
    with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()

def records(folder, kind, day, columns):
    name = f"BTCUSDT-{kind}-{day}.zip"
    file = folder / name
    digest = sha(file)
    assert digest == file.with_suffix(".zip.CHECKSUM").read_text().split()[0]
    def rows():
        with ZipFile(file) as z, z.open(z.namelist()[0]) as stream:
            assert stream.readline().strip() == columns
            for line in stream:
                yield line.strip().split(b",")
    return rows, {"url": f"{base}/{kind}/BTCUSDT/{name}", "sha256":digest, "compressed_bytes":file.stat().st_size}

def inspect(day):
    folder, trigger, side = catalog[day]
    threshold = D(trigger) if trigger else None
    trades, trade_receipt = records(folder,"aggTrades",day,trade_cols)
    book, book_receipt = records(folder,"bookTicker",day,quote_cols)
    previous_trade = (-1,-1)
    for idx, row in enumerate(trades()):
        trade_time, ident = int(row[5]),int(row[0])
        assert (trade_time,ident) > previous_trade
        previous_trade = trade_time,ident
        price = D(row[1].decode())
        if threshold is None or price >= threshold:
            event={"idx":idx,"id":ident,"utc_ms":trade_time,"utc":dt(trade_time),"price":str(price),
                   "quantity":row[2].decode(),"seller_aggressor":row[6]==b"true","threshold":trigger}
            break
    else:
        raise ValueError(day)
    cutoff = trade_time+40
    quote = None
    earlier_e = -1
    inspected = 0
    for current in book():
        inspected += 1
        tx, ev = int(current[5]),int(current[6])
        assert earlier_e <= ev, (day, earlier_e, ev)
        earlier_e = ev
        if ev > cutoff: break
        if max(tx,ev) <= cutoff and (quote is None or int(current[0]) > int(quote[0])):
            quote = current
    if quote is None:
        return {"day":day,"side":side,"trigger_print":event,"cutoff":cutoff,"unavailable_quote":True,
                "archive_receipts":[trade_receipt,book_receipt]}
    u, bid,bid_qty,ask,ask_qty,tx,ev = (k.decode() for k in quote)
    assert D(bid)>0 and D(ask)>=D(bid)
    original_qty = D(ask_qty if side=="buy" else bid_qty)
    touch = D(ask if side=="buy" else bid)
    depleted = D(0)
    through = []
    consistency_rows=[]
    for row in trades():
        t=int(row[5])
        if t<max(int(tx),int(ev)):continue
        if t>cutoff:break
        px=D(row[1].decode())
        if (row[6]==b"true")!=(side=="sell"): continue
        matches = {"time_ms":t,"id":int(row[0]),"price":str(px),"qty":row[2].decode()}
        consistency_rows.append(matches)
        if px == touch:
            depleted += D(row[2].decode())
        if (side=="buy" and px>touch) or (side=="sell" and px<touch):
            through.append(matches)
    available = D(0) if through else max(D(0),original_qty-depleted)
    return {"day":day,"side":side,"trigger_print":event,
            "cutoff":cutoff,"cutoff_utc":dt(cutoff),"book_rows_inspected":inspected,
            "quote":{"update_id":int(u),"bid":bid,"ask":ask,"bid_qty":bid_qty,"ask_qty":ask_qty,
                     "event_time_ms":int(ev),"transaction_time_ms":int(tx),"event_age_ms":cutoff-int(ev)},
            "aggressor_checks":consistency_rows,"trades_through_touch":through,"same_price_consumed":str(depleted),
            "eligible_quantity":str(available),"modeled_touch_price":str(touch),
            "archive_receipts":[trade_receipt,book_receipt]}

with ThreadPoolExecutor(max_workers=4) as pool:
    legs = {r["day"]:r for r in pool.map(inspect,catalog)}
windows=[]
for start,end in (("2023-06-21","2023-07-01"),("2023-10-01","2023-11-01")):
    entry,exit_=legs[start],legs[end]
    quantity=(seed/D(entry["modeled_touch_price"])).quantize(D(".001"),rounding=ROUND_DOWN) if "modeled_touch_price" in entry else D(0)
    capacity=quantity>0 and all(D(m.get("eligible_quantity","0"))>=quantity for m in (entry,exit_))
    windows.append({"entry_day":start,"exit_day":end,"modeled_btc":str(quantity),"both_capacity_checks_pass":capacity,
                    "entry":entry,"exit":exit_})
out=root/"date-close-quote-evidence.json"
out.write_text(json.dumps({"id":2954,"results":[],"windows":windows},indent=2)+"\n",encoding="utf-8",newline="\n")
print([(x["entry_day"],x["modeled_btc"],x["both_capacity_checks_pass"],x["entry"].get("eligible_quantity"),
        x["exit"].get("eligible_quantity"), x["entry"].get("cutoff_utc"), x["exit"].get("cutoff_utc")) for x in windows])
