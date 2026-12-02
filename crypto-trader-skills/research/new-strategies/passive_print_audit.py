"""Join public, finalized quote/trade chunks to observed passive placements.

Examine recorded quote eligibility from the versioned v1 or v2 observer. Public prints
provide evidence of market activity beyond a proposed limit. Only private
exchange fills can establish whether an account order executed.
"""
import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from passive_replay import TICKS

D = Decimal
MILLI = 1000
SECOND = 1_000_000
FIVE_MINUTES = 300 * SECOND


class Archive:
    def __init__(self, directory):
        health = json.loads((directory/"status.json").read_bytes())
        self.run = directory.name
        self.chunks = []
        self.ranges = []
        self.sessions = defaultdict(list)
        self.problems = []
        self.books = defaultdict(list)
        self.prints = defaultdict(list)
        self.book_times = {}
        active = {}
        count = 0
        latest = 0
        history = sorted(health["chunks"], key=lambda h: h["file"])
        for h in history:
            name = h["file"]
            if Path(name).name != name or not name.endswith(".jsonl.gz"):
                raise ValueError("Invalid finalized chunk name")
            start = int(name.split(".")[0]) * MILLI
            packed = (directory/name).read_bytes()
            raw = decompress(packed)
            if sha256(packed).hexdigest() != h["sha256"] or sha256(raw).hexdigest() != h["uncompressed_sha256"]:
                raise ValueError(f"Finalized chunk failed integrity checks: {name}")
            lines = raw.splitlines()
            if len(lines) != h["rows"] or not lines:
                raise ValueError("Finalized row count mismatch")
            for line in lines:
                r = json.loads(line)
                t = r["received_ms"] * MILLI
                if not start <= t < start+FIVE_MINUTES or r["observation_seq"] != count+1:
                    raise ValueError("Chunk has invalid sequence, receipt order or time bucket")
                count += 1
                latest = max(latest,t)
                kind = r["kind"]
                s = r.get("symbol")
                if kind == "book":
                    self.books[s].append((t, r["exchange_us"], r["publish_us"], r["fresh"],
                                          r["bid"], r["bid_contracts"], r["ask"], r["ask_contracts"]))
                elif kind == "trade":
                    self.prints[s].append(r)
                elif kind == "control":
                    event = r["event"]
                    if event == "subscribed":
                        for ch in r["channels"]:
                            for symbol in ch["symbols"]:
                                active.setdefault((ch["name"], symbol), t)
                    elif event == "connection_end":
                        end = min(t, r["last_message_ms"] * MILLI)
                        for key, begin in active.items():
                            if end >= begin:
                                self.sessions[key].append((begin,end))
                        active.clear()
                    elif event == "invalid_market_message":
                        self.problems.append((r["channel"],s,t,t,"invalid_frame"))
                    elif event == "book_gap":
                        self.problems.append(("ob_l1",s,r["after_ms"]*MILLI,t,"book_gap"))
            lo = max(start, health["start_ms"] * MILLI)
            hi = start + FIVE_MINUTES
            if h == history[-1] and health["terminal"]:
                hi = min(hi, latest)
            self.ranges.append((lo,hi))
            self.chunks.append({"file":name,"sha256":h["sha256"]})
        # For a live run a finalized segment ends at the UTC bucket boundary.
        # For the final partial segment shutdown/last receipt can precede that boundary.
        if self.ranges:
            for key, begin in active.items():
                self.sessions[key].append((begin,self.ranges[-1][1]))
        for bars in self.books.values():
            bars.sort(key=lambda row:row[0])
        self.book_times = {s:[row[0] for row in bars] for s,bars in self.books.items()}

    def coverage(self, symbol, channel, a, b):
        if not self.ranges:
            return ["no_finalized_chunks"]
        if a >= b:
            return ["invalid_interval"]
        reasons = []
        if a < self.ranges[0][0]:
            reasons.append("left_censored")
        if b > self.ranges[-1][1]:
            reasons.append("right_censored")
        if any(a < right[0] and b > left[1] and right[0] > left[1]
               for left,right in zip(self.ranges,self.ranges[1:])):
            reasons.append("missing_chunk_interval")
        sessions = self.sessions[channel,symbol]
        if not any(start <= a and b <= end for start,end in sessions):
            reasons.append("subscription_coverage_incomplete")
        for ch,s,lo,hi,label in self.problems:
            if ch == channel and s == symbol and lo < b and hi > a and label not in reasons:
                reasons.append(label)
        return reasons


def evidence(archive, symbol, proposal, received, expires):
    side, limit = proposal["side"], D(str(proposal["limit"]))
    tick = D(str(TICKS[symbol]))
    a = int(D(str(received))*SECOND)
    b = expires*SECOND
    gaps = archive.coverage(symbol,"trades",a,b)
    matches = []
    keys = set()
    discarded = Counter()
    for r in archive.prints[symbol]:
        receipt = r["received_ms"]*MILLI
        if not a < receipt < b:
            continue
        if (not r["fresh"] or not a < r["exchange_us"] <= r["publish_us"] < b or
                r["aggressor"] != ("sell" if side > 0 else "buy")):
            continue
        if side*(limit-D(str(r["price"]))) < tick:
            continue
        key = (("id",r["exchange_id"]) if r["exchange_id"] is not None else
               ("fingerprint",r["exchange_us"],D(str(r["price"])),D(str(r["contracts"])),r["buyer_role"]))
        if r.get("ambiguous_repeat") or key in keys:
            discarded["ambiguous_or_duplicate"] += 1
            continue
        keys.add(key)
        matches.append((r["exchange_us"],r["observation_seq"],D(str(r["contracts"])),r["received_ms"]))
    matched = D(0)
    threshold = None
    for exchange_us,seq,size,receipt_ms in sorted(matches):
        matched += size
        if matched >= 3 and threshold is None:
            threshold = exchange_us
    result = dict(symbol=symbol,side=side,limit=float(limit),placement_receipt_us=a,
                  expiry_exclusive_us=b,coverage=gaps or ["observed"],matching_prints=len(matches),
                  observed_contracts=float(matched),excluded=dict(discarded),
                  three_contract_observation=(matched>=3 if not gaps else None),
                  threshold_exchange_us=threshold,matched_event_sequences=[v[1] for v in matches])
    if threshold is not None and not gaps:
        # This is the first instant 3 contracts of market activity had traded through.
        # There is no account fill timestamp; the deadline is conditional on that proxy.
        target = threshold + 600*SECOND
        coverage = archive.coverage(symbol,"ob_l1",target-15*SECOND,target+1)
        idx = bisect_right(archive.book_times.get(symbol,[]),target)-1
        q = archive.books[symbol][idx] if idx >= 0 else None
        if (q is None or not q[3] or any(not 0 <= target-t <= 15*SECOND for t in q[:3])):
            coverage.append("no_fresh_asof_quote")
        book = {"conditional_deadline_us":target, "coverage":coverage or ["observed"]}
        if not coverage:
            price,size = q[4:6] if side>0 else q[6:8]
            book.update(side="bid" if side>0 else "ask",price=float(price),contracts=float(size),
                        enough_displayed_for_three=D(str(size))>=3,exchange_us=q[1],received_us=q[0])
        result["deadline_book"] = book
    return result


def audit(db_path, directory):
    ar = Archive(directory)
    rows = []
    eligible = Counter()
    with closing(sqlite3.connect(db_path.resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        meta = json.loads(db.execute("SELECT identity FROM metadata WHERE id=1").fetchone()[0])
        if meta["version"] not in ("round3-passive-forward-v1", "round3-passive-forward-v2") or meta["venue"] != "https://cdn-ind.testnet.deltaex.org/v2":
            raise ValueError("Unexpected forward source or venue")
        for slot,decision,placement in db.execute(
                "SELECT o.slot,o.payload,p.payload FROM observations o JOIN placements p ON o.slot=p.slot ORDER BY o.slot"):
            d,p = json.loads(decision),json.loads(placement)
            eligible["placement_rows"] += 1
            if not d["fresh"] or p["status"] != "observed":
                continue
            eligible["observed_placements"] += 1
            for name,syms in p["eligible"].items():
                for s in syms:
                    book = p["books"][s]
                    r = evidence(ar,s,d["proposals"][name][s],book["received_at"],slot+120)
                    rows.append(dict(slot=slot,rule=name,placement_book=book,**r))
    complete = sum(r["coverage"]==["observed"] for r in rows)
    return dict(schema=1,run=ar.run,finalized_chunks=ar.chunks,forward_identity=meta,counts=dict(eligible),
                eligible_proposals=len(rows),fully_observed_windows=complete,proposals=rows,
                interpretation="Strict on-time opposite-aggressor prints at least one tick through the limit. "
                    "Observed volume can include other participants. Queue, order fills and realized P&L are unknown. "
                    "Zero observed prints is conditional on this unsequenced public channel's observed coverage. "
                    "Conditional deadline book uses latest received quote at or before the three-contract threshold +10 min.")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("forward_db",type=Path)
    p.add_argument("microtape_run",type=Path)
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    report=audit(args.forward_db,args.microtape_run)
    if args.output and report["fully_observed_windows"]:
        data=json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n"
        tmp=args.output.with_name(args.output.name+".tmp")
        tmp.write_text(data,encoding="utf8",newline="\n")
        tmp.replace(args.output)
    print(json.dumps({k:report[k] for k in ("counts","eligible_proposals","fully_observed_windows")}))
