from collections import defaultdict
from csv import reader
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_FLOOR, ROUND_HALF_UP
from hashlib import file_digest
from itertools import groupby
from pathlib import Path
from zipfile import ZipFile
from io import TextIOWrapper
import json
import os

ROOT = Path(__file__).resolve().parent
R89 = Path(os.environ.get("R89_ENVELOPE_PATH", ROOT.parent.parent / "round89" / "envelope5004"))
DATA = R89 / "public"
START, END = 1697990400000, 1700582400000
CAPITAL = D(50000)
H = 3600000
SOURCE_LEVELS = {
    "S1": ("1.04",-1,0), "S2":("1.07",-1,1), "S3":("1.10",-1,2),
    "L1": ("0.96", 1,0), "L2":("0.93", 1,1), "L3":("0.90", 1,2),
}


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def iso(t):
    return datetime.fromtimestamp(t/1000, timezone.utc).isoformat()


def rows(path):
    with ZipFile(path) as z, z.open(z.namelist()[0]) as handle, TextIOWrapper(handle, encoding="ascii") as body:
        for r in reader(body):
            if r[0].isdigit():
                yield r


def bars(prefix):
    by_time = {}
    for p in sorted(DATA.glob(prefix+"-2023-??.zip")):
        for r in rows(p):
            by_time[int(r[0])] = tuple(D(x) for x in r[1:5])
    return by_time


def raw_witnesses(p, key):
    events = {}
    for row in rows(p):
        ident = int(row[0])
        if ident in key:
            assert ident not in events
            events[ident] = row
            if len(events) == len(key):
                break
    assert events.keys() == set(key)
    return events


def drawdown(path):
    peak = max_loss = max_relative = None
    for x in path:
        peak = x if peak is None else max(peak, x)
        max_loss = peak-x if max_loss is None else max(max_loss, peak-x)
        ratio = (peak-x)/peak
        max_relative = ratio if max_relative is None else max(max_relative, ratio)
    return max_loss, max_relative


def audit(market, tape_proof, base_proof):
    p = ROOT / f"{market}-r90-offline5004.json"
    study = json.loads(p.read_bytes())
    executions, lots, funding = (study[key] for key in (
        "execution_evidence", "trade_lots", "funding_records"))
    official = bars(market+"-1h")
    marks = bars("mark-"+market+"-1h")
    rates = {item["fundingTime"]: item for item in json.loads((DATA / (market + "-funding-rest.json")).read_bytes())}
    grid = D(".1" if market == "BTCUSDT" else ".01")

    def nearest(value):
        return value.quantize(grid, rounding=ROUND_HALF_UP)

    def mean(clock):
        return nearest(sum(sum(official[clock - H * n]) for n in (1,2,3))/12)

    wanted = defaultdict(set)
    for f in executions:
        assert f["market"] == market
        evidence = f["evidence"]
        date = iso(f["when"])[:10]
        if f["proof_type"] == "BBO":
            wanted[(date, "bookTicker")].add(evidence["id"])
        else:
            assert f["proof_type"] == "signed_strict_through"
            wanted[(date, "aggTrades")].add(evidence["agg_trade_id"])

    proved = {}
    for (date, part), ids in wanted.items():
        filename = f"{market}-{part}-{date}.zip"
        zip_path = ROOT / "tapes" / filename
        assert tape_proof[filename]["sha256"] == digest(zip_path)
        proved[(date, part)] = raw_witnesses(zip_path, ids)
    guardrails = []
    used_capacity = defaultdict(D)
    tails = []
    for f in executions:
        x = f["evidence"]
        t = f["when"]
        hour = t // H * H
        price, quantity = D(f["price"]), D(f["qty"])
        now_utc = iso(t)
        before = official[hour-H][3]
        if f["proof_type"] == "BBO":
            row = proved[(now_utc[:10], "bookTicker")][x["id"]]
            exchange_t, receiver_t = int(row[5]), int(row[6])
            bid_px, bid_qty, ask_px, ask_qty = [D(k) for k in row[1:5]]
            assert exchange_t == x["transaction_time"] and receiver_t == x["exchange_event_time"]
            assert max(exchange_t, receiver_t) == t and hour < min(exchange_t, receiver_t) <= t <= hour+30000
            assert bid_px == D(x["bid"]) and ask_px == D(x["ask"])
            assert bid_qty == D(x["bid_qty"]) and ask_qty == D(x["ask_qty"])
            assert f["action"] == "close" and f["reason"] == "source_strategy_close"
            assert (mean(hour)-before)*f["side"] > 0
            assert price == (ask_px if f["side"] > 0 else bid_px)
            key = ("BBO", x["id"], f["side"])
            used_capacity[key] += quantity
            assert used_capacity[key] <= (ask_qty if f["side"] > 0 else bid_qty)
            tails.append((hour,t,x["id"],key))
            fee = D(".0005")
        else:
            row = proved[(now_utc[:10], "aggTrades")][x["agg_trade_id"]]
            printed_px, printed_qty, printed_at = D(row[1]), D(row[2]), int(row[5])
            flag = row[6] == "true"
            assert flag == x["buyer_is_maker"] and flag == (f["side"] > 0) and printed_at == t
            assert printed_px == D(x["recorded_price"]) and printed_qty == D(x["recorded_base_qty"])
            assert f["side"]*(printed_px-price) < 0
            key = ("agg", x["agg_trade_id"], f["side"])
            assert printed_qty-used_capacity[key] == D(x["available_to_model"])
            used_capacity[key] += quantity
            assert used_capacity[key] <= printed_qty
            order_time = x["order_live_since"]
            assert order_time < t
            witnessed_mean = mean(order_time//H*H)
            if f["action"] == "entry":
                multiplier, side, gate = SOURCE_LEVELS[f["id"]]
                assert order_time%H == 0
                capital = CAPITAL+sum(D(l["gross_price_pnl"])-D(l["trade_fees"])
                                      for l in lots if l["exit_time"] < order_time)
                exact_size = capital / (witnessed_mean*(D(1)-D(".07")*side))
                assert quantity == exact_size.quantize(D(".001"), rounding=ROUND_FLOOR)
                units = sum(D(l["qty"]) for l in lots if
                            l["side"]==side and l["enter_time"] < order_time <= l["exit_time"])
                assert (units/exact_size).quantize(D(1), rounding=ROUND_HALF_UP)<=gate
                assert nearest(witnessed_mean*D(multiplier)) == price
            else:
                assert f["reason"] == "linked_tp_limit" and price == witnessed_mean
            if order_time%H == 0:
                contemporaneous = official[order_time][0]
            else:
                peer = [g for g in executions if g["id"]==f["id"] and g["action"]=="entry" and g["when"]==order_time]
                assert len(peer)==1
                contemporaneous = D(peer[0]["evidence"]["recorded_price"])
            distance = (contemporaneous-price)*f["side"]
            assert distance > 0
            guardrails.append(distance)
            fee = D(".0002")
        assert D(f["fee"]) == quantity*price*fee

    for hour, settled, ident, proof_key in set(tails):
        size = used_capacity[proof_key]
        side = proof_key[2]
        date = iso(hour)[:10]
        file = ROOT / "tapes" / f"{market}-bookTicker-{date}.zip"
        for r in rows(file):
            row_id, tx, event = int(r[0]),int(r[5]),int(r[6])
            if min(tx,event)<=hour:
                continue
            if D(r[4 if side>0 else 2]) >= size:
                assert row_id == ident and max(tx,event) == settled
                break
        else:
            raise ValueError(("Missing first full-capacity BBO", market, iso(hour)))

    for r in funding:
        original = rates[r["when"]]
        expected_rate = D(original["fundingRate"])
        assert expected_rate == D(r["rate"])
        mark = D(original["markPrice"]) if original["markPrice"] else marks[r["when"]//H*H][0]
        assert mark == D(r["mark"])
        active = [x for x in lots if x["id"]==r["entry_id"] and x["enter_time"]<r["when"]<=x["exit_time"]]
        assert len(active)==1
        assert active[0]["side"]==r["side"] and D(active[0]["qty"])==D(r["qty"])
        assert -r["side"]*D(r["qty"])*expected_rate*mark == D(r["amount"])

    gross = sum(D(row["gross_price_pnl"]) for row in lots)
    fees = sum(D(row["fee"]) for row in executions)
    carry = sum(D(row["amount"]) for row in funding)
    assert (gross, fees, carry, gross-fees, gross-fees+carry) == tuple(D(study[k]) for k in (
           "gross", "fees", "funding", "after_fees", "net"))
    assert len(executions) == 2*len(lots) and len(lots) == study["trades"]
    for lot in lots:
        enter = next(f for f in executions if f["id"]==lot["id"] and f["when"]==lot["enter_time"] and f["action"]=="entry")
        close = next(f for f in executions if f["id"]==lot["id"] and f["when"]==lot["exit_time"] and f["action"]=="close")
        assert lot["enter_time"] < lot["exit_time"] and D(enter["qty"])==D(close["qty"])==D(lot["qty"])
        assert enter["side"]==lot["side"]==-close["side"]
        assert D(enter["price"])==D(lot["entry_price"]) and D(close["price"])==D(lot["exit_price"])
        price_pnl = lot["side"]*D(lot["qty"])*(D(lot["exit_price"])-D(lot["entry_price"]))
        assert price_pnl == D(lot["gross_price_pnl"])
        assert D(enter["fee"])+D(close["fee"])==D(lot["trade_fees"])
        assert D(lot["net"])==price_pnl-D(lot["trade_fees"])+D(lot["funding"])

    exits_by_time = defaultdict(list)
    for lot in lots:
        exits_by_time[lot["exit_time"]].append(lot)
    closed = [[CAPITAL] for _ in range(3)]
    for ts in sorted(exits_by_time):
        group = exits_by_time[ts]
        tgross = sum(D(x["gross_price_pnl"]) for x in group)
        tfee = sum(D(x["trade_fees"]) for x in group)
        tnet = sum(D(x["net"]) for x in group)
        for v, delta in zip(closed,(tgross,tgross-tfee,tnet),strict=True):
            v.append(v[-1]+delta)
    for label,path in zip(("gross","after_fee","net"),closed,strict=True):
        assert drawdown(path)[0] == D(study[f"maximum_closed_{label}_drawdown_amount"])
    assert drawdown(closed[-1])[1] == D(study["maximum_closed_net_drawdown_ratio"])

    hourly_mark = []
    assert len(study["equity_history"]) == (END-START)//H
    for hour, record in zip(range(START,END,H),study["equity_history"],strict=True):
        end = hour+H-1
        assert end == record["hour_end"]
        closed_lots = [r for r in lots if r["exit_time"]<=end]
        open_lots = [r for r in lots if r["enter_time"]<=end<r["exit_time"]]
        equity = CAPITAL
        equity += sum(D(r["gross_price_pnl"]) for r in closed_lots)
        equity -= sum(D(r["fee"]) for r in executions if r["when"]<=end)
        equity += sum(D(r["amount"]) for r in funding if r["when"]<=end)
        equity += sum(r["side"]*D(r["qty"])*(marks[hour][3]-D(r["entry_price"])) for r in open_lots)
        assert equity == D(record["mark_equity"])
        hourly_mark.append(equity)
    assert hourly_mark[-1]==CAPITAL+gross-fees+carry
    assert drawdown(hourly_mark)==tuple(D(study[k]) for k in (
        "maximum_hourly_marked_drawdown_amount","maximum_hourly_marked_drawdown_ratio"))

    assert base_proof[f"{market}-1h-2023-10.zip"]["sha256"] == digest(DATA/f"{market}-1h-2023-10.zip")
    assert base_proof[f"{market}-1h-2023-11.zip"]["sha256"] == digest(DATA/f"{market}-1h-2023-11.zip")
    return {
        "replay_sha256": digest(p),
        "verified_recorded_execution_witnesses": len(executions),
        "unique_recorded_bbo_witnesses": len(set(d[2] for d in tails)),
        "verified_funding_rows":len(funding),
        "verified_marked_equity_rows":len(hourly_mark),
        "minimum_passive_distance_from_observed_activation_price":str(min(guardrails)),
        "verified_archive_sha256": {
            f"{market}-{part}-{date}.zip":tape_proof[f"{market}-{part}-{date}.zip"]["sha256"]
            for date,part in sorted(wanted)
        },
    }


def main():
    tape_proof = json.loads((ROOT/"tape_manifest.json").read_bytes())
    base_proof = json.loads((R89/"downloads5004.json").read_bytes())
    evidence={m:audit(m,tape_proof,base_proof) for m in ("BTCUSDT","ETHUSDT")}
    receipt=ROOT/"r90-5004-independent-witness-audit.json"
    receipt.write_bytes((json.dumps(evidence,indent=2,sort_keys=True)+"\n").encode())
    print(receipt.name,digest(receipt),evidence)


if __name__ == "__main__":
    main()
