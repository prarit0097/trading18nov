"""Test the full books with four targeted official independent trade repairs."""
import json
from decimal import Decimal as D
from replay_fmz4831_r86 import ROOT, HOUR, MINUTE, aggregate, inputs, run

def main():
    print_rows=json.loads((ROOT/"fmz4831-trades-crosscheck.json").read_bytes())
    baseline=json.loads((ROOT/"fmz4831-r86-replay.json").read_bytes())
    result={}
    for market in baseline:
        h,m,b,_=inputs(market)
        touched_hour_rows=[r for r in print_rows if r["market"]==market]
        corrected_minutes=0
        for row in touched_hour_rows:
            t=row["hour_ms"]
            for ms,v in row["minute_diffs"].items():
                stamp=int(ms)
                assert t<=stamp<t+HOUR
                new=tuple(map(D,v))
                assert new!=m[stamp]
                m[stamp]=new
                corrected_minutes+=1
            b[t]=aggregate([m[s] for s in range(t,t+HOUR,MINUTE)])
            assert b[t]==tuple(map(D,row["reconstructed_prints_ohlcv"]))
        model=run(market,("individual-print-repaired",8,10,"0.05","rebuilt_1m"),h,m,b)
        primary=baseline[market]["runs"][0]["outputs"]
        assert model["outputs"]["orders"]==primary["orders"]
        assert model["outputs"]["trades"]==primary["trades"]
        assert model["outputs"]["position"]==primary["position"]
        result[market]={"corrected_minutes":corrected_minutes,"corrected_hours":len(touched_hour_rows),
                        "exact_orders_match":len(primary["orders"]),"exact_trades_match":len(primary["trades"]),
                        "exact_terminal_position_match":model["outputs"]["position"][-1],"runtime_source_sha256":model["source_sha256"]}
    (ROOT/"fmz4831-raw-repair-control.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")

if __name__=="__main__":
    main()
