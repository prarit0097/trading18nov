"""Audit the 36 pre-London R6 receipts against actual frozen code, without a broker."""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

import round6_live
from math import log
from statistics import median

from ioc_pilot import RULE, registration
from round6_enrollment import SOURCES, WINDOWS, registered_directory
from round6_rules import UNITS, propose


ROOT=Path(__file__).resolve().parent
PACK=ROOT/'r6_handoff_readiness_source.json.gz'
RESULT=ROOT/'r6_handoff_readiness_results.json'


def completed_window(first, receipts):
    ages, signal, eth = Counter(), Counter(), Counter()
    delays, assembly, hashes = [], [], []
    for slot in range(first, first + 5400, 300):
        raw = receipts[str(slot)].encode()
        r = json.loads(raw)
        hashes.append(sha256(raw).hexdigest())
        assert r["slot"] == slot and "incomplete_or_stale_delta_books" in r["reasons"]
        assert r["findings"][RULE]["status"] == "no_signal"
        assert r["orders"] == r["real_fills"] == 0
        assert all(urlsplit(x["url"]).netloc == "fapi.binance.com" for x in r["external"]["receipts"].values())
        for item in r["external"]["receipts"].values():
            assert round6_live.digest(item["rows"]) == item["rows_sha256"]
        f = r["external"]["features"]
        assert round6_live.digest([f, r["history"], r["products"], r["books"]]) == r["market_input_sha256"]
        for sym,features in f.items():
            assembled={t:dict(time=t) for t in range(slot-2400,slot-300,300)}
            for name in round6_live.PATHS:
                src=r["external"]["receipts"][sym+"/"+name]
                for timestamp,values in round6_live.decode(name,sym,src,slot-2400,7).items():
                    assert round6_live.digest(values)==r["external"]["fingerprints"][f"{sym}/{name}/{timestamp}"]
                    assembled[timestamp].update(values)
            assert features==list(assembled.values())
        p = {s: bars[-1]["close"] for s, bars in r["history"].items()}
        assert set(f) == set(p) == set(r["books"]) == set(UNITS)
        assert propose(f, p)[RULE] is None
        notional = sum(p[s] * unit for s, unit in UNITS.items())
        activity = sum(p[s] * UNITS[s] * median(
            abs(log(f[s][j+2]["close"] / f[s][j]["close"])) for j in (0, 2, 4)
        ) for s in UNITS)
        top = {s: log(rows[-1]["top"] / rows[0]["top"]) for s,rows in f.items()}
        crowd = {s: log(rows[-1]["crowd"] / rows[0]["crowd"]) for s,rows in f.items()}
        moved = activity > .00267 * notional
        divergent = all(abs(top[s]-crowd[s]) >= .001 for s in UNITS)
        opposite = sum(top[s]*crowd[s] < 0 for s in UNITS) >= 2
        signal.update({"movement": int(moved), "four_differences": int(divergent),
                       "two_opposed": int(opposite), "direction_without_movement": int(divergent and opposite),
                       "all": int(moved and divergent and opposite)})
        at = r["observed_at"]
        delays.append(at-slot)
        for symbol, book in r["books"].items():
            begin, receipt = book["exchange_at"], book["received_at"]
            assert begin <= receipt <= at and receipt >= slot and at-receipt <= 3
            assert 0 < book["bid"] < book["ask"] and book["fresh"] == (at-begin <= 3)
            reason = ("stale_at_receipt" if receipt-begin > 3 else
                      "aged_while_waiting" if at-begin > 3 else "fresh")
            ages[reason] += 1
            if symbol == "ETHUSD":
                eth[reason] += 1
            assembly.append(at-receipt)
    return dict(first=first, clocks=18, receipt_sha256=hashes, signal=dict(signal),
                book_ages=dict(ages), eth_book_ages=dict(eth),
                median_seconds_from_book_to_decision=median(assembly),
                decision_after_slot_seconds=[min(delays), median(delays), max(delays)])


def from_original():
    schedules, receipts = {}, {}
    for i,(first,folder,_) in enumerate(WINDOWS):
        assert registered_directory(first)==folder
        schedules[str(first)]=(folder/"schedule.json").read_bytes().decode()
        if i<2:
            receipts.update({str(t):(folder/f"{t}.json").read_bytes().decode()
                             for t in range(first,first+5400,300)})
    assert len(receipts)==36
    return dict(schedules=schedules,receipts=receipts)


def audit(pack):
    assert len(pack["schedules"])==4 and len(pack["receipts"])==36
    prior, next_windows = [], []
    for i, (first, folder, digest) in enumerate(WINDOWS):
        raw=pack["schedules"][str(first)].encode()
        assert sha256(raw).hexdigest()==digest
        schedule=json.loads(raw)
        assert schedule["first"]==first and schedule["last"]==first+17*300 and schedule["slots"]==18
        assert schedule["created_at"]<first-25 and set(schedule["versions"])==SOURCES
        assert all(round6_live.file_hash(ROOT/k)==h for k,h in schedule["versions"].items())
        if i < 2:
            prior.append(completed_window(first, pack["receipts"]))
            continue
        eligible = [t for t in range(first,first+5400,300) if t%3600 and t//3600==(t+600)//3600]
        assert registration("delta-demo-local-audit",eligible[0])["slot"] == eligible[0]
        next_windows.append(dict(schedule_sha256=digest,first_clock=first,
                                 first_time_eligible=eligible[0],count_time_eligible=len(eligible)))
    return dict(original_windows=prior,upcoming_schedules=next_windows,orders_submitted=0)


if __name__=="__main__":
    if "--build-local" in sys.argv:
        pack=from_original()
        if PACK.exists():assert json.loads(gzip.decompress(PACK.read_bytes()))==pack
        else:PACK.write_bytes(gzip.compress(json.dumps(pack,separators=(",",":")).encode(),mtime=0))
    results=audit(json.loads(gzip.decompress(PACK.read_bytes())))
    results["source_sha256"]=sha256(PACK.read_bytes()).hexdigest()
    if "--save" in sys.argv:
        RESULT.write_text(json.dumps(results,sort_keys=True,indent=2)+"\n",encoding="utf8")
    assert results==json.loads(RESULT.read_bytes())
    print("36 public receipts, 4 pinned schedules and all features replayed")
