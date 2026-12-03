"""Side-effect-free replay of early quote retention on original sealed sessions."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json

import multiday_quotes_observer as observer
from multiday_quotes_score import grade, prepared, seal_valid


ROSTERS = ("flexible", "fixed")
PROTOCOL_LF_SHA256 = "2b6f2b3fa47e226a919c1081ecda361fcc392d3ba2f3a96c8053ca7710bc228f"
TIMINGS = {
    "together_plus_1": (1, 1, 1, 1),
    "together_plus_4": (4, 4, 4, 4),
    "staggered_to_4": (1, 2, 3, 4),
}


def score_timings(name, entry, offer, terms, phases):
    roster = sorted(offer[name]["roster"])
    outcomes = {}
    for label, offsets in TIMINGS.items():
        missing = {offset: phases[offset][1] for offset in set(offsets) if phases[offset][0] is None}
        if missing:
            outcomes[label] = dict(status="missing", reasons=missing)
            continue
        mixed = {symbol: phases[offset][0][symbol] for symbol, offset in zip(roster, offsets, strict=True)}
        result = grade(name, entry, offer, None, True, (mixed, None), (None, "retention_only"), terms)
        if result["stage"] == "exit":
            outcomes[label] = dict(status="pass", risk=result["entry_risk"])
        else:
            outcomes[label] = {k: result[k] for k in ("status", "reason", "reasons", "issues") if k in result}
    return outcomes


def analyze_session(pack, rows):
    original = observer.replay(pack, rows)
    arms = {}
    for label, early in original["arms"].items():
        entry = early["entry"]
        cut = entry - 10
        raw = pack["arms"][label]
        witness = raw.get("witness")
        probe = (raw["frames"].get(str(cut)) or {}).get("probe")
        registration = pack["registration"]
        valid = bool(registration and witness and seal_valid(witness, raw.get("seal"), probe, registration["reference"], entry))
        offer = witness.get("offer") if valid else None
        terms = pack["catalog"]["products"] if pack["catalog"] else None
        record = dict(entry=entry, selection=cut)
        arms[label] = record
        cuts = {}
        if offer and terms and any(offer[name] for name in ROSTERS):
            cuts = {offset: prepared(rows, cut + offset, probe, registration["reference"], probe_cut=cut)
                    for offset in range(1, 5)}
        for name in ROSTERS:
            previous = early[name]
            if not offer or not terms or not offer[name]:
                state = "no_selection" if previous["stage"] == "selection" and previous["measured"] else "missing"
                record[name] = dict(status=state, original_stage=previous["stage"], reason=previous["reason"])
                continue
            record[name] = dict(status="compared", roster=offer[name]["roster"], sides=offer[name]["sides"],
                                timings=score_timings(name, entry, offer, terms, cuts))
    return arms


def missing_session(session, why):
    return {label: dict(entry=entry, selection=entry-10,
                        **{name: dict(status="missing", reason=why) for name in ROSTERS})
            for label, entry in observer.manifest(session).items()}


def session_rows(session):
    folder = observer.path(session)
    if not ((folder / "inputs.json.gz").is_file() and (folder / "wire.jsonl.gz").is_file()):
        return dict(session=session, evidence=None, arms=missing_session(session, "sealed_session_unavailable"))
    try:
        pack, rows, receipt = observer.read_sealed_bundle(session)
        arms = analyze_session(pack, rows)
    except (OSError, EOFError, ValueError, KeyError, TypeError):
        return dict(session=session, evidence=None, arms=missing_session(session, "sealed_session_invalid"))
    return dict(session=session, evidence=receipt, arms=arms)


def aggregate(sessions, name):
    counts = {arm: Counter() for arm in TIMINGS}
    pairs = Counter()
    by_date = Counter()
    by_hour = Counter()
    by_session = Counter()
    for session in sessions:
        for arm in session["arms"].values():
            row = arm[name]
            status = {}
            for label in TIMINGS:
                state = row["timings"][label]["status"] if row["status"] == "compared" else row["status"]
                counts[label][state] += 1
                status[label] = state
            together = status["together_plus_4"]
            serial = status["staggered_to_4"]
            if not {together, serial} <= {"pass", "veto"}:
                continue
            pairs[f"{together}/{serial}"] += 1
            clock = datetime.fromtimestamp(arm["entry"], timezone.utc)
            by_date[clock.date().isoformat()] += 1
            by_hour[str(clock.hour)] += 1
            by_session[str(session["session"])] += 1
    enough = pairs.total() >= 6 and len(by_date) >= 3
    benefit = pairs["pass/veto"] - pairs["veto/pass"]
    verdict = "prefer_together" if enough and benefit >= 2 else "preference_unproved" if enough else "indeterminate"
    return dict(counts={k: dict(v) for k, v in counts.items()}, pairs=dict(pairs), shared_dates=dict(by_date),
                shared_hours=dict(by_hour), shared_sessions=dict(by_session), verdict=verdict)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=int, choices=range(1, 9), help="Omit to read every registered session.")
    args = parser.parse_args()
    protocol = observer.ROOT / "multiday_quote_retention_protocol.md"
    protocol_digest = sha256(observer.lf(protocol)).hexdigest()
    if protocol_digest != PROTOCOL_LF_SHA256:
        raise ValueError("Quote retention registration changed")
    ids = [args.session] if args.session is not None else range(1, 9)
    sessions = [session_rows(session) for session in ids]
    output = dict(protocol_lf_sha256=protocol_digest, sessions=sessions, orders=0,
                  account_pnl=None, aggregates={name: aggregate(sessions, name) for name in ROSTERS})
    print(json.dumps(output, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
