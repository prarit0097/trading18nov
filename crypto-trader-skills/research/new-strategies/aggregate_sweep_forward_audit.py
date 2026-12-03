"""Independent native quote and signed projected-surplus check for the forward sweep."""
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from itertools import combinations, product
import gzip
import json

from aggregate_sweep_forward import F, REG, ROOT, SLOTS
from aligned_pair_checks import provider_bounds
from paired_clock import arm
from paired_clock_checks import evidence_index, inspect
from roster_books import FIX, read
from roster_books_checks import verify_budget
from sweep_depletion import tape
from sweep_depletion_checks import independent_projection


def native_candidates(earlier, current, terms):
    eligible = {}
    for symbol, a in earlier.items():
        b = current[symbol]
        if a["books_errors"] or b["books_errors"]:
            continue
        pairs = list(product(a["books"], b["books"]))
        if not pairs or any(x["message"]["lts"] >= y["message"]["lts"] for x,y in pairs):
            continue
        ds = [independent_projection(x["message"],y["message"],terms[symbol]) for x,y in pairs]
        directions = {side for side, _ in ds}
        if len(directions)==1 and 0 not in directions and all(room is not None for _,room in ds):
            eligible[symbol] = (directions.pop(),min(room for _,room in ds))
    return eligible


def independent_rosters(projections, available, terms, strict):
    qualified = []
    coins = sorted(s for s,(side,_) in projections.items() if not available[s]["sides"][str(side)]["reasons"])
    for roster in combinations(coins,4):
        side = {s:projections[s][0] for s in roster}
        room = [projections[s][1] for s in roster]
        minimum = 4 if strict else 2
        if sum(x>0 for x in room)<minimum or sum(room)<=0:
            continue
        prices = {s:list(map(D,available[s]["sides"][str(side[s])]["caps"])) for s in roster}
        risk = verify_budget(roster,side,prices,terms)
        if risk:
            qualified.append((roster,side,sum(room),risk))
    return sorted(qualified,key=lambda item:(-item[2],item[0]))


def verify_pick(expected, recorded):
    if expected is None:
        assert recorded is None
        return
    roster, side, room, risk = expected
    assert tuple(recorded["roster"])==roster and recorded["sides"]==side
    assert D(recorded["room"])==room and recorded["risk"]==risk


def verify_window(t, item, raw, index, ref, terms, counts):
    frame = item["probes_and_frames"]
    for u, saved in frame.items():
        u = int(u)
        if saved["bounds"] is None:
            continue
        independent = provider_bounds(saved["probe"],ref,u,True)
        rebuilt = arm(raw,terms,u,saved["probe"],ref)
        assert rebuilt["state"]=="measured"
        inspect(rebuilt,index,terms,u,independent,counts)
        for symbol, packet in saved["phase"].items():
            for channel in ("books","marks"):
                assert [r["sequence"] for r in packet[channel]]==rebuilt["per_coin"][symbol][channel]["observations"]
        if u==t-10:
            current_arm=rebuilt["per_coin"]
    a, b = (frame[str(u)]["phase"] for u in (t-70,t-10))
    old = native_candidates(a,b,terms)
    select = item["proposal"]["choices"]
    for s, (side, room) in old.items():
        leg=select["strict"]["legs"][s]
        assert leg["side"]==side and D(leg["room"])==room
    for arm_name, selection in (("strict","selected"),("aggregate","flexible")):
        offers=independent_rosters(old,current_arm,terms,arm_name=="strict")
        branch=select[arm_name]
        verify_pick(offers[0] if offers else None,branch[selection])
        verify_pick(next((x for x in offers if set(x[0])==set(FIX)),None),branch["fixed"])
        if not offers:
            assert item["comparison"][arm_name]["status"]=="no_candidate"
    counts["windows"]+=1


def main():
    raw_path=F/"native.jsonl"
    raw=tape(raw_path)
    source=read(F/"registration.json")
    terms=read(F/"products.json")["products"]
    report=json.loads(gzip.decompress((ROOT/"aggregate_sweep_forward_results.json.gz").read_bytes()))
    assert report["public_feed_sha256"]==sha256(raw_path.read_bytes()).hexdigest()
    assert report["registration_sha256"]==sha256(REG.read_bytes()).hexdigest()
    assert report["orders"]==0 and report["account_pnl"] is None
    idx=evidence_index(raw)
    counts=Counter()
    for t in SLOTS:
        w=report["windows"][str(t)]
        if w["status"]=="verified_public_window":
            verify_window(t,w,raw,idx,source["reference"],terms,counts)
        else:
            counts["missing_windows"]+=1
    print(dict(counts))


if __name__=="__main__":
    main()
