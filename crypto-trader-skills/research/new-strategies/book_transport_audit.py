"""Pair public quote ages at original R6 decision times using integrity-checked local tapes."""
from bisect import bisect_left
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

from executable_ceiling import AGE, SYMBOLS, US, micros
from passive_print_audit import Archive
from round6_live_status import check

ROOT = Path("F:/Trade-research-scratch/triad-forward")
REST = Path("F:/codex-temp")
DECEMBER_2 = REST / "round6-live-forward-20261203"
DECEMBER_3 = REST / "resumed-forward-20261203-window2"
MAX_LOCAL_MILLIS = 1000
SOURCE = "wss://socket-ind-pub.testnet.deltaex.org"


def output_clock(slot):
    return datetime.fromtimestamp(slot, timezone.utc).isoformat()


def candidate_run(folder, slot):
    if folder == DECEMBER_2:
        name = "run-1796239693917-5572" if slot == 1796243400 else "run-1796243599657-3008"
        return ROOT / "microtape" / name
    if slot < 1796261700:  # 01:35 UTC on December 3
        return ROOT / "microrep_20261203" / "run-1796258621387-7892"
    eligible = list((ROOT / "book_transport_extension").glob("run-*/status.json"))
    if len(eligible) > 1:
        raise ValueError("Ambiguous extension registration")
    return eligible[0].parent if eligible else None


def fields(exchange, receipt, publication, bid, ask, size_bid, size_ask, decision):
    if not 0 < exchange <= publication <= receipt <= decision:
        return dict(eligible=False, reason="invalid_chronology",
                    exchange_after_publication_us=max(0, exchange-publication),
                    publication_after_local_receipt_us=max(0, publication-receipt))
    age = decision - exchange
    depth = min(Decimal(str(size_bid)), Decimal(str(size_ask)))
    good = 0 < Decimal(str(bid)) < Decimal(str(ask)) and depth >= 3
    return dict(eligible=bool(decision - receipt <= AGE and age <= AGE and good),
                exchange_age_ms=round(age / 1000, 3), receipt_age_ms=round((decision - receipt) / 1000, 3))


def native(archive, symbol, clock):
    # (t-1ms,t] cannot be fully ordered using local millisecond timestamps.
    millisecond_start = clock // MAX_LOCAL_MILLIS * MAX_LOCAL_MILLIS
    times = archive.book_times.get(symbol, [])
    index = bisect_left(times, millisecond_start)
    if index < len(times) and times[index] == millisecond_start:
        return dict(eligible=None, reason="same_local_millisecond_as_decision")
    reasons = archive.coverage(symbol, "ob_l1", clock - AGE, clock)
    if reasons:
        return dict(eligible=None, reason=reasons[0])
    if index < 1:
        return dict(eligible=False, reason="no_prior_book_in_observed_period")
    index -= 1
    receipt, exchange, publication, _, bid, bs, ask, az = archive.books[symbol][index]
    if index and times[index - 1] == receipt:
        return dict(eligible=None, reason="ambiguous_latest_receipt")
    if receipt >= clock - AGE and archive.coverage(symbol, "ob_l1", receipt, clock):
        return dict(eligible=None, reason="broken_quote_continuity")
    return fields(exchange, receipt, publication, bid, ask, bs, az, clock)


def window(folder):
    manifest = (folder / "schedule.json").read_bytes()
    schedule = json.loads(manifest)
    rows, sources, archives = [], {}, {}
    for slot in range(schedule["first"], schedule["last"] + 1, 300):
        row = dict(slot_utc=output_clock(slot))
        rows.append(row)
        path = folder / f"{slot}.json"
        if not path.is_file():
            row["status"] = "no_rest_receipt_yet"
            continue
        payload = path.read_bytes()
        raw = json.loads(payload)
        if raw["slot"] != slot:
            raise ValueError("Different clock")
        row["rest_sha256"] = sha256(payload).hexdigest()
        if "external" not in raw or set(raw["books"]) != set(SYMBOLS):
            row["status"] = "incomplete_rest"
            continue
        check(raw)
        clock = micros(raw["observed_at"])
        row["decision_us"] = clock
        row["original_divergence_signal"] = bool(raw["findings"]["large_trader_divergence"]["sides"])
        directory = candidate_run(folder, slot)
        if not directory or not (directory / "status.json").is_file():
            row["status"] = "no_registered_native_tape"
            continue
        if directory not in archives:
            status = json.loads((directory / "status.json").read_bytes())
            if status["source"] != SOURCE or "ob_l1" not in status["channels"]:
                raise ValueError("Unexpected tape")
            tape = Archive(directory)
            sources[directory.name] = tape.chunks
            archives[directory] = tape
        archive = archives[directory]
        row["archive"] = directory.name
        row["symbols"] = {}
        for symbol in SYMBOLS:
            q = raw["books"][symbol]
            exchange = micros(q["exchange_at"])
            rest = fields(exchange, micros(q["received_at"]), exchange, q["bid"], q["ask"],
                          q["bid_contracts"], q["ask_contracts"], clock)
            ws = native(archive, symbol, clock)
            row["symbols"][symbol] = dict(rest=rest, ws=ws)
        paired = all(v["ws"]["eligible"] is not None for v in row["symbols"].values())
        row["status"] = "matched" if paired else "native_incomplete"
    matched = [r for r in rows if r["status"] == "matched"]
    modes = ("rest", "ws")
    totals = {}
    for mode in modes:
        totals[mode] = dict(all_four_eligible=sum(all(v[mode]["eligible"] for v in r["symbols"].values())
                                                  for r in matched), per_symbol={})
        for symbol in SYMBOLS:
            data = [r["symbols"][symbol][mode] for r in matched]
            ages = [o["exchange_age_ms"] for o in data if "exchange_age_ms" in o]
            totals[mode]["per_symbol"][symbol] = dict(eligible=sum(v["eligible"] for v in data),
                    age_sample=len(ages), median_exchange_age_ms=round(median(ages),3) if ages else None)
    return dict(schedule_sha256=sha256(manifest).hexdigest(), scheduled=len(rows), matched=len(matched),
                statuses=dict(Counter(r["status"] for r in rows)), paired=totals, ws_chunks=sources, rows=rows)


if __name__ == "__main__":
    result = {"original": window(DECEMBER_2), "replication": window(DECEMBER_3)}
    target = Path(__file__).with_name("book_transport_results.json")
    target.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8")
    for name, data in result.items():
        print(name, data["statuses"], data["paired"])
