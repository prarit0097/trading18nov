"""Check the sole selected December session's first quote against its recorded stop."""
import argparse
from collections import deque
import csv
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--research",type=Path,required=True)
    p.add_argument("--scratch",type=Path,required=True)
    a=p.parse_args()
    raw_index=(a.scratch/"book-inventory4925.json").read_bytes()
    raw_replay=(a.scratch/"funding-dec4925.json").read_bytes()
    inventory,replay=json.loads(raw_index),json.loads(raw_replay)
    date,=inventory["complete_untested_days"]
    assert date=="2022-12-01"==replay["date_utc"]
    run=replay["exact_source_replay"]
    assert run["stop"]["reason"]=="UnresolvedFill" and run["elapsed_polls"]==0
    order,=run["original_order_calls"]
    assert order["side"]=="SELL" and order["asset"]=="BTC"
    assert order["state"]=="unresolved_resting_or_deeper_fill"
    staged=a.research/"round64"/"spot2130"
    for coin in ("BTC","ETH"):
        path=staged/coin.lower()/"binance-quotes.csv.gz"
        expected=replay["quote_receipts"][coin]["sha256"]
        assert sha256(path.read_bytes()).hexdigest()==expected
        assert any(q["sha256"]==expected for q in inventory["staged_spot_session_receipts"][date][coin+"USDT"])
    path=staged/"btc"/"binance-quotes.csv.gz"
    last=deque(maxlen=1)
    with gzip.open(path,"rt",encoding="ascii") as stream:
        for row in csv.DictReader(stream):
            if int(row["local_timestamp"])>=order["seek_us"]:
                break
            last.append(row)
    quote,=last
    assert quote["exchange"]=="binance" and quote["symbol"]=="BTCUSDT"
    assert int(quote["timestamp"])==order["book_event_us"]<=int(quote["local_timestamp"])==order["book_receive_us"]
    assert 0<order["seek_us"]-order["book_receive_us"]<=5_000_000
    assert D(quote["bid_price"])==D(order["displayed_price"])>D(order["limit"])
    available=D(quote["bid_amount"])
    assert available==D(order["displayed_qty"])<D(order["amount"])
    assert not replay["modeled_closed_incremental_matches"] and not replay["results"]
    report={
        "strategy_id":4925,
        "coverage":[[4925,"Pending · only new staged day lacks first-order top-of-book capacity",
                     "December 1, 2022 was the sole complete untested staged 2022 Binance spot pair admitted in the archive inventory. The unchanged source at 0.25 percentage points requested a 0.00873 BTC sell. Its causal top bid showed 0.00026 BTC. The declared model censored before fills and never reached the ETH branch."]],
        "results":[],
        "inventory_sha256":sha256(raw_index).hexdigest(),
        "source_replay_sha256":sha256(raw_replay).hexdigest(),
        "verified_first_arrival_quote":quote,"requested":order,
        "unverified_remainder_btc":str(D(order["amount"])-available),
        "funding_or_fee_observations":None,
        "next_evidence_required":"Receive-timestamped executable depth or independently attributable fill support at the first BTC sell under the same declared order-arrival time, or a preselected full fresh session outside the installed January/June/December pair coverage. No deeper or partial fill is inferred."
    }
    out=(json.dumps(report,sort_keys=True,indent=2)+"\n").encode()
    (a.scratch/"december-boundary4925.json").write_bytes(out)
    print(sha256(out).hexdigest())

if __name__=="__main__":
    main()
