from datetime import date
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import runpy
import sys

prior_script, prior_data, output = map(Path, sys.argv[1:])
sys.argv = [str(prior_script), str(prior_data)]
engine = runpy.run_path(str(prior_script), run_name="__main__")
native = engine["native"]
shelves = engine["shelves"]
begin = date(2023,7,1)
terminal = date(2023,8,17)
tick = Decimal(".1")
detail = {}
for name in ("closed", "legacy"):
    rowset = shelves[(3, name)]
    upper, lower = rowset[begin]
    o, h, low, c = next(row[1:] for row in native if row[0] == begin)
    entry = upper + tick
    assert entry == Decimal("28442.10") and o >= entry
    pre = [(d, l - (rowset[d][1] - tick)) for d, _, _, l, _ in native if begin <= d < terminal]
    nearest, margin = min(pre, key=lambda x:x[1])
    assert len(pre) == (terminal-begin).days and margin > 0
    exit_price = rowset[terminal][1] - tick
    assert exit_price == Decimal("28549.90")
    low = next(row[3] for row in native if row[0]==terminal)
    assert low <= exit_price
    detail[name] = {"entry_trigger":str(entry),"opening_delivered_trade_price":str(o),
                    "exit_trigger":str(exit_price),"exit_day_low":str(low),
                    "prior_low_distance_usdt":str(margin),"closest_day":str(nearest),
                    "prior_days":len(pre)}
report = {"strategy_id":2954,"model_start":str(begin),"terminal_trigger_day":str(terminal),
          "thursday_calendar":detail,
          "daily_receipt_sha256":hashlib.sha256((prior_data/"round122-2954-first-day-screen.json").read_bytes()).hexdigest(),
          "scope":"Inclusive OHLC threshold chronology. The legacy calculation is a diagnostic; only closed weekly states are used by the selected model. Price and capacity require the signed and quote tapes."}
output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
print(detail)
