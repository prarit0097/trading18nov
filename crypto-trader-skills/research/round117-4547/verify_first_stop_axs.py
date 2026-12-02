"""Verify the first projected take-profit poll from signed prints and native quotes."""

import argparse
import csv
import json
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

START_MS = 1654041600000
ENTRY_MS = START_MS + 375 * 60_000 + 15_080
MINUTE = 758
PRICE_TICK = Decimal("0.01")
ENTRY_PRICE = Decimal("22.40")
THRESHOLD = ENTRY_PRICE * Decimal("1.03")
POLL_INTERVAL_MS = 3000
ROUTE_MS = 40


def time_units(stamp):
    second, fraction = stamp.decode("ascii").removesuffix("Z").split(".")
    seconds = int(datetime.fromisoformat(second).replace(tzinfo=timezone.utc).timestamp())
    return seconds * 10_000_000 + int(fraction.ljust(7,"0"))


def native_data(folder):
    manifest = json.loads((folder/"axs-stop-quotes-manifest.json").read_bytes())
    row = next(row for row in manifest if row["offset_min"]==MINUTE)
    body = (folder/row["file"]).read_bytes()
    assert len(body)==row["bytes"] and sha256(body).hexdigest()==row["sha256"]
    events = []
    for line in body.splitlines():
        assert line
        timestamp,payload = line.split(b" ",1)
        frame = json.loads(payload)
        symbol,channel = frame["stream"].split("@")
        assert symbol=="axsusdt" and channel in {"trade","bookTicker"}
        events.append((time_units(timestamp),channel,frame["data"]))
    assert all(a[0]<=b[0] for a,b in zip(events,events[1:]))
    return row,events


def signed_rows(issuer):
    raw = issuer/"trades-file.body"
    checksum = (issuer/"trades-checksum.body").read_text(encoding="ascii").split()[0]
    assert checksum==sha256(raw.read_bytes()).hexdigest()
    with ZipFile(raw) as zip_file:
        with TextIOWrapper(zip_file.open(zip_file.namelist()[0]),encoding="ascii") as stream:
            return checksum,[row for row in csv.reader(stream) if row[0].isdigit()]


def latest(events,channel,at,collector=True):
    field = "t" if channel=="trade" else "u"
    return max(((r,p) for r,c,p in events if c==channel and p["T"]<=at
                and (not collector or r<=at*10_000)),key=lambda pair:pair[1][field],default=None)


def first_trigger(events,collector):
    begin = START_MS+MINUTE*60_000
    observed = []
    for poll in range(begin,begin+60_000,POLL_INTERVAL_MS):
        selection = latest(events,"trade",poll,collector)
        if selection is None:
            continue
        received,trade = selection
        price = Decimal(trade["p"])
        observed.append({"poll_ms":poll,"price":str(price),"native_trade_id":trade["t"],
                         "venue_trade_ms":trade["T"],"collector_100ns":received})
        if price>=THRESHOLD:
            arrival = poll+ROUTE_MS
            quotes = {}
            for label,use_collector in (("collector",True),("venue",False)):
                receipt,quote = latest(events,"bookTicker",arrival,use_collector)
                quotes[label] = {
                    "bid":quote["b"],"bid_qty":quote["B"],"ask":quote["a"],"ask_qty":quote["A"],
                    "venue_ms":quote["T"],"collector_100ns":receipt,"native_update_id":quote["u"],
                }
            return {"pretrigger_polls":observed[:-1],"trigger":observed[-1],
                    "arrival_ms":arrival,"dual_clock_quotes":quotes}
    raise AssertionError("Expected a qualifying stop poll")


def main(native,issuer,target):
    receipt,events = native_data(native)
    trade_sha,rows = signed_rows(issuer)
    eligible = next(row for row in rows if int(row[5])>ENTRY_MS and Decimal(row[1])>=THRESHOLD)
    assert (int(eligible[5]),Decimal(eligible[1]))==(1654087091131,Decimal("23.08"))
    assert max(Decimal(row[1]) for row in rows if ENTRY_MS<int(row[5])<int(eligible[5]))==Decimal("23.07")
    clocks = {"collector":first_trigger(events,True),"venue":first_trigger(events,False)}
    assert clocks["collector"]["trigger"]["poll_ms"]==1654087098000
    assert clocks["venue"]["trigger"]["poll_ms"]==1654087092000
    for witness in clocks.values():
        trigger = witness["trigger"]
        assert any(int(row[3])<=trigger["native_trade_id"]<=int(row[4])
                   and Decimal(row[1])==Decimal(trigger["price"])
                   and abs(int(row[5])-trigger["venue_trade_ms"])<=100 for row in rows)
        quotes = witness["dual_clock_quotes"]
        bid = Decimal(quotes["collector"]["bid"])
        assert bid==Decimal(quotes["venue"]["bid"]) and bid % PRICE_TICK==0
    result = {
        "strategy_id":4547,
        "entry_price_assumption":str(ENTRY_PRICE),
        "entry_arrival_ms_assumption":ENTRY_MS,
        "take_profit_threshold":str(THRESHOLD),
        "first_signed_qualifying_trade":{"timestamp_ms":int(eligible[5]),"price":eligible[1],
                                         "aggregate_trade_id":int(eligible[0])},
        "native_receipt":receipt,
        "issuer_trade_archive_sha256":trade_sha,
        "trigger_scenarios":clocks,
        "scope":"The stops are market-data witnesses conditional on an existing long at the specified price. The full position, exact cutoff, partial quantity and realized cash are computed in the strategy replay.",
    }
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(sha256(target.read_bytes()).hexdigest(),clocks["collector"]["dual_clock_quotes"],
          clocks["venue"]["dual_clock_quotes"])


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("native","issuer","target"):
        parser.add_argument(name,type=Path)
    args = parser.parse_args()
    main(args.native,args.issuer,args.target)
