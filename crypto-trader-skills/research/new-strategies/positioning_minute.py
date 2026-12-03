"""Apply the same fine-clock sensitivity to every prior round-six attempted basket."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json

from residual_minute import ROOT, SYMBOLS, PRODUCTS, collect_clocks, leg

PRIOR = ROOT / "round6-results.json"
TAPE = ROOT / "positioning_minute_tape.json.gz"
RESULTS = ROOT / "positioning_minute_results.json"


def candidates():
    for month, block in json.loads(PRIOR.read_bytes())["blocks"].items():
        for name, result in block["rules"].items():
            for record in result["baskets"]:
                directions = {l["symbol"]:l["side"] for l in record["legs"]}
                yield month, name, record["entry"], directions, "settled", record["gross"]-record["fee"]-record["drag"]
            for record in result["unresolved"]:
                yield month, name, record["entry"], record["sides"], record["kind"], None


def capture():
    clocks = sorted({row[2] for row in candidates()})
    data = collect_clocks(clocks)
    encoded = json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    if TAPE.exists() and gzip.decompress(TAPE.read_bytes()) != encoded:
        raise ValueError("Saved capture differs")
    if not TAPE.exists():
        TAPE.write_bytes(gzip.compress(encoded,mtime=0))


def score():
    products = json.loads(PRODUCTS.read_bytes())["products"]
    tape = json.loads(gzip.decompress(TAPE.read_bytes()))
    results, groups = [], {}
    for month,name,t,directions,status,base in candidates():
        record = dict(month=month, rule=name, slot=t, original_status=status, original_net=base)
        bars = {s:{r["time"]:r for r in v} for s,v in tape[str(t)].items()}
        for variant, mark in [("trade_trigger",False),("mark_trigger",True)]:
            legs = {s:leg(t,bars[s],bars["MARK:"+s],directions[s],products[s],mark) for s in SYMBOLS}
            complete = all(l["status"]=="modeled" for l in legs.values())
            net = sum(l["net"] for l in legs.values()) if complete else None
            record[variant] = dict(legs=legs,net=net)
            group = groups.setdefault(name,{}).setdefault(variant,dict(attempts=0,fully_priced=0,wins=0,
                matched_original_settlements=0,known_net_usd=None,matched_original_net_usd=None,
                matched_fine_net_usd=None,incomplete_reasons=Counter()))
            group["attempts"] += 1
            if complete:
                group["fully_priced"] += 1
                group["wins"] += net > 0
                group["known_net_usd"] = (group["known_net_usd"] or 0) + net
                if base is not None:
                    group["matched_original_settlements"] += 1
                    group["matched_original_net_usd"] = (group["matched_original_net_usd"] or 0) + base
                    group["matched_fine_net_usd"] = (group["matched_fine_net_usd"] or 0) + net
            else:
                group["incomplete_reasons"].update({l["status"] for l in legs.values() if l["status"]!="modeled"})
        results.append(record)
    matched = {}
    for name in groups:
        pairs = [r for r in results if r["rule"] == name and r["original_net"] is not None
                 and all(r[k]["net"] is not None for k in ("trade_trigger","mark_trigger"))]
        matched[name] = dict(baskets=len(pairs),original=sum(r["original_net"] for r in pairs) if pairs else None,
                trade=sum(r["trade_trigger"]["net"] for r in pairs) if pairs else None,
                mark=sum(r["mark_trigger"]["net"] for r in pairs) if pairs else None)
    return dict(original_sha256=sha256(PRIOR.read_bytes()).hexdigest(), tape_sha256=sha256(TAPE.read_bytes()).hexdigest(),
                distinct_market_times=len(tape), modeled_attempts=len(results), by_rule=groups, matched=matched, observations=results,
                orders=0, basis="Fixed original attempt clocks and eligibility; conditional minute-price sensitivity")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("capture","score"))
    if parser.parse_args().action=="capture":
        capture()
    else:
        RESULTS.write_text(json.dumps(score(),allow_nan=False,separators=(",",":"))+"\n",encoding="utf8")
