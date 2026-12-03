"""Cross-check every BTC print signal, Delta mark and bracket result against public inputs."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING
from hashlib import sha256
import gzip
import json
from math import isclose

from btc_print_checks import FLOW, PERIODS, ROOT, classify, raw_reduction

SYMBOLS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")
FEE, DRAG = .00059, .00030
REASONS = {"missing":"missing_minutes", "missing_groups":"missing_size_group",
           "large":"large_not_persistent", "small":"small_not_opposing",
           "price":"price_disagrees", "signal":"signal"}


def match(actual, expected):
    if expected is None:
        assert actual is None
    else:
        assert isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-9), (actual, expected)


def endpoint(tape, products, t, side):
    net = 0.0
    for s in SYMBOLS:
        bars = tape["MARK:"+s]
        if t not in bars or t+600 not in bars:
            return None
        entry, exit_ = bars[t][1], bars[t+600][1]
        net += 3*float(products[s]["contract_value"])*(side*(exit_-entry)-(entry+exit_)*(FEE+DRAG))
    return net


def leg(tape, product, symbol, t, side):
    trade, mark = tape[symbol], tape["MARK:"+symbol]
    start = Decimal(str(trade[t][1]))
    tick = Decimal(product["tick_size"])
    def level(factor, up):
        return (start*factor/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR)*tick
    stop = level(1-side*Decimal(".01"), side<0)
    target = level(1+side*Decimal(".02"), side>0)
    reason, exit_at = "deadline", t+600
    for minute in range(t, t+600, 60):
        if minute not in mark:
            return "missing_trigger_minute", None
        open_, high, low = [Decimal(str(v)) for v in mark[minute][1:4]]
        adverse = low <= stop if side==1 else high >= stop
        favorable = high >= target if side==1 else low <= target
        if favorable or adverse:
            reason = "target" if favorable and (not adverse or side*(open_-target)>=0) else "stop"
            exit_at = minute+60
            break
    if exit_at not in trade or trade[exit_at][5]<=0:
        return "missing_active_deadline" if reason=="deadline" else "missing_next_active_minute", None
    if trade[exit_at][5]<3:
        return "less_than_three_exit_minute_contracts", None
    end = Decimal(str(trade[exit_at][1]))
    if reason=="target":
        end = min(end,target) if side==1 else max(end,target)
    qty = 3*Decimal(product["contract_value"])
    turnover = float((start+end)*qty)
    gross = float(side*(end-start)*qty)
    return "modeled", dict(entry=float(start),exit=float(end),reason=reason,exit_evidence_clock=exit_at,
        gross=gross,fee=turnover*FEE,drag=turnover*DRAG,net=gross-turnover*(FEE+DRAG))


def check_venue(label, pack, published, signals, products):
    src=defaultdict(dict)
    streams = pack["demo"].items() if label=="demo" else ((q["symbol"],q["rows"]) for q in pack["production"])
    for symbol, rows in streams:
        for r in rows:
            assert r[0] not in src[symbol]
            src[symbol][r[0]]=r
    events=published["events"]
    assert [(e["t"], e["sides"]) for e in events]==[(t, dict.fromkeys(SYMBOLS,s)) for t,s in signals]
    marks, book = defaultdict(list), defaultdict(list)
    pairs=defaultdict(list)
    cash=136.80
    losses=Counter()
    suspended=False
    for event, (t,side) in zip(events,signals):
        directions={"candidate":side,"long":1,"mirror":-side}
        for name, direction in directions.items():
            q=endpoint(src,products,t,direction);match(event["marks"][name],q)
            if q is not None:marks[name].append(q)
        for kind in ("standalone","account"):
            model=event[kind]
            if kind=="account" and suspended:
                assert model["status"]=="suspended"
                continue
            if any(t-60 not in src[s] or src[s][t-60][5]<=0 for s in SYMBOLS):
                assert model["status"]=="inactive_prior"
                continue
            if model["status"]=="planning_veto":
                raise AssertionError("Planning veto requires independent decision review")
            if any(t not in src[s] or src[s][t][5]<3 for s in SYMBOLS):
                assert model["status"]=="entry_insufficient"
                continue
            assert model["status"] in ("settled","unknown_exit")
            reserve=model["reserve"]
            equity=136.80 if kind=="standalone" else cash
            used=0 if kind=="standalone" else losses[(t+19800)//86400]
            assert 0<reserve["margin"]<=.8*equity+1e-9
            assert 0<reserve["planned_loss"]+used<=30+1e-9
            known=None
            eligible_models={}
            for name, direction in directions.items():
                output=model["models"][name];legs=[]
                for s in SYMBOLS:
                    status, row=leg(src,products[s],s,t,direction)
                    actual=output["legs"][s]
                    assert actual["status"]==status,(actual,status)
                    if row is not None:
                        assert row["reason"]==actual["reason"] and row["exit_evidence_clock"]==actual["exit_evidence_clock"]
                        for k in ("entry","exit","gross","fee","drag","net"):match(actual[k],row[k])
                        legs.append(row)
                has_all=len(legs)==4
                if name=="candidate":known=has_all
                if not has_all:
                    assert output["net"] is None
                    continue
                total={k:sum(r[k] for r in legs) for k in ("net","gross","fee","drag")}
                total["stress"]=total["gross"]-1.5*(total["fee"]+total["drag"])
                for k,v in total.items():match(output[k],v)
                eligible_models[name]=total
                if name=="candidate":
                    book[kind].append(total)
                    if kind=="account":
                        cash+=total["net"]
                        for r in legs:losses[(r["exit_evidence_clock"]+19800)//86400]+=max(0,-r["net"])
            assert model["status"]==("settled" if known else "unknown_exit")
            if kind=="account" and not known:suspended=True
            if known:
                for name in ("long","mirror"):
                    if name in eligible_models:
                        pairs[kind,name].append((eligible_models["candidate"]["net"],eligible_models[name]["net"]))
    for name in ("candidate","long","mirror"):
        q=marks[name];pub=published["marks"][name]
        assert len(q)==pub["n"] and sum(v>0 for v in q)==pub["wins"]
        match(pub["net"],sum(q) if q else None)
    for kind in ("standalone","account"):
        q=book[kind];pub=published[kind]
        assert pub["n"]==len(q) and pub["wins"]==sum(r["net"]>0 for r in q)
        for k in ("net","stress","gross","fee","drag"):match(pub["totals"][k],sum(r[k] for r in q) if q else None)
        for name in ("long","mirror"):
            actual=pub["paired"][name];paired=pairs[kind,name]
            assert actual["n"]==len(paired)
            for i,key in enumerate(("candidate","control")):match(actual[key],sum(x[i] for x in paired) if paired else None)
    q=book["account"];cash=peak=drawdown=0
    for r in q:
        cash+=r["net"];peak=max(peak,cash);drawdown=max(drawdown,peak-cash)
    match(published["account"]["terminal_net"],None if suspended else cash)
    match(published["account"]["terminal_dd"],None if suspended else drawdown)
    return dict(signals=len(signals),settled=len(q),suspended=suspended,
                modeled_candidate_net=sum(r["net"] for r in q) if q else None)


def main():
    raw, days = raw_reduction()
    flow=json.loads(gzip.decompress(FLOW.read_bytes()))
    expected=sha256((ROOT/"btc_print_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    assert flow["protocol"]==expected and list(days)==[d["date"] for d in flow["days"]]
    rows=[r for d in flow["days"] for r in d["minutes"]]
    assert len(rows)==len(raw) and len({r[0] for r in rows})==len(raw) and all(raw[r[0]]==r for r in rows)
    for d in flow["days"]:
        assert d["sha256"]==days[d["date"]]["sha256"] and d["records"]==days[d["date"]]["raw_rows"]
    marketfile=ROOT/"btc_print_markets.json.gz"; resultfile=ROOT/"btc_print_results.json.gz"
    markets=json.loads(gzip.decompress(marketfile.read_bytes()));result=json.loads(gzip.decompress(resultfile.read_bytes()))
    flowsha=sha256(FLOW.read_bytes()).hexdigest()
    assert markets["flow_sha256"]==result["flow_sha256"]==flowsha
    assert result["markets_sha256"]==sha256(marketfile.read_bytes()).hexdigest()
    audit=dict(protocol=expected,flow_sha256=flowsha,result_sha256=sha256(resultfile.read_bytes()).hexdigest(),
        archives=days,total_rows=sum(d["raw_rows"] for d in days.values()),minutes=len(raw),blocks={})
    for label,start in PERIODS:
        left=int(datetime.fromisoformat(start).replace(tzinfo=timezone.utc).timestamp())
        clocks=[h+off for h in range(left,left+864000,3600) for off in (300,1200,2100)]
        categories={t:classify(t,raw) for t in clocks}
        counts=Counter(REASONS[r] for r,sd in categories.values())
        signals=[(t,sd) for t,(r,sd) in categories.items() if sd]
        block=result["blocks"][label]
        assert block["long_signals"]==sum(s==1 for t,s in signals) and counts==block["reasons"]
        audit["blocks"][label]=dict(clocks=len(clocks),reasons=counts,signals=signals,
            venues={v:check_venue(v,markets["periods"][label],block[v],signals,markets[v+"_products"]) for v in ("demo","production")})
    destination=ROOT/"btc_print_checks_results.json"
    destination.write_text(json.dumps(audit,indent=2)+"\n",encoding="utf-8")
    print(audit["total_rows"],audit["minutes"],audit["blocks"])

if __name__=="__main__":main()
