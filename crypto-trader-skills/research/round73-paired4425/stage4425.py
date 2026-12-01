"""Prepare a narrow, read-only market replay for FMZ catalogue strategy 4425."""
from bisect import bisect_right
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import file_digest, sha256
from pathlib import Path
from zipfile import ZipFile
import csv
import gzip
import json
import re
import sys


SOURCE = "3cbe32e01648b725a1116bb7091418b7f036a2c92364d5b53a1e0e5ee9b7ddbc"
EXPECTED = {
    "quotes.csv.gz": "6b7ee2232a72d3d2ac019cde1d274c0721993df55adfdee3a299c7d69e32c2bd",
    "derivative_ticker.csv.gz": "5481aa4638d5df79dabf8205244cf3ad2f4dcd7d6f44d4eef83d148e1bf8520d",
    "book_snapshot_25.csv.gz": "37299e371589ec4b5508f61d09940b46119b7ca5fe65164e11b11c3ad690da81",
    "mark.zip": "418021185f2077b558020396c84732ef4d391e3fd39eadac0b9cd3e542f53aca",
}
DAY = 1601510400000000
DECISION = DAY + 2_000_000
FEE = D("0.0004")
MAINTENANCE = D("0.004")
LEVERAGE = 50


def label(t):
    return datetime.fromtimestamp(t // 1_000_000, UTC).replace(microsecond=t % 1_000_000).isoformat()


def observed(row):
    exchange = int(row["timestamp"])
    received = int(row["local_timestamp"])
    assert DAY <= received and exchange <= received
    return received


def market_data(path):
    with gzip.open(path, "rt", newline="") as f:
        yield from csv.DictReader(f)


def quote(row):
    return {key: row[key] for key in ("timestamp", "local_timestamp", "ask_price", "ask_amount", "bid_price", "bid_amount")}


def main(md, root):
    for name, expected in EXPECTED.items():
        with (root/name).open("rb") as f:
            assert file_digest(f, "sha256").hexdigest() == expected, name
    assert (root/"mark.zip.CHECKSUM").read_text().split()[0] == EXPECTED["mark.zip"]
    html = (root/"publisher.html").read_text(encoding="utf8")
    transport = re.search(r'(?s)<script[^>]*>\s*window\.__reactRouterContext\.streamController\.enqueue\((".*?")\)\s*;?\s*</script>', html)
    strings = [item for item in json.loads(json.loads(transport[1])) if isinstance(item,str)]
    fence = chr(96) * 3
    source = md.read_text(encoding="utf8").split(fence+" javascript\n")[1].split("\n"+fence)[0]
    assert sha256(source.encode()).hexdigest() == SOURCE
    assert [x for x in strings if "var Stop_loss = 0.8;" in x and "function onTick()" in x] == [source]
    defaults = [json.loads(x) for x in strings if x.startswith('[["Reset",')][0]
    params = {row[0]: row[-1] for row in defaults}
    assert params == {"Reset": False, "MarginLevel": LEVERAGE, "CloseAllOnExit": False}
    (root/"source4425.js").write_bytes(source.encode())

    marks = []
    funding = {}
    last_clock = DAY
    for row in market_data(root/"derivative_ticker.csv.gz"):
        clock = observed(row)
        assert clock >= last_clock
        last_clock = clock
        if not row["mark_price"] or clock >= DAY+86_400_000_000:
            continue
        marks.append((clock, D(row["mark_price"])))
        if row["funding_timestamp"] and row["funding_rate"] and row["timestamp"] == row["funding_timestamp"]:
            funding.setdefault(clock//1_000_000*1_000_000,(clock, D(row["mark_price"]), D(row["funding_rate"])))
    assert len(marks) > 100000
    mark_clocks = [r[0] for r in marks]

    quote_count = 0
    first = None
    opening = []
    for row in market_data(root/"quotes.csv.gz"):
        clock = observed(row)
        quote_count += 1
        if clock <= DECISION:
            first = quote(row)
        elif len(opening) < 2 and clock >= DECISION+100_000+len(opening)*100_000:
            opening.append(quote(row))
    assert len(opening) == 2 and quote_count > 100000

    ask, bid = D(first["ask_price"]), D(first["bid_price"])
    q = (D(5)*LEVERAGE*D("0.99")/(2*ask-bid)).quantize(D("0.001"),rounding="ROUND_DOWN")
    long_entry, short_entry = D(opening[0]["ask_price"]), D(opening[1]["bid_price"])
    assert q <= min(D(opening[0]["ask_amount"]), D(opening[1]["bid_amount"]))
    assert q*long_entry*(D(1)/LEVERAGE+FEE) < D(5)
    assert q*short_entry*(D(1)/LEVERAGE+FEE) < D(8)

    wallet = D(5) - q*long_entry*FEE
    isolated = q*short_entry/LEVERAGE
    def liquidations():
        cross_long = (q*long_entry-wallet)/(q*(1-MAINTENANCE))
        isolated_short = (isolated+q*short_entry)/(q*(1+MAINTENANCE))
        return cross_long, isolated_short
    start_liquidations = liquidations()
    funding_ledger = []
    pending_funding = iter(sorted(funding.values()))
    next_funding = next(pending_funding, None)
    trigger = None
    for clock in range(DECISION+1_000_000, DAY+86_400_000_000, 1_000_000):
        while next_funding and next_funding[0] <= clock:
            available, fund_mark, rate = next_funding
            debit = q*fund_mark*rate
            wallet -= debit
            isolated += debit
            funding_ledger.append((available, fund_mark, rate, debit))
            next_funding = next(pending_funding, None)
        mark_ts, mark = marks[bisect_right(mark_clocks, clock)-1]
        if not 0 <= clock-mark_ts <= 2_000_000:
            continue
        liquid = liquidations()
        if mark <= liquid[0]+10 or mark >= liquid[1]-10:
            trigger = (clock,mark_ts,mark,liquid)
            break
    assert trigger and trigger[2] <= trigger[3][0]+10
    clock, mark_ts, mark, liquid = trigger
    with ZipFile(root/"mark.zip") as z:
        rows = list(csv.reader(z.read(z.namelist()[0]).decode().splitlines()))
    historic_start = (clock//60_000_000)*60_000
    official = next(r for r in rows if r[0] == str(historic_start))
    assert len(rows) == 1440 and D(official[3]) <= mark <= D(official[2])

    bids_asks = []
    quote_targets = [clock+100_000, clock+200_000]
    for row in market_data(root/"quotes.csv.gz"):
        receipt = observed(row)
        if receipt >= quote_targets[len(bids_asks)]:
            bids_asks.append(quote(row))
            if len(bids_asks) == 2:
                break
    assert len(bids_asks) == 2
    targets = {int(r["local_timestamp"]):r for r in (first, *opening, *bids_asks)}
    matched = []
    for row in market_data(root/"book_snapshot_25.csv.gz"):
        receipt = observed(row)
        if receipt in targets:
            ref = targets[receipt]
            assert [(row[f"{side}s[0].{field}"],ref[f"{side}_{field}"]) for side in ("bid","ask") for field in ("price","amount")] \
                == [(ref[f"{side}_{field}"],ref[f"{side}_{field}"]) for side in ("bid","ask") for field in ("price","amount")]
            matched.append(receipt)
            if len(matched) == len(targets):
                break
    assert len(matched) == len(targets)

    detail = {
        "script_sha256": SOURCE, "defaults": params, "market_sha256": EXPECTED,
        "publication_url": "https://www.fmz.com/strategy/211262",
        "publisher_sha256": sha256((root/"publisher.html").read_bytes()).hexdigest(),
        "window_utc": "2020-10-01", "quote_count": quote_count, "mark_count": len(marks),
        "fixture_balances_usdt": [5,8], "fixture_tick_step_min": ["0.01","0.001","0.001"],
        "fixture_maintenance": float(MAINTENANCE), "fixture_taker_fee": float(FEE),
        "initial_quote": {"ask_price": float(ask), "bid_price": float(bid)},
        "initial_quote_witness": first, "opening_quote_witnesses": opening,
        "opening_liquidation_prices": list(map(float,start_liquidations)),
        "entry_prices": [float(long_entry),float(short_entry)], "quantity": float(q),
        "first_mark": float(marks[bisect_right(mark_clocks, DECISION)-1][1]),
        "funding_fixture": [{"receipt":label(r[0]),"mark": str(r[1]),"rate":str(r[2]),"long_debit_short_credit":str(r[3])}
                            for r in funding_ledger if len(r) == 4],
        "trigger": {"poll":label(clock),"mark_receipt":label(mark_ts),"mark_price":float(mark),
                    "liquidation_prices":list(map(float,liquid)), "official_minute":official[:7]},
        "post_poll_quote_witnesses": bids_asks,
        "quote_snapshot_crosschecks": [label(t) for t in matched],
    }
    (root/"scope4425.json").write_text(json.dumps(detail,indent=2)+"\n",encoding="utf8", newline="\n")
    print("Tape records",quote_count,len(marks),"range check", label(clock), mark, liquid,"qty",q)


if __name__ == "__main__":
    main(*map(Path,sys.argv[1:]))
