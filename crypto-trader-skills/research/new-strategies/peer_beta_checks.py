"""Reconstruct peer-beta forecasts from original responses and audit both accounting modes."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from math import isclose
from pathlib import Path
import argparse
import gzip
import json
import sys


COINS = ("BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD")


def exact(x):
    return D(str(x))


def load(file):
    return json.loads(gzip.decompress(file.read_bytes()))


def compare(a, b):
    if a is None or b is None:
        assert a is b, (a, b)
    else:
        assert isclose(float(a), float(b), rel_tol=1e-8, abs_tol=1e-9), (a, b)


def forecast(t, series, units):
    panel = []
    last = {}
    for start in range(t-66*60, t-2*60+1, 300):
        interval = []
        for s in COINS:
            chunk = []
            for minute in range(start, start+300, 60):
                row = series[s].get(minute)
                if row is None:
                    return "feature_missing", None, "absent_minute"
                if not row.get("volume") or row["volume"] <= 0:
                    return "feature_missing", None, "inactive_minute"
                o,h,l,c = (exact(row[k]) for k in ("open","high","low","close"))
                if not all(x.is_finite() and x>0 for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:
                    return "feature_missing", None, "invalid_price"
                chunk.append((o,c))
            last[s] = chunk[-1][1]
            interval.append((last[s] / chunk[0][0]).ln())
        panel.append(interval)
    assert len(panel)==13
    if abs(panel[-1][0]) <= D(".00178"):
        return "btc_shock_below_hurdle", None, None
    details = {}
    signs = {}
    gross = turnover = D(0)
    for i,s in enumerate(COINS):
        # Use the normal equation expressed in unscaled peer sums.
        training = [(sum(row)-row[i],row[i]) for row in panel[:-1]]
        norm = sum(a*a for a,_ in training)
        if not norm:
            return "nonpositive_response",None,None
        beta = 3 * sum(a*b for a,b in training) / norm
        if beta <= 0:
            return "nonpositive_response",None,None
        market = panel[-1][i]
        peers = (sum(panel[-1])-market)/3
        delta = market - beta*peers
        sign = (delta<0) - (delta>0)
        projected = last[s]*(-delta).exp()
        gross += units[s]*sign*(projected-last[s])
        turnover += units[s]*(projected+last[s])
        signs[s] = sign
        details[s] = dict(beta=beta,deviation=delta,market=market,peers=peers,close=last[s],projected_price=projected)
    if Counter(signs.values())!={1:2,-1:2}:
        return "relative_signs_not_balanced",None,None
    cost = turnover*D(".001335")
    return ("passes_room" if gross>cost else "room_veto"),dict(sides=signs,detail=details,gross=gross,cost=cost,passes=gross>cost),None


def run(root, cache):
    sys.path.insert(0,str(root))
    from r6_session_transport_checks import simulation
    result = load(root/"peer_beta_results.json.gz")
    products = load(root/"openlot_802_market.json.gz")["products"]
    assert result["protocol_sha256"]==sha256((root/"peer_beta_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    assert result["products_sha256"]==sha256((root/"openlot_802_market.json.gz").read_bytes()).hexdigest()
    units = {s:3*exact(products["production"][s]["contract_value"]) for s in COINS}
    assert result["account_orders"]==0 and result["account_pnl"] is None
    for label,fold in result["blocks"].items():
        series = defaultdict(dict)
        for item in fold["sources"]:
            raw=gzip.decompress((cache/(sha256(item["url"].encode()).hexdigest()+".gz")).read_bytes())
            assert sha256(raw).hexdigest()==item["raw_sha256"]
            records=json.loads(raw)["result"]
            assert len(records)==item["rows"]
            for row in records:
                assert row["time"] not in series[item["symbol"]]
                series[item["symbol"]][row["time"]]=row
        origin=int(datetime(2026,7,14,tzinfo=timezone.utc).timestamp()) if label=="july" else int(datetime(2026,11,25,tzinfo=timezone.utc).timestamp())
        counts=Counter();missing=Counter();weekday=Counter()
        reference={s["t"]:s for s in fold["signals"]}
        events={}
        for t in range(origin,origin+7*86400,300):
            if (t//60)%60 not in (5,20,35):
                continue
            reason,event,quality=forecast(t,series,units)
            counts[reason]+=1
            if quality:
                missing[quality]+=1
                weekday[datetime.fromtimestamp(t,timezone.utc).strftime("%a")]+=1
            if event:
                expected=reference[t]
                assert event["sides"]==expected["sides"] and event["passes"]==expected["passes"]
                for s,feature in event["detail"].items():
                    for k,v in feature.items():
                        compare(v,expected["detail"][s][k])
                for k in ("gross","cost"):
                    compare(event[k],expected[k])
                events[t]=event
        assert events.keys()==reference.keys() and counts==fold["counts"] and sum(counts.values())==504
        tape=defaultdict(lambda:defaultdict(dict))
        for filename,h in fold["market_hashes"].items():
            assert sha256((root/filename).read_bytes()).hexdigest()==h
            venue="demo" if "_demo_" in filename else "production"
            for pg in load(root/filename):
                for row in pg["rows"]:
                    assert tape[venue][pg["symbol"]].setdefault(row[0],row)==row
        comparable=0
        for policy,venues in fold["policies"].items():
            use=[(t,e) for t,e in events.items() if policy=="without_cost_gate" or e["passes"]]
            for venue,report in venues.items():
                independent={}
                for arm,data in report["arms"].items():
                    assert [t for t,_ in use]==[i["t"] for i in data["events"]]
                    for kind in ("standalone","account"):
                        closed={};cash=peak=D("136.8");dd=D(0);loss=defaultdict(D);blocked=False;statuses=Counter()
                        for (t,event),row in zip(use,data["events"],strict=True):
                            saved=row[kind];day=(t+19800)//86400
                            if blocked and kind=="account":
                                assert saved["status"]=="suspended";statuses["suspended"]+=1
                                continue
                            sides={s:(sg if arm=="candidate" else -sg if arm=="reversed" else 1) for s,sg in event["sides"].items()}
                            state,legs=simulation(t,sides,tape[venue],products[venue],cash if kind=="account" else D("136.8"),loss[day] if kind=="account" else D(0))
                            allowed={"settled":{"modeled"},"unknown_exit":{"unresolved_exit"},"inactive_prior":{"inactive_planning_minute"},"planning_veto":{"planning_veto","planning_reserve_veto"},"reserve_veto":{"opening_reserve_veto"},"entry_insufficient":{"missing_entry_volume"}}
                            assert saved["status"] in allowed[state]
                            statuses[saved["status"]]+=1
                            if state=="unknown_exit":
                                blocked=True
                            if state!="settled":
                                continue
                            totals=Counter()
                            for s,(_,leg) in legs.items():
                                comparable+=1
                                for k in ("entry","exit","net","fee","gross","drag","exit_evidence_clock"):
                                    compare(leg[k],saved["legs"][s][k])
                                for k in ("net","gross","fee","drag"):
                                    totals[k]+=leg[k]
                                if kind=="account":
                                    loss[(leg["exit_evidence_clock"]+19800)//86400]+=max(D(0),-exact(leg["net"]))
                            totals["stress"]=totals["gross"]-1.5*(totals["drag"]+totals["fee"])
                            for k,x in totals.items():
                                compare(x,saved[k])
                            closed[t]=totals
                            cash+=exact(totals["net"]);peak=max(peak,cash);dd=max(dd,peak-cash)
                        stats=data[kind]
                        assert statuses==stats["statuses"] and len(closed)==stats["closed"] and sum(v["net"]>0 for v in closed.values())==stats["wins"]
                        for k in ("net","stress","gross","drag","fee"):
                            compare(sum(x[k] for x in closed.values()) if closed else None,stats["totals"][k])
                        if kind=="account":
                            compare(None if blocked else cash-D("136.8"),stats["terminal_net"])
                            compare(None if blocked else dd,stats["terminal_dd"])
                        else:
                            independent[arm]=closed
                for arm,r in report["matched"].items():
                    same=independent["candidate"].keys()&independent[arm].keys()
                    assert len(same)==r["n"]
                    compare(sum(independent["candidate"][t]["net"] for t in same) if same else None,r["candidate_net"])
                    compare(sum(independent[arm][t]["net"] for t in same) if same else None,r["control_net"])
        print(label,"qualified",counts["passes_room"],"missing-first-cause",dict(missing),"UTC weekdays",dict(weekday),"priced leg comparisons",comparable)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parent)
    p.add_argument("--raw-cache",type=Path,default=Path("F:/Trade-research-scratch/seasonal-room/production"))
    a=p.parse_args()
    run(a.root,a.raw_cache)
