"""Reprice only pre-existing unresolved R3 fills at the next active minute.

This is a coverage diagnostic conditional on the original entries. It neither
reopens suspended symbols nor attributes later history to a compliant time exit.
"""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path

from round2 import UNITS
from replay import DRAG, FEE


def audit(result_path, capture):
    report = json.loads(result_path.read_bytes())
    raw = json.loads(gzip.decompress(capture.read_bytes()))
    import hashlib
    if hashlib.sha256(capture.read_bytes()).hexdigest() != report["source"]["sha256"]:
        raise ValueError("Different source capture")
    output = {}
    for block, data in report["blocks"].items():
        tapes = {s:{r["time"]:r for r in rows} for s,rows in raw[block].items()}
        repairs = []
        for row in data["unresolved_exit_observations"]:
            symbol = row["symbol"]
            due = row["entry"]+600
            tape = tapes[symbol]
            if row["missing_minutes"] or row["deadline_volume"] != 0:
                repairs.append(dict(status="unobservable_path", symbol=symbol, due=due))
                continue
            for t in range(due+60, min(max(tape)+1, due+86400+1), 60):
                bar = tape.get(t)
                if bar is None:
                    repairs.append(dict(status="missing_before_next_trade", symbol=symbol, due=due))
                    break
                if bar["volume"] > 0:
                    qty, opening, price = UNITS[symbol], row["limit"], bar["open"]
                    gross = qty*row["side"]*(price-opening)
                    fees, drag = qty*(opening+price)*FEE, qty*price*DRAG
                    repairs.append(dict(status="late_trade_proxy",symbol=symbol,due=due,delay_seconds=t-due,
                                        observed_open=price,net_usd=gross-fees-drag))
                    break
            else:
                repairs.append(dict(status="no_trade_in_window",symbol=symbol,due=due))
        output[block] = dict(status_counts=dict(Counter(r["status"] for r in repairs)), observations=repairs)
    return output


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("report",type=Path)
    p.add_argument("capture",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    result=audit(a.report,a.capture)
    a.output.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    for block,v in result.items():
        ok=[x for x in v["observations"] if "net_usd" in x]
        print(block,v["status_counts"],sum(r["net_usd"] for r in ok),[r["delay_seconds"] for r in ok])
