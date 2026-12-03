"""Independent static spread arithmetic and optional raw testnet quote reconstruction."""
import argparse
from bisect import bisect_right
from collections import Counter
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUOTES = ROOT / "passive_room_inputs.json.gz"
L2 = ROOT / "quote_path_inputs.json.gz"
REPORT = ROOT / "passive_room_checks_results.json"
SPECS = {
    "BTCUSD": (Decimal(".1"), Decimal(".003")),
    "ETHUSD": (Decimal(".05"), Decimal(".03")),
    "SOLUSD": (Decimal(".0001"), Decimal("3")),
    "XRPUSD": (Decimal(".0001"), Decimal("3")),
}
COMMISSION = Decimal(".000236")
ALLOWANCE = Decimal(".0001")


def archive_json(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def nonoverlap(times):
    selected = []
    for t in sorted(times):
        if not selected or t >= selected[-1] + 600:
            selected.append(t)
    return len(selected)


def group_checks(rows, registered):
    assert len(set(t for t, q in rows)) == len(rows)
    geometry = {s: Counter() for s in SPECS}
    detail = {"at_touch": [], "improved": []}
    for t, quotes in rows:
        if quotes is None:
            continue
        assert set(quotes) == set(SPECS)
        width = turnover = shading = Decimal(0)
        min_ticks = None
        for s, (tick, units) in SPECS.items():
            b, a = map(Decimal, quotes[s])
            assert 0 < b < a and b % tick == a % tick == 0
            count = int((a - b) / tick)
            category = "one_tick_cross" if count == 1 else "two_tick_lock" if count == 2 else "three_or_more"
            geometry[s][category] += 1
            min_ticks = count if min_ticks is None else min(min_ticks, count)
            width += (a - b) * units
            turnover += (a + b) * units
            shading += 2 * units * tick
        # Equal inward adjustments leave the sum of entry and exit notionals unchanged.
        for kind, amount in [("at_touch", width), ("improved", width - shading)]:
            if kind == "improved" and min_ticks < 3:
                continue
            fee = turnover * COMMISSION
            allowance = turnover * ALLOWANCE
            detail[kind].append(dict(t=t, gross=amount, fee=fee, allowance=allowance,
                fee_only=amount-fee, net=amount-fee-allowance,
                stress=amount-(fee+allowance)*Decimal("1.5"),
                break_even_per_side_bp=amount*10000/turnover))
    answer = {"scheduled":len(rows), "four_books":len(detail["at_touch"]), "raw_spread_ticks":geometry}
    assert answer["scheduled"] == registered["scheduled"] and answer["four_books"] == registered["four_books"]
    for kind, entries in detail.items():
        check = registered[kind]
        wins = [r["t"] for r in entries if r["net"] > 0]
        fee_wins = [r["t"] for r in entries if r["fee_only"] > 0]
        assert (len(entries),len(wins),nonoverlap(wins),sum(r["stress"]>0 for r in entries)) == (
            check["priceable"],check["positive_seconds"],check["max_disjoint"],check["positive_stress"])
        for field in ("gross","net","stress"):
            val = check["best_" + field]
            assert max((r[field] for r in entries),default=None) == (Decimal(val) if val is not None else None)
        answer[kind] = dict(priceable=len(entries), base_positive=len(wins), fee_only_positive=len(fee_wins),
            fee_only_disjoint=nonoverlap(fee_wins), fee_only_seconds=fee_wins,
            highest_base= max(entries,key=lambda r:r["net"]) if entries else None,
            highest_fee_only=max(entries,key=lambda r:r["fee_only"]) if entries else None)
    return answer


def verify_l2(input_data, depth_tape=None):
    assert digest(L2) == input_data["sources"]["dec03"]
    captured = archive_json(L2)
    origins = sorted(map(int,captured["clocks"]))
    if depth_tape:
        assert digest(depth_tape) == captured["source_sha256"]
        first = {}
        with gzip.open(depth_tape,"rt",encoding="utf8") as stream:
            for i,line in enumerate(stream):
                row = json.loads(line)
                assert i == row["sequence"]
                msg = row["message"]
                if msg["type"] != "ob_l2" or msg.get("sy") not in SPECS:
                    continue
                for origin in origins:
                    sec = (row["wall_ms"] - origin - 1)//1000
                    key = origin,sec,msg["sy"]
                    if not 0 <= sec <= 600 or key in first:
                        continue
                    bid,ask = [[(Decimal(str(p)),Decimal(str(q))) for p,q in msg[side]] for side in ("b","a")]
                    ok = 0 <= msg["ts"]-msg["lts"] <= 3000000 and len(bid)>=8 and len(ask)>=8
                    ok = ok and all(p>0 and q>0 for p,q in bid+ask) and bid[0][0]<ask[0][0]
                    ok = ok and all(x[0]>y[0] for x,y in zip(bid,bid[1:])) and all(x[0]<y[0] for x,y in zip(ask,ask[1:]))
                    ok = ok and min(bid[0][1],ask[0][1])>=3
                    first[key] = dict(seq=i,received=row["wall_ms"],exchange=msg["ts"],updated=msg["lts"],
                        prices=[str(bid[0][0]),str(ask[0][0])] if ok else None,strict=ok and msg["ts"]<=row["wall_ms"]*1000)
        assert i+1 == captured["rows"]
        assert first == {(int(o),i,s):r for o,slots in captured["clocks"].items() for i,bucket in enumerate(slots) for s,r in bucket.items()}
    pub_after = []
    for strict in (True,False):
        rebuilt = []
        for origin in origins:
            for i,bucket in enumerate(captured["clocks"][str(origin)]):
                valid = set(bucket)==set(SPECS) and all(r["prices"] for r in bucket.values())
                if valid and strict:
                    offsets = [r["exchange"] - r["received"]*1000 for r in bucket.values()]
                    if max(offsets)>0:
                        pub_after.append(max(offsets))
                    valid = max(offsets)<=0
                rebuilt.append([origin//1000+i,{s:r["prices"] for s,r in bucket.items()} if valid else None])
        mode = "strict" if strict else "relative"
        assert rebuilt == input_data["groups"]["dec03_"+mode]
    return dict(complete_relative_buckets_with_at_least_one_publication_after_local=len(pub_after),
                min_latest_ahead_us=min(pub_after), max_latest_ahead_us=max(pub_after))


def verify_l1(data, native_root):
    from passive_print_audit import Archive
    manifests = data["sources"]["dec02"]
    assert len(manifests)==1
    run,chunks = next(iter(manifests.items()))
    ar = Archive(native_root/run)
    assert ar.chunks[:len(chunks)] == chunks
    top = ar.ranges[len(chunks)-1][1]
    clocks = set()
    for receipt in ar.book_times["BTCUSD"]:
        if receipt<top:
            clocks.update(range((receipt+999999)//1000000,(receipt+3000000)//1000000+1))
    rebuilt = []
    for t in sorted(clocks):
        us = t*1000000
        if t%3600==0 or t//3600 != (t+600)//3600 or (t+600)*1000000>=top:
            continue
        if any(ar.coverage(s,"ob_l1",us,us+600000000) for s in SPECS):
            continue
        q = {}
        for s in SPECS:
            idx = bisect_right(ar.book_times[s],us)-1
            if idx < 0:
                break
            row = ar.books[s][idx]
            r,e,p,_,b,bs,a,az=row
            if idx>0 and ar.books[s][idx-1][0]==r and ar.books[s][idx-1][1:3]+ar.books[s][idx-1][4:] != row[1:3]+row[4:]:
                break
            if not (us-3000000<=e<=p<=r<=us and min(Decimal(str(bs)),Decimal(str(az)))>=3
                    and 0<Decimal(str(b))<=Decimal(str(a)) and any(lo<=r<=us<=hi for lo,hi in ar.sessions["ob_l1",s])):
                break
            q[s]=[str(b),str(a)]
        rebuilt.append([t,q if len(q)==4 else None])
    assert rebuilt == data["groups"]["dec02_strict"]


def describe_fee_only_clocks(times):
    clocks = archive_json(L2)["clocks"]
    result = {}
    for t in times:
        origin, = [o for o in clocks if int(o)//1000 <= t <= int(o)//1000+600]
        bucket = clocks[origin][t-int(origin)//1000]
        received = [r["received"] for r in bucket.values()]
        legs = {}
        for s,r in bucket.items():
            b,a = map(Decimal,r["prices"])
            tick,units = SPECS[s]
            legs[s] = dict(width_usd=(a-b)*units, spread_ticks=int((a-b)/tick))
        result[str(t)] = dict(first_to_last_local_ms=max(received)-min(received),
            strict_symbols=sum(r["strict"] for r in bucket.values()), legs=legs)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-root",type=Path,help="Scratch directory holding triad-forward and depth-replenishment-dec03")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = archive_json(QUOTES)
    registered = json.loads((ROOT/"passive_room_results.json").read_bytes())
    assert digest(QUOTES) == registered["source_sha256"]
    if args.raw_root:
        verify_l1(data,args.raw_root/"triad-forward"/"microtape")
    clocks = verify_l2(data,args.raw_root/"depth-replenishment-dec03"/"tape.jsonl.gz" if args.raw_root else None)
    result = dict(input_sha256=digest(QUOTES), december3_clock=clocks, groups={label:group_checks(rows,registered["groups"][label])
            for label,rows in data["groups"].items()})
    result["relative_touch_fee_only_examples"] = describe_fee_only_clocks(result["groups"]["dec03_relative"]["at_touch"]["fee_only_seconds"])
    rendered = json.dumps(result,indent=2,default=str)+"\n"
    if args.write:
        REPORT.write_text(rendered,encoding="utf8")
    assert json.loads(rendered)==json.loads(REPORT.read_bytes())
    print("Verified independently", *(f"{k} {v['four_books']}/{v['scheduled']}" for k,v in result["groups"].items()))
