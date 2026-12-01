import csv
import gzip
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

BASE = Path(__file__).resolve().parent
DAY = 1572566400000000
HOUR = 3600_000000
EXPIRY = DAY + 8 * HOUR
END = DAY + 24 * HOUR
START = EXPIRY + 1203_000000
STEP = 3000_000
IDS = {sym: f"BSV-USD-{sym}" for sym in ("191101","191108","191115","191227")}


def iso(t):
    return datetime.fromtimestamp(t / 1_000_000, UTC).isoformat().replace("+00:00", "Z")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def rows(market, kind):
    p = BASE / f"{market}-{kind}.csv.gz"
    with gzip.open(p, "rt", newline="", encoding="ascii") as opened:
        data = list(csv.DictReader(opened))
    last = 0
    for r in data:
        event, recv = int(r["timestamp"]), int(r["local_timestamp"])
        assert r["exchange"] == "okex-futures" and r["symbol"] == market
        assert DAY <= recv < END and event <= recv and recv >= last
        last = recv
    return data, {"public_url": f"https://datasets.tardis.dev/v1/okex-futures/{kind}/2019/11/01/{market}.csv.gz",
                  "sha256": sha(p), "row_count": len(data), "compressed_bytes": p.stat().st_size,
                  "first_event_utc": iso(min(int(r["timestamp"]) for r in data)),
                  "last_event_utc": iso(max(int(r["timestamp"]) for r in data)),
                  "first_received_utc": iso(int(data[0]["local_timestamp"])),
                  "last_received_utc": iso(int(data[-1]["local_timestamp"]))}


def book_series(market, times):
    data, meta = rows(market, "quotes")
    book = {}
    i=0
    curr=None
    for t in times:
        while i<len(data) and int(data[i]["local_timestamp"]) <= t:
            curr=data[i]
            i+=1
        assert curr is not None
        bid,ask=D(curr["bid_price"]),D(curr["ask_price"])
        bq,aq=D(curr["bid_amount"]),D(curr["ask_amount"])
        assert min(bq,aq)>0 and bid>0 and ask>=bid
        assert t >= int(curr["local_timestamp"])
        book[t]={"bid": float(bid),"ask": float(ask),"bidSize":float(bq),"askSize":float(aq),
                 "receive_us":int(curr["local_timestamp"])}
    return book,meta


def main():
    catalog = json.loads((BASE / "tardis-catalog-archived.json").read_bytes())
    byid = {x["id"]: x for x in catalog["datasets"]["symbols"]}
    markets={}
    bsv_new = None
    for asset in ("BSV","BTC","ETH"):
        old, new = f"{asset}-USD-191101",f"{asset}-USD-191115"
        before, oldmeta=rows(old,"trades")
        after, newmeta=rows(new,"trades")
        first_recv=int(after[0]["local_timestamp"])
        first_event=min(int(r["timestamp"]) for r in after)
        assert abs(EXPIRY - max(int(r["timestamp"]) for r in before)) < 30_000000
        assert EXPIRY+1170_000000 < first_event < EXPIRY+1201_000000
        assert EXPIRY+1200_000000 < first_recv < START
        assert byid[new]["availableSince"] == "2019-11-01T00:00:00.000Z"
        hour_bins=sorted({int(r["timestamp"])//HOUR*HOUR for r in after})
        assert hour_bins == list(range(EXPIRY, END, HOUR))
        if asset=="BSV":
            bsv_new=after
        markets[asset]={"old_this_week":old,"post_roll_this_week":f"{asset}-USD-191108",
                        "post_roll_next_week":new,"unaffected_quarter":f"{asset}-USD-191227",
                        "archived_maturities":{s:byid[s] for s in (old,new,f"{asset}-USD-191108",f"{asset}-USD-191227")},
                        "old_trades":oldmeta,"new_trades":newmeta,"new_nonempty_hours":len(hour_bins),
                        "first_new_hour_utc":iso(hour_bins[0]),
                        "last_new_hour_utc":iso(hour_bins[-1]),
                        "minimum_hour_cut_if_forming_bar_is_included_utc":iso(hour_bins[0]+50*HOUR),
                        "minimum_hour_cut_if_only_closed_bars_utc":iso(hour_bins[0]+51*HOUR)}
    sample = list(range(START,END,STEP))
    tapes={}
    proof={}
    for role,symbol in {"this_week":IDS["191108"],"next_week":IDS["191115"],"quarter":IDS["191227"]}.items():
        tapes[role],proof[role]=book_series(symbol,sample)
    old_quotes,old_proof=rows(IDS["191101"],"quotes")
    assert len(old_quotes)>10000 and abs(EXPIRY-int(old_quotes[-1]["timestamp"]))<1_000000
    # Source allows current H1 in some hosts. Count every occupied causal H1 from the first newly issued lane.
    frames=[]
    i=0
    hours=set()
    for t in sample:
        while i<len(bsv_new) and int(bsv_new[i]["local_timestamp"])<=t:
            hours.add(int(bsv_new[i]["timestamp"])//HOUR)
            i+=1
        frames.append({"utc_us":t,"new_next_week_H1_count_including_forming":len(hours),
                       **{r:tapes[r][t] for r in tapes}})
    assert max(f["new_next_week_H1_count_including_forming"] for f in frames)==16
    json_file=BASE/"rollover-frames.json"
    json_file.write_text(json.dumps(frames,separators=(",",":"))+"\n",encoding="utf-8",newline="\n")
    old_mark = D(str(tapes["this_week"][sample[0]]["bid"]))
    end_mark = D(str(tapes["this_week"][sample[-1]]["bid"]))
    low = min(D(str(x["bid"])) for x in tapes["this_week"].values())
    high = max(D(str(x["bid"])) for x in tapes["this_week"].values())
    witness={"date":"2019-11-01","first_poll_utc":iso(sample[0]),"last_poll_utc":iso(sample[-1]),
             "poll_interval_ms":3000,"poll_count":len(frames),"official_expiry_rule_timestamp_utc":iso(EXPIRY),
             "raw_dated_markets":markets,
             "data_shape": {"pre_roll_BSV_old_quote_archive":old_proof,"post_roll_BSV_role_quote_archives":proof,
                            "frames_sha256":sha(json_file),"catalog_sha256":sha(BASE/"tardis-catalog-archived.json")},
             "surviving_BSV_weekly_reference": {"market":IDS["191108"],"first_and_last_displayed_bid_usd":[str(old_mark),str(end_mark)],
                                                  "sampled_bid_extrema_usd":[str(low),str(high)],
                                                  "confirmed_position_or_profit":False}}
    (BASE/"rollover-market.json").write_text(json.dumps(witness,ensure_ascii=False,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(f"{len(frames)} causal book polls, new next-week at most 16 H1 buckets. BSV old lane quote/archive and BTC ETH expiry signed evidence verified.")


if __name__ == "__main__":
    main()
