"""Independent clock, distinct-level, public coverage, risk and cost checks."""
from collections import Counter, defaultdict
from decimal import Decimal as D
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import gzip
import json
import math
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from crypto_skills.delta_plan import plan_batch


def read(name):
    return json.loads(gzip.decompress((HERE / name).read_bytes()))


def check():
    data = read("grid_release_results.json.gz")
    metadata = read("openlot_802_market.json.gz")["products"]
    assert data["protocol"] == sha256((HERE/"grid_release_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest()
    assert data["orders"] == 0
    report = {}
    for block, packet in data["results"].items():
        date = int(datetime.fromisoformat(block).replace(tzinfo=timezone.utc).timestamp())
        lo,hi = date+7*86400,date+15*86400
        signs = defaultdict(set)
        for symbol, entries in data["ledgers"][block].items():
            groups = defaultdict(set)
            for t,kind,price in entries:
                assert kind in ("buy","sell") and t % 1800 == 0 and price > 0
                groups[t,kind].add(D(str(price)))
            for (t,kind),prices in groups.items():
                if lo <= t and t+2460 < hi and max(prices)*100000 >= min(prices)*100267:
                    signs[t+1860].add(1 if kind=="buy" else -1)
        events = {t:next(iter(ss)) for t,ss in signs.items() if len(ss)==1}
        assert events == {e["t"]: next(iter(set(e["sides"].values()))) for e in packet["events"]}
        assert sum(packet["counts"].values()) == len(range(lo,hi-2460,1800))
        audit = {}
        for venue in ("demo","production"):
            records = packet["endpoints"][venue]
            totals = Counter()
            budgets = []
            for e in packet["events"]:
                t=e["t"]
                items = []
                for symbol,side in e["sides"].items():
                    minute = packet["prices"][venue+"_"+symbol]
                    record, = [r for r in records if r["t"]==t and r["s"]==symbol]
                    entry = minute.get(str(t)); terminal = minute.get(str(t+600))
                    if entry and terminal and min(entry[4], terminal[4]) >= 3:
                        q = D(metadata[venue][symbol]["contract_value"])*3
                        p0,p1 = D(str(entry[0])),D(str(terminal[0]))
                        gross = (p1-p0)*q*side; fee = (p0+p1)*q*D(".00059"); drag=(p0+p1)*q*D(".0003")
                        for tag,val in dict(gross=gross,net=gross-fee-drag,reverse=-gross-fee-drag,stress=gross-D("1.5")*(fee+drag)).items():
                            assert math.isclose(record[tag],float(val),abs_tol=1e-9)
                            totals[tag] += val
                        totals.update(dict(fee=fee,drag=drag,priced=1,wins=int(gross>fee+drag),room=int(abs(gross)>D("1.5")*(fee+drag))))
                    else:
                        assert record["status"]=="missing"
                    if str(t-60) in minute and minute[str(t-60)][4]>0:
                        _,_,_,close,vol = minute[str(t-60)]
                        mid = D(str(close)); prod = metadata[venue][symbol]
                        items.append((prod,dict(product_id=prod["id"],timestamp=t*1000000,
                           turnover_usd=mid*D(str(vol))*D(prod["contract_value"]),
                           quotes=dict(best_bid=mid*D(".9997"),best_ask=mid*D("1.0003"))),dict(side=side)))
                if len(items)==4:
                    result=plan_batch(items,t,D("136.80"),D(0),contracts=3)
                    budgets.append([result["status"],result.get("minimum_margin_at_5x"),result["rejected"]])
                else:budgets.append(["missing_minute",len(items)])
            for arm in packet["models"][venue].values():
                assert arm["standalone"]["closed"] == arm["account"]["closed"] == 0
            audit[venue]=dict(budgets=budgets,endpoint_totals={k:str(v) for k,v in totals.items()})
        report[block]=audit
    return report


if __name__=="__main__":
    print(json.dumps(check(),indent=2))
