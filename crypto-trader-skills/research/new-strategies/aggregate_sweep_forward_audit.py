"""Independent native quote and signed projected-surplus check for the forward sweep."""
from argparse import ArgumentParser
from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from itertools import combinations, product
import gzip
import json

from aggregate_sweep import endpoint
from aggregate_sweep_forward import BENCHMARK, END, F, REG, ROOT, SLOTS, START_LIMIT
from aligned_pair_checks import provider_bounds
from paired_clock import arm
from paired_clock_checks import evidence_index, inspect
from roster_books import FIVE, FIX, blob, read
from roster_books_checks import verify_budget
from roster_books_replay import markout
from sweep_depletion import top
from sweep_depletion_checks import independent_projection

WIRE = ROOT / "aggregate_sweep_forward_wire.jsonl.gz"
SOURCE = ROOT / "aggregate_sweep_forward_source.json.gz"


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
        assert max(abs(float(x)-y) for x,y in zip(independent,saved["bounds"],strict=True)) < .001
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
        else:
            phases = {int(u): snapshot["phase"] for u, snapshot in frame.items()}
            offer = branch[selection]
            expected = endpoint(t, phases, offer, select["strict"], terms)
            if expected["status"] == "public_quote_diagnostic":
                roster, sides = offer["roster"], offer["sides"]
                before, after = ({s: top(phases[u][s]) for s in roster} for u in (t, t+600))
                expected["matched_reverse"] = markout(roster, {s: -d for s, d in sides.items()}, before, after, terms)
                expected["matched_all_long"] = markout(roster, dict.fromkeys(roster, 1), before, after, terms)
            assert expected == item["comparison"][arm_name]
    counts["windows"]+=1


def raw_records(wire, terminal):
    assert wire.endswith(b"\n") and len(wire) == terminal["bytes"]
    raw = [json.loads(line) for line in wire.splitlines()]
    assert len(raw) == terminal["records"] and terminal["reason"] == "deadline"
    assert all(row["sequence"] == i for i, row in enumerate(raw))
    assert all(a["wall_ms"] <= b["wall_ms"] and a["mono_us"] <= b["mono_us"]
               for a, b in zip(raw, raw[1:]))
    start = raw[0]["message"]
    assert start["type"] == "start" and sorted(start["symbols"]) == sorted(FIVE)
    assert start["endpoint"] == "wss://socket-ind-pub.testnet.deltaex.org" and start["end"] == END*1000
    assert raw[0]["wall_ms"] <= START_LIMIT*1000
    assert raw[-1]["message"] == dict(type="stop", reason="deadline")
    assert END*1000 <= raw[-1]["wall_ms"] <= terminal["wall_ms"]
    assert all(row["message"]["type"] in {"open", "subscriptions", "ob_l2", "mark_price"} for row in raw[1:-1])
    acknowledgements = [row for row in raw if row["message"]["type"] == "subscriptions"]
    assert acknowledgements and acknowledgements[0]["wall_ms"] < (SLOTS[0]-70)*1000
    channel_symbols = {channel["name"]: set(channel["symbols"])
                       for channel in acknowledgements[0]["message"]["channels"]}
    assert channel_symbols == {"ob_l2": set(FIVE), "mark_price": {"MARK:"+symbol for symbol in FIVE}}
    return raw


def verify(wire, source):
    raw = raw_records(wire, source["terminal"])
    terms = source["products"]
    catalog = bytes.fromhex(source["catalog_bytes"])
    assert sha256(catalog).hexdigest() == source["catalog_sha256"]
    products = json.loads(catalog)
    assert not products["meta"]["after"] and products["meta"]["total_count"] == len(products["result"])
    assert sorted(terms) == sorted(FIVE)
    by_symbol = {product["symbol"]: product for product in products["result"]}
    for symbol, fields in terms.items():
        product = by_symbol[symbol]
        assert product["state"] == "live" and product["trading_status"] == "operational"
        assert product["contract_type"] == "perpetual_futures" and product["notional_type"] == "vanilla"
        assert product["quoting_asset"]["symbol"] == product["settling_asset"]["symbol"] == "USD"
        assert fields and all(value == product[key] for key, value in fields.items())
    report=json.loads(gzip.decompress((ROOT/"aggregate_sweep_forward_results.json.gz").read_bytes()))
    assert report["public_feed_sha256"] == sha256(wire).hexdigest()
    protocol = bytes.fromhex(source["protocol_bytes"])
    assert protocol.replace(b"\r\n", b"\n") == REG.read_bytes().replace(b"\r\n", b"\n")
    assert report["registration_sha256"] == source["protocol_sha256"] == sha256(protocol).hexdigest()
    assert report["benchmark_sha256"] == source["benchmark_sha256"] == sha256(BENCHMARK.read_bytes()).hexdigest()
    assert tuple(source["slots"]) == SLOTS and source["registered"][0] < (SLOTS[0]-78)*10**9
    assert report["orders"]==0 and report["account_pnl"] is None
    idx=evidence_index(raw)
    counts=Counter()
    for t in SLOTS:
        w=report["windows"][str(t)]
        if w["status"]=="verified_public_window":
            seal = w["seal"]
            assert seal["valid"] and sha256(blob(w["proposal"])).hexdigest() == seal["sha256"]
            assert w["proposal"]["entry"] == t and w["proposal"]["frames"] == [t-70, t-10]
            assert set(w["probes_and_frames"]) == {str(u) for u in (t-70, t-10, t, t+600)}
            proof = w["probes_and_frames"][str(t-10)]["probe"]
            wall, mono = source["reference"]
            saved_wall, saved_mono = seal["saved"]
            _, upper = provider_bounds(proof, source["reference"], t, True)
            assert abs(saved_wall-wall-saved_mono+mono) <= 10**7
            assert seal["lead_s"] == t-saved_wall/1e9-float(upper)/1000 > 0
            verify_window(t,w,raw,idx,source["reference"],terms,counts)
        else:
            counts["missing_windows"]+=1
    return dict(records=len(raw), **counts)


def main():
    cli = ArgumentParser()
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--publish", action="store_true")
    modes.add_argument("--portable", action="store_true")
    args = cli.parse_args()
    if args.portable:
        wire = gzip.decompress(WIRE.read_bytes())
        source = json.loads(gzip.decompress(SOURCE.read_bytes()))
    else:
        wire = (F/"native.jsonl").read_bytes()
        registration = read(F/"registration.json")
        catalog = read(F/"products.json")
        source = {k: registration[k] for k in ("slots", "reference", "registered", "protocol_sha256",
                                                "benchmark_sha256", "socket_sha256")}
        source.update(terminal=read(F/"terminal.json"), products=catalog["products"],
                      catalog_sha256=catalog["sha256"], catalog_bytes=(F/"products.raw").read_bytes().hex(),
                      protocol_bytes=REG.read_bytes().hex())
    counts = verify(wire, source)
    if args.publish:
        for path, contents in ((WIRE, wire), (SOURCE, blob(source))):
            if not path.exists():
                with path.open("xb") as out:
                    out.write(gzip.compress(contents, mtime=0))
            assert gzip.decompress(path.read_bytes()) == contents
    print(counts)


if __name__=="__main__":
    main()
