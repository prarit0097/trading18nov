"""Build a causal two-wallet order event tape from archived Binance records."""
import csv
import gzip
import io
import json
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import file_digest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
PRIOR = ROOT.parent.parent / "round73" / "paired4425"
DAY = 1601510400000000
START = DAY + 2_000_000
Q = D(".022")
LEVERAGE = D(50)
MM = D(".004")
TAKER = D(".0004")
MAKER = D(".0002")
OPENING_PRICE = [D("10775.00"), D("10774.99")]
SIZE = [Q, -Q]
TARGET = [D("10946.70"), D("10594.41")]
STOP = [D("10604.41"), D("10936.70")]
CHECKSUM = "769ba1c823d23da74d946c5fbcc0561b33d2c45974f8e495b914b94d2d7fdc04"


def sha(path):
    with path.open("rb") as src:
        return file_digest(src, "sha256").hexdigest()


def stamp(us):
    return datetime.fromtimestamp(us // 1_000_000, UTC).replace(microsecond=us % 1_000_000).isoformat()


def when(row):
    observed = int(row["local_timestamp"])
    assert int(row["timestamp"]) <= observed
    return observed


def read_gzip(path):
    with gzip.open(path, "rt", newline="") as lines:
        yield from csv.DictReader(lines)


def prints():
    observed = None
    maker_price_seen = {"buy": 0, "sell": 0}
    crossing_precedence = {}
    trade_path = ROOT / "btc-futures-trades-20201001.csv.gz"
    for row in read_gzip(trade_path):
        us = when(row)
        if us < START + 600_000:
            continue
        price, side, amount = D(row["price"]), row["side"], D(row["amount"])
        if side == "buy" and price >= TARGET[0]:
            maker_price_seen["buy"] += 1
            assert observed is not None
        if side == "sell" and price == TARGET[1] and observed is None:
            maker_price_seen["sell"] += 1
            crossing_precedence["exact_limit_print_before_strict"] = row
        if side == "sell" and price < TARGET[1]:
            assert amount >= Q, row
            observed = row
            break
    assert observed is not None
    assert D(observed["amount"]) >= Q
    assert D(observed["price"]) < TARGET[1] and observed["side"] == "sell"

    agg_archive = ROOT / "btc-agg-20201001.zip"
    assert sha(agg_archive) == CHECKSUM == (ROOT / (agg_archive.name + ".CHECKSUM")).read_text().split()[0]
    trade_id, trade_ms = int(observed["id"]), int(observed["timestamp"]) // 1_000
    with ZipFile(agg_archive) as tape:
        with tape.open(tape.namelist()[0]) as data:
            witness = next(r for r in csv.reader(io.TextIOWrapper(data))
                           if int(r[3]) <= trade_id <= int(r[4]))
    assert witness[6].lower() == "true" and D(witness[1]) == D(observed["price"])
    assert int(witness[5]) == trade_ms and D(witness[2]) >= D(observed["amount"])
    return observed, witness, maker_price_seen, crossing_precedence


def choose_book(as_at):
    old = {price: None for price in as_at}
    data = PRIOR / "book_snapshot_25.csv.gz"
    for row in read_gzip(data):
        visible = when(row)
        if visible > max(as_at):
            break
        for k in as_at:
            if visible <= k:
                old[k] = row
    assert all(row is not None for row in old.values())
    assert all(0 <= k-when(old[k]) <= 250_000 for k in as_at)
    return old


def market_fill(row, qty, side):
    side = "asks" if side == "buy" else "bids"
    remaining, used = qty, []
    for level in range(25):
        p, q = D(row[f"{side}[{level}].price"]), D(row[f"{side}[{level}].amount"])
        take = min(q, remaining)
        used.append({"price":p, "available":q, "amount":take})
        remaining -= take
        if not remaining:
            break
    assert not remaining
    return {"row":{k:row[k] for k in ("timestamp","local_timestamp","exchange","symbol")},
            "levels":used, "vwap":sum(u["price"]*u["amount"] for u in used)/qty}


def leverage_floor(wallet, entry, qty):
    return (entry*qty-wallet)/(qty*(1-MM))


def mark_and_funding(ordered):
    long_wallet = D(5) - Q*OPENING_PRICE[0]*TAKER
    short_margin = Q*OPENING_PRICE[1]/LEVERAGE
    short_wallet = D(8) - Q*OPENING_PRICE[1]*TAKER
    liq_static_short = (short_margin+Q*OPENING_PRICE[1])/(Q*(1+MM))
    funding, marks, timed, info = {}, [], {}, {}
    mark_path = PRIOR / "derivative_ticker.csv.gz"
    for r in read_gzip(mark_path):
        visible = when(r)
        if visible > ordered["long_receipt"]+5_000_000:
            break
        if r["funding_timestamp"] and r["funding_rate"] and r["timestamp"] == r["funding_timestamp"]:
            second = int(r["funding_timestamp"])
            if second > START and second not in funding:
                fee = Q*D(r["mark_price"])*D(r["funding_rate"])
                funding[second] = {"receipt_us":visible,"event_us":second,
                                   "mark":r["mark_price"],"rate":r["funding_rate"],
                                   "long_wallet_debit":fee,"short_wallet_credit":fee}
                long_wallet -= fee
                short_wallet += fee
        mark = D(r["mark_price"])
        liq_long = leverage_floor(long_wallet, OPENING_PRICE[0], Q)
        if visible >= START and visible <= ordered["long_receipt"]:
            assert liq_long < mark < liq_static_short, (r, liq_long, liq_static_short)
            assert mark > STOP[0] and mark < STOP[1], (visible, mark)
            marks.append((visible,mark,liq_long))
        if visible > START and "published_stop_first_cross" not in info and mark <= STOP[0]:
            info["published_stop_first_cross"] = {"row":r, "mark":mark}
        if visible > START and "published_dynamic_first_cross" not in info and mark <= liq_long+10:
            info["published_dynamic_first_cross"] = {"row":r, "mark":mark,"liq":liq_long}
        if visible > START and "published_long_liq_first_cross" not in info and mark <= liq_long:
            info["published_long_liq_first_cross"] = {"row":r, "mark":mark,"liq":liq_long}
        for event, us in ordered.items():
            if visible <= us:
                timed[event] = r
    assert len(funding) == 2 and len(marks) > 1
    assert when(info["published_stop_first_cross"]["row"]) > ordered["long_receipt"]
    assert when(info["published_dynamic_first_cross"]["row"]) > ordered["short_receipt"]
    assert long_wallet > 0 and short_wallet > short_margin
    return list(funding.values()), marks, timed, info, liq_static_short


def main():
    previous = json.loads((ROOT / "scope4425.json").read_bytes())
    original_files = previous["market_sha256"]
    for path, expected in original_files.items():
        assert sha(PRIOR / path) == expected, path
    assert sha(ROOT / "source4425.js") == previous["script_sha256"]
    target_trade, agg, other_counter, ties = prints()
    target_us = when(target_trade)
    assert target_us == 1601568963466363
    poll = (target_us//1_000_000 + 1)*1_000_000
    as_at = {"decision":START, "short_receipt":target_us, "poll":poll,
             "long_receipt":poll+250_000}
    first = [int(q["local_timestamp"]) for q in previous["opening_quote_witnesses"]]
    probes = first + list(as_at.values()) + [poll+x for x in (100_000, 500_000)]
    books = choose_book(probes)
    mark_fees, marks, mark_samples, avoided, short_liq = mark_and_funding(as_at)
    opening = [market_fill(books[t],Q,side) for t,side in zip(first,["buy","sell"])]
    assert [x["vwap"] for x in opening] == OPENING_PRICE
    for starting, witness in zip((D(5),D(8)), opening):
        notional = witness["vwap"] * Q
        assert starting > notional*(1/LEVERAGE+TAKER)
    closing = market_fill(books[as_at["long_receipt"]], Q, "sell")
    worst = market_fill(books[poll+500_000], Q, "sell")
    earliest = market_fill(books[poll+100_000], Q, "sell")
    assert when(mark_samples["long_receipt"]) < as_at["long_receipt"]
    result = {
        "timeline": as_at,
        "short_target_proof": {"observed":target_trade,"official_agg":agg,
                               "before_first_strict_counts":other_counter,"exact_prints":ties},
        "funding":mark_fees,
        "wallet_mode":"cross long / isolated short, both ONE-WAY",
        "conditional_timing": {"opening":[],"native_polls_seconds":1,"market_cleanup_us":250_000,
                               "target_queue":"Resting full size matched at own limit when a subsequent signed, sufficient market order strictly traverses it. No claim to private queue position or execution.",
                               "probe_note":"Sensitivity at three fixed latencies using only snapshots available at each."},
        "marks":{"samples":mark_samples,"through_open_count":len(marks),"unneeded_trigger_evidence":avoided,
                 "short_isolated_static_liq":short_liq,
                 "minimum_long_safety_USDT":min(m-liq for _,m,liq in marks),
                 "minimum_short_safety_USDT":min(short_liq-m for _,m,_ in marks)},
        "market_open":[{"receipt_us":t,**r} for t,r in zip(first,opening)],
        "market_close":closing,
        "long_liquidation_at_close": marks[-1][2],
        "market_sensitivity":{"100000":earliest,"250000":closing,"500000":worst},
        "market_bookTicker":{key:{"symbol":"BTCUSDT","askPrice":books[t]["asks[0].price"],
                                  "bidPrice":books[t]["bids[0].price"]} for key,t in as_at.items()},
        "source_digests":{**original_files, "btc-agg-20201001.zip":CHECKSUM,
                          "btc-futures-trades-20201001.csv.gz":sha(ROOT / "btc-futures-trades-20201001.csv.gz")}
    }
    (ROOT / "execution_inputs4425.json").write_text(json.dumps(result,default=str,indent=2)+"\n",encoding="utf8")
    print("Timing", {k:stamp(v) for k,v in as_at.items()})
    print("Market entries, target, and final preview",OPENING_PRICE,TARGET[1],closing["vwap"])
    print("Exit sensitivity", [x["vwap"] for x in (earliest,closing,worst)])


if __name__ == "__main__":
    main()
