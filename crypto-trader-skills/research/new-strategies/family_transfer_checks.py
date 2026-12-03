"""Build a portable public-input extract and verify the strategy using separate arithmetic."""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from math import isclose
from pathlib import Path
import gzip
import json
import sys

HERE = Path(__file__).resolve().parent
PACK = HERE / "family_transfer_evidence.json.gz"
COINS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")


def pack():
    from family_transfer import BLOCKS, HISTORY, PRODUCTS, merged
    products = json.loads(PRODUCTS.read_bytes())["products"]
    data = {"units": [float(Decimal(products[s]["contract_value"]) * 3) for s in COINS],
            "ticks": {s:float(products[s]["tick_size"]) for s in COINS}, "blocks": {}}
    outcomes = json.loads((HERE / "family_transfer_history.json").read_bytes())
    for name in HISTORY:
        a, b = BLOCKS[name]
        tapes = merged(name)
        evidence = {}
        for sym in COINS:
            marks = tapes["MARK:" + sym]
            chunks = {}
            for ts, bar in marks.items():
                chunks.setdefault(ts // 1800 * 1800, []).append(bar)
            halves = []
            for ts, group in sorted(chunks.items()):
                if len(group) != 30:
                    continue
                assert {m["time"] for m in group} == set(range(ts, ts + 1800, 60))
                halves.append([ts, max(m["high"] for m in group), min(m["low"] for m in group), marks[ts+1740]["close"]])
            features = [[t, marks[t]["close"]] for t in sorted(marks) if t % 300 == 180 and a-120 <= t < b]
            at_events = {m["t"]+offset for m in outcomes[name]["events"] for offset in range(-60, 601, 60)}
            def selected(series):
                return [[t]+[series[t][k] for k in ("open","high","low","close","volume")]
                        for t in sorted(at_events) if t in series]
            evidence[sym] = dict(halves=halves, embargoed=features, trades=selected(tapes[sym]), marks=selected(marks))
        data["blocks"][name] = dict(start=a, end=b, coins=evidence)
    encoded=json.dumps(data,separators=(",",":"),sort_keys=True,allow_nan=False).encode()
    PACK.write_bytes(gzip.compress(encoded,mtime=0))


def near(x,y):
    assert isclose(x,y,rel_tol=1e-9,abs_tol=1e-9), (x,y)


def verify():
    data=json.loads(gzip.decompress(PACK.read_bytes()))
    saved=json.loads((HERE/"family_transfer_history.json").read_bytes())
    checks={}
    qty=dict(zip(COINS,data["units"]))
    for name,dep in data["blocks"].items():
        half={s:{ts:(hi,lo,c) for ts,hi,lo,c in dep["coins"][s]["halves"]} for s in COINS}
        latest={s:dict(dep["coins"][s]["embargoed"]) for s in COINS}
        tape={s:{key:{row[0]:row[1:] for row in dep["coins"][s][key]} for key in ("trades","marks")} for s in COINS}
        ref=saved[name]; events={v["t"]:v for v in ref["events"]}
        counts=Counter(); saw=set(); shortfall=None
        for t in range(dep["start"],dep["end"]-600,300):
            if not 0<t%3600<3000:continue
            counts["scheduled"]+=1
            end=(t-60)-(t-60)%1800
            score={}; move={}; price={}
            for s in COINS:
                rows=[half[s][ts] for ts in range(end-23400,end,1800)]
                true_ranges=[max(h,prev[2])-min(l,prev[2]) for prev,(h,l,_) in zip(rows,rows[1:])]
                move[s]=sum(true_ranges)/12
                price[s]=latest[s][t-120]
                score[s]=(12*price[s]-sum(x[2] for x in rows[1:]))/(12*move[s])
            left,right=sorted(score.values())[1:3]
            midpoint=(left+right)/2
            if left==right:kind="tie"
            elif max(abs(v-midpoint) for v in score.values())<=2.03904:kind="inside_band"
            elif sum(abs(v-midpoint)*move[s]*qty[s] for s,v in score.items())/3 <= sum(price[s]*qty[s] for s in COINS)*.00178:kind="below_cost"
            else:kind="signal"
            counts[kind]+=1
            if kind!="signal":continue
            saw.add(t); event=events[t]
            sides={s:1 if v<=left else -1 for s,v in score.items()}
            assert sides==event["sides"]
            for k,dirs in (("candidate",sides),("long",dict.fromkeys(COINS,1)),("mirror",{s:-v for s,v in sides.items()})):
                net=0
                for s in COINS:
                    p,q=(tape[s]["marks"][tt][0] for tt in (t,t+600))
                    net+=(dirs[s]*(q-p)-.00089*(p+q))*qty[s]
                near(net,event["marks"][k])
            if event["status"]=="settled":
                gross=fee=drag=0
                for s,side in sides.items():
                    leg=event["models"]["candidate"]["legs"][s]
                    assert leg["reason"]=="deadline" and leg["exit_evidence_clock"]==t+600
                    entry=tape[s]["trades"][t]; exitbar=tape[s]["trades"][t+600]
                    assert entry[4]>0 and exitbar[4]>0
                    a=entry[0]; b=exitbar[0]
                    tick=data["ticks"][s]
                    # No event got close enough for tick rounding to affect the trigger.
                    for ts in range(t,t+600,60):
                        hi,lo=tape[s]["marks"][ts][1:3]
                        assert hi<a*(1+(.02 if side>0 else .01))-tick
                        assert lo>a*(1-(.01 if side>0 else .02))+tick
                    near(a,leg["entry"]);near(b,leg["exit"])
                    gross+=side*(b-a)*qty[s];fee+=(a+b)*qty[s]*.00059;drag+=(a+b)*qty[s]*.00030
                    if s=="ETHUSD" and abs(b-a)>300:
                        shortfall=dict(entry=a,exit=b,exit_mark=tape[s]["marks"][t+600][0],exit_candle=exitbar)
                for k,v in (("gross",gross),("fee",fee),("drag",drag),("net",gross-fee-drag),("stress",gross-1.5*(fee+drag))):
                    near(v,event["models"]["candidate"][k])
        assert saw==set(events) and all(ref["counts"][k]==v for k,v in counts.items())
        checks[name]=dict(counts=counts,trade_mark_divergence=shortfall)
    book_result=json.loads((HERE/"family_transfer_books.json").read_bytes())
    book_counts=Counter()
    for event in book_result["events"]:
        assert event["rule"]=="inside_band" and event["sides"] is None
        book_counts["clocks"]+=1
        complete={}
        for phase in ("entry","deadline"):
            observed=event[phase+"_books"]
            assert set(observed)==set(COINS)
            complete[phase]=all(v["reason"] is None for v in observed.values())
            for v in observed.values():
                if v["reason"] is None:
                    assert 0<float(v["bid"])<float(v["ask"]) and min(float(v["bid_contracts"]),float(v["ask_contracts"]))>=3
                    assert all(0<=v[k]<=3000 for k in ("receipt_age_ms","exchange_age_ms","publish_age_ms"))
            book_counts["complete_"+phase]+=int(complete[phase])
        book_counts["complete_pair"]+=int(all(complete.values()))
    assert len({r["t"] for r in book_result["events"]})==len(book_result["events"])
    assert all(book_result["counts"][k]==v for k,v in book_counts.items())
    return dict(archive_sha256=sha256(PACK.read_bytes()).hexdigest(),reconstruction=checks,book_counts=book_counts)


if __name__=="__main__":
    if "--pack" in sys.argv:pack()
    print(json.dumps(verify(),indent=2))
