import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import os

VENUES = ("HTX", "OKX")
START = 1796216400000
END = 1796217360000
OUTER_FIELDS = {"receive_ms", "receive_monotonic_ns", "kind", "in_test_window", "data"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def positive(value):
    number = Decimal(str(value))
    require(number.is_finite() and number > 0, "nonpositive or invalid price or amount")
    return number


def clock(value):
    require(type(value) in (int, str), "unexpected timestamp type")
    number = int(value)
    require(number > 0, "nonpositive timestamp or identity")
    return number


def envelope(values):
    return [min(values), max(values)] if values else None


def inspect_book(venue, data, levels):
    if venue == "OKX":
        require(data["instId"] == "BTC-USDT", "wrong OKX book instrument")
        clock(data["seqId"])
    else:
        clock(data["ts"])
    books = []
    for side in ("bids", "asks"):
        levels_raw = data[side]
        width = 2 if venue == "HTX" else 4
        require(0 < len(levels_raw) <= levels and all(len(row) == width for row in levels_raw), "bad book level count or shape")
        if venue == "OKX":
            for row in levels_raw:
                require(row[2] == "0", "invalid deprecated OKX depth field")
                clock(row[3])
        book = [(positive(row[0]), positive(row[1])) for row in levels_raw]
        ordered = all(a[0] > b[0] if side=="bids" else a[0] < b[0] for a,b in zip(book,book[1:]))
        require(ordered, "unsorted or duplicated book price level")
        books.append(book)
    bid, ask = books[0][0], books[1][0]
    require(bid[0] <= ask[0], "crossed order book")
    return clock(data["event_ms"] if venue == "HTX" else data["ts"]), [str(x) for x in (*bid,*ask)], min(map(len,books))


def inspect_trades(venue, data):
    if venue == "HTX":
        clock(data["ts"])
        records = data["data"]
    else:
        records = data
    require(isinstance(records, list) and records, "empty trades frame")
    for trade in records:
        if venue == "OKX":
            require(trade["instId"] == "BTC-USDT", "wrong OKX trade instrument")
            require(trade["side"] in ("buy","sell"), "invalid OKX trade side")
            positive(trade["px"])
            positive(trade["sz"])
            clock(trade["count"])
        else:
            require(trade["direction"] in ("buy","sell"), "invalid HTX trade side")
            positive(trade["price"])
            positive(trade["amount"])
        yield clock(trade["ts"]), clock(trade["tradeId"])


def tape(directory, venue, plan, receipt):
    path = directory / (venue.lower()+".ndjson")
    with path.open("rb") as stream:
        expected = os.fstat(stream.fileno()).st_size
        require(expected <= plan["byte_cap_per_tape"], "file exceeds planned cap: " + venue)
        raw = stream.read(expected)
    require(len(raw)==expected, "short snapshot read: " + venue)
    complete_bytes = raw.rfind(b"\n")+1
    if receipt is not None:
        require(complete_bytes==len(raw), "incomplete final line: " + venue)
    raw = raw[:complete_bytes]
    digest = sha256(raw).hexdigest()
    counts = Counter({k:0 for k in ("pre_depth","pre_trade","depth","trade")})
    book_times, pre_books, book_skews, trade_skews, all_receives = [], [], [], [], []
    trades_seen, duplicates, book_regressions = set(), 0, 0
    depth_level_min, max_book_gap, trade_rows = plan["public_book_levels"], 0, 0
    previous_receive, previous_monotonic, previous_book_event = -1, -1, -1
    locked_books = 0

    for line_no, line in enumerate(raw.splitlines(),1):
        try:
            row = json.loads(line)
            require(set(row)==OUTER_FIELDS, "unexpected outer record fields")
            receive, mono = clock(row["receive_ms"]), clock(row["receive_monotonic_ns"])
            require(receive >= previous_receive and mono > previous_monotonic, "receive clock or monotonic clock reversed")
            require(receive < END, "record reached or exceeded exclusive window end")
            previous_receive, previous_monotonic = receive, mono
            all_receives.append((mono,receive))
            inside = receive>=START
            require(row["in_test_window"] is inside, "incorrect window classification")
            kind = row["kind"]
            require(kind in ("depth","trade"), "unknown frame kind")
            counts[("" if inside else "pre_")+kind] += 1
            if kind == "depth":
                event, top, level_min = inspect_book(venue,row["data"],plan["public_book_levels"])
                require(event-receive <= 5000, "depth issuer clock more than 5 seconds ahead")
                if inside and book_times:
                    book_regressions += int(event < previous_book_event)
                    max_book_gap=max(max_book_gap,receive-book_times[-1][0])
                previous_book_event=event
                if inside:
                    depth_level_min=min(depth_level_min,level_min)
                    locked_books+=int(Decimal(top[0])==Decimal(top[2]))
                    book_skews.append(event-receive)
                    book_times.append((receive,mono,event,top))
                else:
                    pre_books.append((receive,mono,event,top))
            else:
                for event, trade_id in inspect_trades(venue,row["data"]):
                    if inside:
                        trade_rows += 1
                        duplicates += int(trade_id in trades_seen)
                        trades_seen.add(trade_id)
                        trade_skews.append(event-receive)
        except (KeyError,TypeError,ValueError,ArithmeticError,IndexError) as error:
            raise ValueError(f"{venue} line {line_no}: {error}") from error

    first = book_times[0] if book_times else None
    last = book_times[-1] if book_times else None
    bins = sorted({(x[0]-START)//60000 for x in book_times})
    if receipt is not None:
        require(first and last and counts["trade"], "missing final books or trade frames: " + venue)
        require(receipt["sha256"]==digest and receipt["archive_bytes"]==len(raw), "sealed hash or byte-size mismatch: " + venue)
        require(counts == receipt["counts"], "sealed counter mismatch: " + venue)
        require((first[0],last[0],first[2],last[2],max_book_gap) ==
                tuple(receipt[k] for k in ("first_book_receive_ms","last_book_receive_ms","first_book_event_ms",
                                            "last_book_event_ms","maximum_book_receive_gap_ms")), "sealed depth summaries differ: " + venue)
    return {
        "lines":sum(counts.values()),"sha256":digest,"archive_bytes":len(raw),"partial_line_bytes_excluded":expected-len(raw),
        "counts":counts,"trade_rows":trade_rows,"duplicate_trade_ids":duplicates,
        "minimum_levels_per_side":depth_level_min if first else None,"locked_books":locked_books,
        "first_depth":first,"last_depth":last,"last_pre_window_depth":pre_books[-1] if pre_books else None,
        "max_book_receive_gap_ms":max_book_gap if first else None,"book_minute_bins":bins,
        "start_gap_ms":first[0]-START if first else None,"end_gap_ms":END-last[0] if last else None,
        "book_event_regressions":book_regressions,"book_event_minus_receive_ms_min_max":envelope(book_skews),
        "trade_event_minus_receive_ms_min_max":envelope(trade_skews),
        "book_event_minus_receive_ms_median":median(book_skews) if book_skews else None,
        "trade_event_minus_receive_ms_median":median(trade_skews) if trade_skews else None,
        "books_issuer_clock_ahead":sum(x>0 for x in book_skews),
        "trades_issuer_clock_ahead":sum(x>0 for x in trade_skews),
        "collector_errors":receipt["errors"] if receipt is not None else None,
    }, all_receives, book_times


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("capture_directory", type=Path)
    parser.add_argument("--prefix", action="store_true", help="validate a changing file without requiring final receipts")
    parser.add_argument("--report", type=Path)
    args=parser.parse_args()
    directory=args.capture_directory
    plan=json.loads((directory/"plan.json").read_bytes())
    require((plan["start_ms"],plan["end_ms"],plan["strategy_id"],plan["window_ms"],plan["public_book_levels"],plan["fills_in_capture"])==
            (START,END,4807,END-START,5,False), "unexpected fixed capture plan")
    require(sha256((directory/"capture.py").read_bytes()).hexdigest()==plan["collector_sha256"], "collector hash mismatch")
    receipts={}
    if not args.prefix:
        sealed=json.loads((directory/"receipt.json").read_bytes())
        require(sealed["plan"]==plan, "sealed plan mismatch")
        receipts={receipt["venue"]:receipt for receipt in sealed["receipts"]}
        require(set(receipts)==set(VENUES) and len(sealed["receipts"])==len(VENUES), "missing or duplicate final receipts")
    venues={}
    all_receives=[]
    books={}
    for venue in VENUES:
        venues[venue], receives, books[venue]=tape(directory,venue,plan,receipts.get(venue))
        all_receives.extend(receives)
    all_receives.sort()
    require(all(b[0]>a[0] and b[1]>=a[1] for a,b in zip(all_receives,all_receives[1:])), "combined monotonic/wall receive order mismatch")
    paired_available=None
    paired_depths=None
    if all(books.values()):
        latest_first=max((rows[0] for rows in books.values()),key=lambda row:row[1])
        paired_available=latest_first[0]
        paired_depths={venue:next(row for row in reversed(rows) if row[1]<=latest_first[1]) for venue,rows in books.items()}
    gaps=[v["end_gap_ms"] for v in venues.values() if v["end_gap_ms"] is not None]
    report={"strategy_id":4807,"scope":"watched prefixes" if args.prefix else "sealed full tapes",
            "start_ms":START,"end_exclusive_ms":END,"depth_columns":["receive_ms","monotonic_ns","event_ms","bid/bid_base_amount/ask/ask_base_amount"],
            "combined_receive_order_verified":True,
            "first_paired_available_ms":paired_available,"first_pair":paired_depths,
            "first_pair_older_quote_age_ms":paired_available-min(row[0] for row in paired_depths.values()) if paired_depths else None,
            "last_pair_older_depth_end_gap_ms":max(gaps) if len(gaps)==len(VENUES) else None,
            "venues":venues}
    if not args.prefix:
        report["all_depth_minute_bins_present"]=all(v["book_minute_bins"]==list(range(16)) for v in venues.values())
    output=json.dumps(report,indent=2)+"\n"
    if args.report:
        args.report.write_text(output,encoding="utf8",newline="\n")
    print(output,end="")


if __name__=="__main__":
    main()
