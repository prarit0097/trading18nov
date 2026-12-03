"""Test a frozen historical nearest-day cost forecast on later periods."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from collect import utc
from next_regime import DAY, engine, simulate
from replay import day, summarize
from round7_replay import deserialize, index

ROOT = Path(__file__).resolve().parent
SYMBOLS = engine.SYMBOLS
TRAIN = [("residual_newdays_capture.json.gz", "march", "2026-03-16", 16),
         *[("delta-round2.json.gz", month, f"2026-{i:02d}-01", 15) for month, i in
           (("may",5), ("june",6), ("july",7))],
         ("round7-delta.json.gz", "august", "2026-08-01", 15)]
TEST = [("delta-basket-repeat.json.gz", month, f"2026-{i:02d}-01", 15)
        for month, i in (("october",10), ("november",11))]
COST = .00089


def clocks(start, end):
    return (t for t in range(start, end-600, 300) if t % 3600 in (300,1200,2100))


def inputs(tapes, t):
    features, prior, prices = [], {}, []
    for s in SYMBOLS:
        tape = tapes[s].get(t-300)
        marks = [tapes["MARK:"+s].get(k) for k in range(t-2100,t,300)]
        if not tape or tape["volume"] <= 0 or not all(marks):
            return None
        close = np.array([r["close"] for r in marks], dtype=float)
        if not np.isfinite(close).all() or min(close) <= 0 or not 0 < tape["close"] < float("inf"):
            return None
        moves = np.diff(np.log(close))
        features.extend((moves[-2:].sum(), moves[:4].sum(), np.abs(moves).mean()))
        prior[s], price = [tape], tape["close"]
        prices.append(price)
    return np.array(features), prior, np.array(prices)


def endpoints(tapes, t):
    rows = [[tapes["MARK:"+s].get(t+offset) for s in SYMBOLS] for offset in (0,600)]
    if not all(all(side) for side in rows):
        return None
    prices = np.array([[r["open"] for r in side] for side in rows])
    return prices if np.isfinite(prices).all() and prices.min() > 0 else None


def fit(train):
    samples, labels, times = [], [], []
    for file, label, start, days in TRAIN:
        first = utc(start)
        tapes = index(train[file][label])
        for t in clocks(first, first+DAY*days):
            raw = inputs(tapes, t)
            px = endpoints(tapes, t)
            if raw is None or px is None:
                continue
            samples.append(raw[0])
            labels.append(px[1]/px[0]-1)
            times.append(t)
    times = np.array(times)
    if (np.diff(times) <= 0).any() or max(times)+600 >= min(utc(v[2]) for v in TEST):
        raise ValueError("Training times overlap or cross test boundaries")
    features = np.array(samples)
    iqr = np.diff(np.percentile(features,[25,75],axis=0),axis=0)[0]
    scale = np.where(iqr == 0, 1, iqr)
    dates, starts = np.unique(times//DAY, return_index=True)
    groups = list(zip(starts,[*starts[1:],len(times)]))
    if len(dates) < 22:
        raise ValueError("Insufficient independent training dates")
    return features/scale, scale, np.array(labels), times, groups


def predict(model, features, notionals):
    library, scale, labels, times, groups = model
    distance = np.sum((library-features/scale)**2, axis=1)
    daily = np.array([left+int(np.argmin(distance[left:right])) for left,right in groups])
    ranking = daily[np.argsort(distance[daily],kind="stable")[:22]]
    direction = np.sign(np.median(labels[ranking[:11]],axis=0)).astype(int)
    returns = labels[ranking[11:]]
    net = (notionals*(returns*direction-(2+returns)*1.5*COST)).sum(axis=1)
    return direction, net, times[ranking]


def evaluate(model, tapes, entry, days, products, units):
    first, end = utc(entry), utc(entry)+days*DAY
    counts, votes, outcomes, unresolved, records = Counter(), Counter(), [], [], []
    diagnostics = {k:[] for k in ("all_candidates","all_long","all_reverse","selected","selected_long","selected_reverse")}
    cash, daily, busy = engine.CASH, defaultdict(Decimal), first
    for t in clocks(first, end):
        counts["scheduled"] += 1
        info = inputs(tapes,t)
        if info is None:
            counts["missing_inputs"] += 1
            continue
        features, history, references = info
        sides, validation, neighbors = predict(model,features,units*references)
        if 0 in sides:
            counts["zero_direction"] += 1
            continue
        counts["forecasts"] += 1
        wins = int((validation>0).sum())
        votes[wins] += 1
        counts["positive_validation_mean"] += int(validation.mean()>0)
        selected = wins>=6 and validation.mean()>0
        px = endpoints(tapes,t)
        if px is not None:
            move = (px[1]-px[0])*units
            fee_drag = float(np.sum((px[0]+px[1])*units)*COST)
            gross = float(move@sides)
            diagnostics["all_candidates"].append(gross-fee_drag)
            diagnostics["all_long"].append(float(move.sum())-fee_drag)
            diagnostics["all_reverse"].append(-gross-fee_drag)
            if selected:
                for key,value in (("selected",gross),("selected_long",float(move.sum())),("selected_reverse",-gross)):
                    diagnostics[key].append(value-fee_drag)
        if not selected:
            continue
        counts["signals"] += 1
        signs = {s:int(v) for s,v in zip(SYMBOLS,sides)}
        record = dict(t=t,sides=signs,training_neighbors=neighbors.tolist(),
                      stressed_validation_wins=int(sum(validation>0)),stressed_validation_mean=float(validation.mean()))
        records.append(record)
        if t<busy:
            counts["busy_or_suspended"] += 1
            continue
        loss=max(Decimal(0),-daily[day(t+19800)])
        status,row=simulate(tapes,t,products,history,signs,cash,loss)
        counts[status]+=1
        record["simulator_status"]=status
        if status in ("entry_unobservable","exit_unobservable"):
            unresolved.append(dict(t=t,status=status,details=row))
            if status=="exit_unobservable":
                busy=end
        if status!="settled":
            continue
        for leg in row["legs"]:
            net = Decimal(str(leg["gross"]))-Decimal(str(leg["fee"]))-Decimal(str(leg["drag"]))
            cash+=net
            daily[day(leg["exit"]+19800)]+=net
        busy=row["exit"]
        outcomes.append(row)
    stats=summarize(outcomes,first,end,attempts=23)
    if abs(float(cash-engine.CASH)-stats["net_usd"])>1e-7:
        raise ValueError("Portfolio did not reconcile")
    passes=(len(outcomes)>=30 and stats["trading_days"]>=10 and not unresolved and stats["net_usd"]>0
            and stats["stress_net_usd"]>0 and stats["lower_day_bootstrap_mean_usd"]>0)
    if not outcomes:
        stats={k:(v if k in ("trading_days","wins","trades") else None) for k,v in stats.items()}
    return dict(counts=dict(counts),validation_win_counts=dict(sorted(votes.items())),marks={k:dict(n=len(a),wins=sum(v>0 for v in a),
                net_usd=sum(a) if a else None) for k,a in diagnostics.items()},signals=records,
                settled=outcomes,unresolved=unresolved,stats=stats,passes=passes)


def main():
    sources={f:deserialize(ROOT/f) for f in sorted({row[0] for row in TRAIN+TEST})}
    model=fit(sources)
    products=json.loads(engine.PRODUCTS.read_bytes())["products"]
    units=np.array([3*float(products[s]["contract_value"]) for s in SYMBOLS])
    report=dict(training_rows=len(model[3]),training_dates=len(model[4]),units=units.tolist(),
                last_training_endpoint=int(model[3][-1]+600),
                source_sha256={f:sha256((ROOT/f).read_bytes()).hexdigest() for f in sources},blocks={})
    for file,label,start,days in TEST:
        result=evaluate(model,index(sources[file][label]),start,days,products,units)
        report["blocks"][label]=result
        print(label, result["counts"], result["marks"], result["stats"]["net_usd"],flush=True)
    (ROOT/"day_analogue_results.json").write_text(json.dumps(report,allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")


if __name__=="__main__":
    main()
