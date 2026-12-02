from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import csv
import gzip
import json

folder = Path(__file__).resolve().parent
native = json.loads((folder / "native-evidence.json").read_bytes())
files = {}
for off in (94, 1388):
    path = next(folder.glob(f"{off:04}-bookTicker*.gz"))
    files[off] = defaultdict(list)
    for row_number, line in enumerate(gzip.decompress(path.read_bytes()).splitlines(),1):
        if not line:
            continue
        local, payload = line.split(b" ",1)
        packet = json.loads(payload)
        if not packet["stream"].endswith("@depth@0ms"):
            continue
        stamp = local.decode()
        whole, fraction = stamp[:-1].split(".")
        ts = int(datetime.fromisoformat(whole+"+00:00").timestamp())*10_000_000 + int(fraction.ljust(7, "0"))
        files[off][packet["data"]["s"]].append((row_number, ts, stamp, packet["data"]))

def output_clock(t):
    return datetime.fromtimestamp(t / 1000, timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")

sources = []
witnesses = []
for symbol in ("BTCUSDT","ETHUSDT"):
    receipt_path = folder / f"{symbol}-snapshot5-windows.json"
    receipt = json.loads(receipt_path.read_bytes())
    csv_path = folder / f"{symbol}-snapshot5-windows.csv"
    with csv_path.open(newline="",encoding="utf-8") as f:
        rows = csv.reader(f)
        header = next(rows)
        stored = {tuple(row) for row in rows}
    for decision, sides in receipt["witnesses"].items():
        for item in sides.values():
            stored.add(tuple(next(csv.reader([item["raw_record"]]))))
    with csv_path.open("w",newline="",encoding="utf-8") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow(header)
        writer.writerows(sorted(stored,key=lambda row: (int(row[3]),int(row[2]),row)))
    receipt["sha256"] = sha256(csv_path.read_bytes()).hexdigest()
    receipt["rows_in_slice"] = len(stored)
    receipt["retained_slice"] = "All records in [cut-10ms, cut+100ms] plus the exact last-at-or-before and first-after witnesses for each cut."
    receipt_path.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    sources.append({"receipt":receipt_path.name,"receipt_sha256":sha256(receipt_path.read_bytes()).hexdigest(),
                    "file":csv_path.name,"sha256":receipt["sha256"],"rows":len(stored),"source_url":receipt["url"],
                    "etag":receipt["response_headers"].get("ETag",receipt["response_headers"].get("etag"))})
    for decision_us, cut_witness in receipt["witnesses"].items():
        decision_ms = int(decision_us)//1000
        offset = (decision_ms//60_000)%1440
        row_witness = cut_witness["last_at_or_before_local_cut"]
        anchor = dict(zip(header,next(csv.reader([row_witness["raw_record"]])),strict=True))
        native_rows = files[offset][symbol]
        idx = next(i for i,(_,clock,_,packet) in enumerate(native_rows)
                   if clock//10 == int(anchor["local_timestamp"]) and packet["E"]*1000 == int(anchor["timestamp"]))
        starting = ({D(anchor[f"bids[{i}].price"]):D(anchor[f"bids[{i}].amount"]) for i in range(5)},
                    {D(anchor[f"asks[{i}].price"]):D(anchor[f"asks[{i}].amount"]) for i in range(5)})
        initial_floor = min(starting[0])
        initial_ceiling = max(starting[1])
        beginning = native_rows[idx]
        assert all(b[3]["T"] >= a[3]["T"] and b[3]["pu"]==a[3]["u"] for a,b in zip(native_rows[idx:],native_rows[idx+1:]))
        def state_asof(milliseconds,clock_type):
            books = tuple(book.copy() for book in starting)
            last = beginning
            updates = 0
            for row in native_rows[idx+1:]:
                packet = row[3]
                cutoff = row[1] if clock_type=="collector" else packet["T"]*10000
                if cutoff > milliseconds*10000:
                    break
                for prices, side in zip(books,("b","a"),strict=True):
                    for price, amount in packet[side]:
                        p,q = D(price),D(amount)
                        if q:
                            prices[p] = q
                        else:
                            prices.pop(p,None)
                last = row
                updates += 1
            best_bid = max(books[0])
            best_ask = min(books[1])
            return {"best_bid_if_covered":[str(best_bid),str(books[0][best_bid])] if best_bid>=initial_floor else None,
                    "best_ask_if_covered":[str(best_ask),str(books[1][best_ask])] if best_ask<=initial_ceiling else None,
                    "updates_since_anchor":updates,"last_native_line":last[0],"last_native_collector_utc":last[2],
                    "last_native_exchange_tx_utc":output_clock(last[3]["T"]),"last_update_id":last[3]["u"]}
        witness = {"market":symbol,"decision_utc":output_clock(decision_ms),
                   "initial_top5_data_row":row_witness["original_data_row"],"initial_native_depth_line":beginning[0],
                   "initial_native_collector_utc":beginning[2],"initial_native_exchange_tx_utc":output_clock(beginning[3]["T"]),
                   "initial_native_depth_sequence":beginning[3]["u"],"initial_floor_bid_price":str(initial_floor),
                   "initial_ceiling_ask_price":str(initial_ceiling)}
        for add in (0,40,80):
            for clock in ("collector","exchange_transaction"):
                witness[f"decision_plus_{add}ms_{clock}"] = state_asof(decision_ms+add,clock)
        witnesses.append(witness)
summary = {"sources":sources,"witnesses":witnesses,
           "method":"Each Tardis top-five native L2-derived snapshot is matched to its raw depth packet by capture time (CSV microseconds, raw 100 ns) and native event E. Top-five state anchors a contiguous sequence of native absolute level updates with each pu equal to prior u. At reported cuts, exact best bid or ask is claimed only inside the initial captured price coverage. Exchange-clock reconstruction may use packets delivered later. Displayed public depth supplies no strategy fills."}
path = folder / "snapshot-anchored-depth.json"
path.write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8",newline="\n")
print(path,sha256(path.read_bytes()).hexdigest())
for w in witnesses:
    print(w["market"],w["decision_utc"],w["initial_native_depth_line"])
    for k,v in w.items():
        if k.startswith("decision_plus"):
            print(k, v["best_bid_if_covered"],v["best_ask_if_covered"], v["updates_since_anchor"],v["last_native_line"])
