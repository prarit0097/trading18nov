"""Reprice previously settled hypothetical passive entries; no order execution."""
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path

from round2 import UNITS

# Four public india_testnet products checked on 2026-12-03 IST.
# 18% loading mirrors the ledger's planning model; actual taxes/fees need fills.
MAKER_ENTRY = .0002 * 1.18
TAKER_EXIT = .0005 * 1.18
EXIT_DRAG = .0003


def evaluate(rows):
    totals = defaultdict(float)
    per_day = defaultdict(list)
    profitable = gross_wins = 0
    for r in rows:
        qty = UNITS[r["symbol"]]
        maker = qty*r["entry_price"]*MAKER_ENTRY
        taker = qty*r["exit_price"]*TAKER_EXIT
        drag = qty*r["exit_price"]*EXIT_DRAG
        net = r["gross"]-maker-taker-drag
        profitable += net > 0
        gross_wins += r["gross"] > 0
        totals["gross_usd"] += r["gross"]
        totals["entry_fee_usd"] += maker
        totals["exit_fee_usd"] += taker
        totals["exit_drag_usd"] += drag
        totals["net_usd"] += net
        totals["stressed_usd"] += r["gross"]-1.5*(maker+taker+drag)
        per_day[datetime.fromtimestamp(r["entry"],timezone.utc).date().isoformat()].append(net)
    return dict(resolved=len(rows), gross_winners=gross_wins, winners=profitable,
                win_rate=profitable/len(rows) if rows else None, trading_days=len(per_day), totals=dict(totals))


if __name__=="__main__":
    raw=json.loads(Path("passive_extension.json").read_bytes())
    out={"assumptions":{"maker_entry":MAKER_ENTRY,"taker_exit":TAKER_EXIT,"exit_drag":EXIT_DRAG,
                        "caveat":"Current published testnet rates applied to historical hypothetical trades. "
                                 "The exchange never confirmed maker fills or historical fee rates here."},"periods":{}}
    for period,b in raw["blocks"].items():
        out["periods"][period]={n:evaluate(r["fills"]) for n,r in b["rules"].items()}
    Path("fee-sensitivity.json").write_text(json.dumps(out,indent=2)+"\n",encoding="utf8")
    for k,b in out["periods"].items():
        print(k,[(n,r["winners"],round(r["totals"]["net_usd"],2)) for n,r in b.items()])
