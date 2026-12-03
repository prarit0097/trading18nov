"""Reconcile all frozen R2 signals and evaluate exact-minute prices at three-contract size."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path

from collect import page, utc
import mark_lead
from replay import screen
from round2 import BLOCKS, PAIRS, UNITS


HERE=Path(__file__).resolve().parent
FEE=D(".00059")
DRAG=D(".00030")
INPUT=HERE/"marklead_liquidity_inputs.json.gz"
OUTPUT=HERE/"marklead_liquidity_results.json"
MODES=("trade_trigger","mark_trigger")


def original():
    baseline=json.loads((HERE/"round2.json").read_bytes())
    buf=(HERE/"delta-round2.json.gz").read_bytes()
    assert sha256(buf).hexdigest()==baseline["input_sha256"]
    raw=json.loads(gzip.decompress(buf))
    all_signals=[]
    for label,start,end in BLOCKS:
        series={key:{r["time"]:dict(r,_symbol=key,volume=r["volume"] or 0) for r in rows} for key,rows in raw[label].items()}
        observed=[]
        class Observer:
            @staticmethod
            def signal(bars,marks,peer,peer_marks):
                side=mark_lead.signal(bars,marks,peer,peer_marks)
                if side:
                    observed.append((bars[-1]["time"]+300,bars[-1]["_symbol"],side))
                return side
        ref=baseline["blocks"][label]["rules"]["mark_lead"]
        rerun=screen(Observer,mark_lead.LOOKBACK,series,utc(start),utc(end),pairs=PAIRS.items(),units=UNITS,with_marks=True,attempts=6)
        assert ref["fills"]==rerun["fills"] and ref["counters"]==rerun["counters"]
        assert len(observed)==ref["counters"]["signals"]
        prior={(x["entry"],x["symbol"]):x for x in ref["fills"]}
        for clock,symbol,side in observed:
            fill=prior.get((clock,symbol))
            status="settled" if fill else ("entry_unobservable" if (series[symbol].get(clock) or {}).get("volume",0)==0 else "exit_unobservable")
            all_signals.append(dict(block=label,t=clock,symbol=symbol,side=side,baseline_status=status,
                                    baseline_net=(fill["gross"]-fill["fee"]-fill["drag"] if fill else None)))
    return all_signals


def collect(signals,scratch):
    scratch.mkdir(parents=True,exist_ok=True)
    def get(item):
        s,t,r=item
        file=scratch/(s.replace(":","_")+"-"+str(t)+"-"+r+".json")
        if file.exists():
            return item,json.loads(file.read_bytes())
        _,values=page((s,t,t+660,r))
        with file.open("x",encoding="utf-8") as f:
            json.dump(values,f,separators=(",",":"),allow_nan=False)
        return item,values
    jobs=[]
    for row in signals:
        t,s=row["t"],row["symbol"]
        jobs.extend([(s,t,"1m"),("MARK:"+s,t,"1m")])
        if s in ("BTCUSD","ETHUSD"):
            jobs.append((s,t,"5s"))
    data={}
    with ThreadPoolExecutor(max_workers=3) as workers:
        for (s,t,r),rows in workers.map(get,sorted(set(jobs))):
            data[f"{s}/{t}/{r}"]=rows
    return gzip.compress(json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":")).encode(),mtime=0)


def index(rows,step,t):
    out={r["time"]:r for r in rows}
    assert len(rows)==len(out) and all(t<=i<t+660 and i%step==0 and 0<r["low"]<=min(r["open"],r["close"])<=max(r["open"],r["close"])<=r["high"] for i,r in out.items())
    return out


def pricing_capacity(bar,price):
    volume=bar["volume"]
    if volume<3:
        return "less_than_three_total"
    if not D(str(bar["low"]))<=price<=D(str(bar["high"])):
        return "price_outside_traded_range"
    if D(str(bar["low"]))==price==D(str(bar["high"])):
        return "three_at_one_reported_price"
    return "quantity_at_price_unknown"


def leg(t,trades,marks,side,symbol,mode):
    start=trades.get(t)
    if not start or start["volume"]<=0:
        return dict(status="missing_active_entry")
    entry=D(str(start["open"]))
    stop=entry*(1-D(".01")*side)
    target=entry*(1+D(".02")*side)
    part=dict(entry=float(entry),entry_volume=start["volume"],entry_volume_status=pricing_capacity(start,entry))
    reason="deadline"
    fills_at=t+600
    modeled=None
    for u in range(t,t+600,60):
        bar=(marks if mode=="mark_trigger" else trades).get(u)
        if bar is None:
            return dict(part,status="missing_trigger_minute",clock=u)
        if mode=="trade_trigger" and bar["volume"]<=0:
            continue
        op,lo,hi=[D(str(bar[k])) for k in ("open","low","high")]
        adverse,fav=(lo,hi) if side==1 else (hi,lo)
        if side*(op-stop)<=0: reason="gap_stop"
        elif side*(op-target)>=0: reason="gap_target"
        elif side*(adverse-stop)<=0: reason="stop"
        elif side*(fav-target)>=0: reason="target"
        else: continue
        part["trigger_minute"]=u
        if mode=="mark_trigger":
            fills_at=u+60
        else:
            fills_at=u
            modeled=op if reason=="gap_stop" else stop if reason=="stop" else target
        break
    b=trades.get(fills_at)
    if not b or b["volume"]<=0:
        return dict(part,status="missing_active_exit",reason=reason,clock=fills_at)
    if modeled is None:
        modeled=D(str(b["open"]))
        if reason.endswith("target"):
            modeled=min(modeled,target) if side==1 else max(modeled,target)
    qty=D(str(UNITS[symbol]))
    gross=qty*side*(modeled-entry)
    turnover=qty*(entry+modeled)
    fee,drag=turnover*FEE,turnover*DRAG
    return dict(part,status="modeled",reason=reason,exit_minute=fills_at,exit=float(modeled),
                exit_volume=b["volume"],exit_volume_status=pricing_capacity(b,modeled),gross=float(gross),
                fee=float(fee),drag=float(drag),net=float(gross-fee-drag),stress=float(gross-D("1.5")*(fee+drag)))


def totals(rows):
    return dict(count=len(rows),wins=sum(v["net"]>0 for v in rows),
                net=sum(v["net"] for v in rows) if rows else None,stress=sum(v["stress"] for v in rows) if rows else None,
                entry_lt3=sum(v["entry_volume"]<3 for v in rows),exit_lt3=sum(v["exit_volume"]<3 for v in rows),
                both_volume_at_least_three=sum(min(v["entry_volume"],v["exit_volume"])>=3 for v in rows),
                both_single_price_size=sum(v["entry_volume_status"]==v["exit_volume_status"]=="three_at_one_reported_price" for v in rows))


def score(signals,data):
    local_books=json.loads((HERE/"family_transfer_books.json").read_bytes())["sources"]
    for row in signals:
        t,s,side=row["t"],row["symbol"],row["side"]
        tr=index(data[f"{s}/{t}/1m"],60,t)
        mk=index(data[f"MARK:{s}/{t}/1m"],60,t)
        row["book_archives_at_clock"]=sum(v["start_ms"]<=t*1000<=(t+600)*1000<=v["end_ms"] for v in local_books.values())
        for name,sgn in (("candidate",side),("mirror",-side),("long",1)):
            row[name]={m:leg(t,tr,mk,sgn,s,m) for m in MODES}
        if s in ("BTCUSD","ETHUSD"):
            fine=index(data[f"{s}/{t}/5s"],5,t)
            row["five_second_rows"]=len(fine)
            row["five_second_active"]=sum(r["volume"]>0 for r in fine.values())
            exact=fine.get(t)
            row["first_5s_volume"]=exact["volume"] if exact else None
    summary={}
    for block in [v[0] for v in BLOCKS]+["all"]:
        subset=[r for r in signals if block=="all" or r["block"]==block]
        winners=[r for r in subset if r["baseline_net"] is not None and r["baseline_net"]>0]
        both=[r for r in subset if all(r["candidate"][m]["status"]=="modeled" for m in MODES)]
        a=dict(signals=len(subset),baseline_winners=len(winners),paired_models=len(both),
               fine_resolution_queries=sum("five_second_rows" in x for x in subset),
               fine_with_data=sum(bool(x.get("five_second_rows")) for x in subset))
        for m in MODES:
            outcomes=[r["candidate"][m] for r in subset];wm=[r["candidate"][m] for r in winners]
            comparison=[r for r in subset if all(r[n][m]["status"]=="modeled" for n in ("candidate","mirror","long"))]
            a[m]=dict(statuses=Counter(x["status"] for x in outcomes),available=totals([x for x in outcomes if x["status"]=="modeled"]),
                      baseline_winner_recheck=totals([x for x in wm if x["status"]=="modeled"]),
                      original_winners_unresolved=sum(x["status"]!="modeled" for x in wm),
                      paired_trigger_clocks=totals([r["candidate"][m] for r in both]),
                      matched_controls={n:totals([r[n][m] for r in comparison]) for n in ("candidate","mirror","long")})
        summary[block]=a
    return dict(candle_sha256=sha256(INPUT.read_bytes()).hexdigest(),round2_sha256=sha256((HERE/"round2.json").read_bytes()).hexdigest(),
                summary=summary, signals=signals, actual_orders=0,actual_fills=0,verified_account_pnl=None)


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("--collect",type=Path)
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    signals=original()
    if args.collect:
        raw=collect(signals,args.collect)
        if INPUT.exists() and gzip.decompress(INPUT.read_bytes())!=gzip.decompress(raw):
            raise ValueError("Existing source differs; preserve the recorded response")
        if not INPUT.exists(): INPUT.write_bytes(raw)
    result=score(signals,json.loads(gzip.decompress(INPUT.read_bytes())))
    enc=json.dumps(result,separators=(",",":"),allow_nan=False)+"\n"
    if args.write: OUTPUT.write_text(enc,encoding="utf-8")
    else: assert json.loads(OUTPUT.read_bytes())==result
    print(json.dumps(result["summary"]["all"],indent=2))
