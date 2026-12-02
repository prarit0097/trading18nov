"""Collect and score fixed May, June and July Delta trade/mark inputs."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

from collect import collect, utc

BLOCKS = tuple((month, f"2026-{i:02}-01", f"2026-{i:02}-16")
               for month, i in (("may", 5), ("june", 6), ("july", 7)))
PAIRS = dict(BTCUSD="ETHUSD", ETHUSD="BTCUSD", SOLUSD="XRPUSD", XRPUSD="SOLUSD")
UNITS = dict(BTCUSD=.003, ETHUSD=.03, SOLUSD=3, XRPUSD=3)
SERIES = (*PAIRS, *("MARK:" + s for s in PAIRS))


def evaluate(path, output):
    import absorption
    import basis_rules
    import mark_lead
    from replay import screen, summarize, valid

    rules = (absorption, basis_rules, mark_lead)
    result = {"input_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "rule_sha256": {r.__name__: hashlib.sha256(Path(r.__file__).read_bytes()).hexdigest()
                              for r in rules}, "blocks": {}}
    tape = json.loads(gzip.decompress(path.read_bytes()))
    for block, left, right in BLOCKS:
        first, end = utc(left), utc(right)
        series = {}
        for sym in SERIES:
            rows = tape[block][sym]
            # Mark series has no trade volume. Preserve volumes on traded instruments.
            normalized = [dict(row, volume=row.get("volume") or 0) if sym.startswith("MARK:") else row
                          for row in rows]
            series[sym] = {r["time"]: r for r in normalized}
            if len(series[sym]) != len(rows) or any(r["time"] % 300 or not valid(r) for r in normalized):
                raise ValueError(f"Invalid {block} {sym} bars")
        records = {"coverage": {s: sum(first <= t < end for t in bars) for s, bars in series.items()},
                   "rules": {}}
        for rule in rules:
            record = screen(rule, rule.LOOKBACK, series, first, end, pairs=PAIRS.items(),
                            units=UNITS, with_marks=True, attempts=6)
            record["coins"] = {s: summarize([r for r in record["fills"] if r["symbol"] == s],
                                              first, end, attempts=6) for s in PAIRS}
            records["rules"][rule.__name__] = record
            metrics = record["summary"]
            print(block, rule.__name__, metrics["trades"], metrics["wins"],
                  round(metrics["net_usd"], 5), round(metrics["stress_net_usd"], 5), record["passes"])
        result["blocks"][block] = records
    output.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("collect", "replay"))
    parser.add_argument("capture", type=Path)
    parser.add_argument("--output", type=Path, default=Path("round2.json"))
    args = parser.parse_args()
    if args.action == "collect":
        collect(args.capture, BLOCKS, SERIES)
    else:
        evaluate(args.capture, args.output)
