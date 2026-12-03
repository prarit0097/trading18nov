"""Count public testnet trade-and-mark availability following an embargoed volume observation."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from tape_calendar_coverage import SYMBOLS, collect, epoch

ROOT = Path(__file__).resolve().parent
BLOCKS = ("2026-07-11", "2026-08-11", "2026-11-11", "2026-11-22")


def classify(values):
    values = list(values)
    return "no" if False in values else "unknown" if None in values else "yes"


def run():
    pins, markets, _ = collect()
    tape = markets["demo"]
    reference = json.loads((ROOT/"tape_calendar_coverage.json").read_bytes())
    assert pins == reference["source_sha256"]
    out = {}
    for begin in BLOCKS:
        crossed, stages, failed = Counter(), Counter(), Counter()
        daily = defaultdict(Counter)
        for t in range(epoch(begin), epoch(begin)+10*86400, 300):
            if t//60 % 60 not in (5,20,35):
                continue
            def trade(offset):
                return classify(tape[s].get(t+offset) for s in SYMBOLS)
            previous, entry, deadline = (trade(offset) for offset in (-120,0,600))
            marks = classify(tape["MARK:"+s].get(t+m*60) for s in SYMBOLS for m in range(10))
            values = (entry,deadline,marks)
            target = "no" if "no" in values else "unknown" if "unknown" in values else "yes"
            key = previous + "/" + target
            crossed[key] += 1
            daily[t//86400][key] += 1
            stages["entry/"+entry] += 1
            if entry == "yes":
                stages["exit_given_entry/"+deadline] += 1
                if deadline != "yes":
                    failed[",".join(s for s in SYMBOLS if not tape[s].get(t+600))] += 1
                else:
                    stages["marks_given_both/"+marks] += 1
        days = Counter()
        for c in daily.values():
            active = c["yes/yes"]+c["yes/no"]
            inactive = c["no/yes"]+c["no/no"]
            if active and inactive:
                left, right = c["yes/yes"]*inactive, c["no/yes"]*active
                days["higher" if left>right else "lower" if left<right else "equal"] += 1
        assert sum(crossed.values())==720 and len(daily)==10
        assert stages["exit_given_entry/yes"] == reference["summary"][begin]["demo_trade_pairs"]
        out[begin] = dict(cross=dict(crossed), stages=dict(stages), daily_comparison=dict(days), exclusive_exit_failures=dict(failed))
    return dict(blocks=out, mask_references=pins,
                source_inventory_sha256=sha256((ROOT/"tape_calendar_coverage.json").read_bytes()).hexdigest(),
                protocol_lf_sha256=sha256((ROOT/"coverage_lag_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest())


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    result = run()
    output = ROOT/"coverage_lag_results.json"
    if parser.parse_args().write:
        output.write_text(json.dumps(result,sort_keys=True,indent=2)+"\n",encoding="utf8")
    assert result == json.loads(output.read_bytes())
    print({k:v["cross"] for k,v in result["blocks"].items()})
