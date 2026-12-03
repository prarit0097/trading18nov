"""Verify signal, delay, protective levels and dollars for every stand-alone early exit."""
import json
import gzip
from collections import Counter
from decimal import Decimal as D
from pathlib import Path

ROOT=Path(__file__).resolve().parent


def main():
    archive=json.loads(gzip.decompress((ROOT/"account_edge_evidence.json.gz").read_bytes()))
    original=json.loads((ROOT/"account_edge_history.json").read_bytes())["blocks"]
    results=json.loads((ROOT/"basket_lock_results.json").read_bytes())["blocks"]
    counts=Counter()
    for month,record in results.items():
        by_t={e["t"]:e for e in original[month]["events"]}
        raw=archive["blocks"][month]["coins"]
        series={s:{name:{r[0]:r for r in coin[name]} for name in ("trades","marks")} for s,coin in raw.items()}
        for out in record["standalone"]["events"]:
            if "result" not in out:continue
            t=out["t"]
            base=by_t[t]["standalone"]
            sides=by_t[t]["sides"]
            units={s:D(str(v)) for s,v in archive["units"].items()}
            start={s:D(str(v)) for s,v in base["prices"].items()}
            turnover=sum(start[s]*units[s] for s in start)
            mark_trigger=None
            for n in range(8):
                stamp=t+n*60
                bars={s:series[s]["marks"].get(stamp) for s in start}
                if None in bars.values():break
                # Rebuild conservative grid rounding in decimal tick space.
                breach=False
                for s,r in bars.items():
                    price=start[s]; side=sides[s]; tick=D(str(archive["ticks"][s]))
                    stop=(price*(1-side*D(".01"))/tick).to_integral_value(rounding="ROUND_CEILING" if side<0 else "ROUND_FLOOR")*tick
                    target=(price*(1+side*D(".02"))/tick).to_integral_value(rounding="ROUND_CEILING" if side>0 else "ROUND_FLOOR")*tick
                    if D(str(r[3]))<=min(stop,target) or D(str(r[2]))>=max(stop,target):breach=True
                if breach:break
                closes={s:D(str(r[4])) for s,r in bars.items()}
                net=sum(units[s]*(sides[s]*(closes[s]-start[s])-(start[s]+closes[s])*D(".00089")) for s in start)
                if net>turnover*D(".00089"):
                    mark_trigger=stamp+60
                    break
            assert (out["trigger"]["known_after"] if out["trigger"] else None)==mark_trigger
            if out["status"]=="early_exit_price_unknown":
                assert any(not series[s]["trades"].get(mark_trigger+60) or series[s]["trades"][mark_trigger+60][5]<3 for s in series)
            if out["status"]=="early_exit":
                stamp=mark_trigger+60
                amount=D(0)
                for s in start:
                    bar=series[s]["trades"][stamp]
                    assert stamp<t+600 and bar[5]>=3
                    assert out["result"]["legs"][s]["exit_evidence_clock"]==stamp
                    end=D(str(bar[1]))
                    amount+=units[s]*(sides[s]*(end-start[s])-(end+start[s])*D(".00089"))
                assert abs(amount-D(str(out["result"]["net"])))<D(".00000001")
            counts[out["status"]]+=1
    print("Verified entry-linked early-exit decisions",dict(counts))


if __name__=="__main__":
    main()
