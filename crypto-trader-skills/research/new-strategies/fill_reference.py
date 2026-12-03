"""Attribute actual ledger P&L to co-timed exchange references; publish aggregates only."""
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import sys

from external_fee_effect import BOOK, dec, workbook_rows

ROOT = Path(__file__).resolve().parent
LEDGER = ROOT.parents[1] / "runs/trade1/ledger.json"
OUT = ROOT / "fill_reference_results.json"
PROTOCOL = "bb3b76e18909e27d5168d241bc396f70b9aff522d92bb2ba1a9c968bae6c207e"
PARTS = ("spot_move", "basis_change", "entry_vs_mark", "exit_vs_mark", "mark_move",
         "fees", "funding", "gross", "net", "mark_net", "spot_net")
FOUR = {"BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD"}


def timestamp_ns(value):
    dt = datetime.fromisoformat(value) - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (dt.days * 86400 + dt.seconds) * 10**9 + dt.microseconds * 1000


def read_trades():
    book = workbook_rows(BOOK)
    raw = json.loads(LEDGER.read_bytes())
    assert raw["environment"] == "india_testnet"
    fills = {r["id"]: r for r in raw["raw"]["fills"]}
    assert len(fills) == len(raw["raw"]["fills"]) == 418
    batches = defaultdict(list)
    for trade in raw["trades"]:
        row = book.pop(str(trade["order_id"]))
        assert row["Verified"] == "Yes" and trade["campaign_verified"]
        a, b = (fills.pop(key) for key in trade["fill_ids"])
        assert a["side"] == "buy" and b["side"] == "sell" and a["role"] == b["role"] == "taker"
        assert str(a["order_id"]) == str(row["Entry order ID"])
        assert str(b["order_id"]) in {str(n) for n in trade["exit_order_ids"]}
        assert a["product_symbol"] == b["product_symbol"] == row["Coin"] == trade["symbol"]
        assert row["Filled"] == row["Exited"] == dec(a["size"]) == dec(b["size"]) == 3
        qty = 3 * dec(trade["contract_value"])
        paid, received = dec(a["price"]), dec(b["price"])
        assert paid == dec(row["Entry $"]) and received == dec(row["Exit $"])
        s0, s1 = (dec(f["meta_data"]["spot"]) for f in (a, b))
        m0, m1 = (dec(f["meta_data"]["mark"]) for f in (a, b))
        assert min(paid, received, s0, s1, m0, m1, qty) > 0
        spot, mark = qty * (s1 - s0), qty * (m1 - m0)
        basis = qty * ((m1-s1) - (m0-s0))
        entry, exit_ = qty * (m0-paid), qty * (received-m1)
        fees = dec(a["commission"]) + dec(b["commission"])
        funding = dec(trade["funding"])
        gross, net = dec(trade["gross_pnl"]), dec(trade["net_pnl"])
        assert gross == spot + basis + entry + exit_ == qty * (received-paid)
        assert net == gross - fees + funding
        for v, field in ((net, "Net P&L $"), (gross, "Gross P&L $"), (fees, "Fees $"), (funding, "Funding $")):
            assert abs(v-dec(row[field])) <= D(".00000001")
        for fill, key in ((a, "First fill UTC"), (b, "Last exit fill UTC")):
            delta = datetime.fromisoformat(fill["created_at"]) - row[key].replace(tzinfo=timezone.utc)
            assert abs(delta.total_seconds()) < .001
        assert trade["batch_id"] == row["Batch ID"]
        batch = int(trade["batch_id"].removeprefix("demo-"))
        end = timestamp_ns(b["created_at"])
        assert batch < timestamp_ns(a["created_at"]) < end
        batches[batch].append(dict(symbol=row["Coin"], end=end, qty=qty, s0=s0, s1=s1,
            spot_move=spot, basis_change=basis, entry_vs_mark=entry, exit_vs_mark=exit_,
            mark_move=mark, fees=fees, funding=funding, gross=gross, net=net,
            mark_net=mark-fees+funding, spot_net=spot-fees+funding))
    assert not book and not fills and len(batches) == 65
    return sorted(batches.items())


def summarize(groups):
    legs = [r for basket in groups for r in basket]
    out = dict(baskets=len(groups), legs=len(legs))
    for field in PARTS:
        out[field] = str(sum((r[field] for r in legs), D(0)))
    out["absolute_components"] = {k:str(sum(abs(r[k]) for r in legs))
        for k in ("spot_move","basis_change","entry_vs_mark","exit_vs_mark")}
    for k in ("net", "mark_net", "spot_net"):
        out[k+"_positive_legs"] = sum(r[k] > 0 for r in legs)
        out[k+"_positive_baskets"] = sum(sum(r[k] for r in basket) > 0 for basket in groups)
    out["mark_actual_win_disagreements"] = sum((r["mark_net"]>0)!=(r["net"]>0) for r in legs)
    out["spot_actual_win_disagreements"] = sum((r["spot_net"]>0)!=(r["net"]>0) for r in legs)
    out["spot_moved_more_than_fees"] = sum(r["spot_move"]>r["fees"] for r in legs)
    return out


def select(slots):
    past = defaultdict(list)
    selected = []
    for t, legs in slots:
        assert len({r["symbol"] for r in legs}) == len(legs)
        room = cost = D(0)
        status = "rejected"
        for r in legs:
            eligible = [p for p in past[r["symbol"]] if 0 < t-p["end"] < 3600*10**9]
            if not eligible:
                status = "missing"
                break
            p = max(eligible, key=lambda item:item["end"])
            scale = r["qty"]*p["s1"] / (p["qty"]*p["s0"])
            room += scale*p["spot_move"]
            cost += scale*(p["fees"]+max(D(0),-p["entry_vs_mark"]-p["exit_vs_mark"]))
        if status != "missing" and room > cost:
            status = "accepted"
        selected.append((status, legs))
        for r in legs:
            past[r["symbol"]].append(r)
    return selected


def build():
    assert sha256((ROOT/"fill_reference_protocol.md").read_bytes().replace(b"\r\n",b"\n")).hexdigest() == PROTOCOL
    slots = read_trades()
    groups = [g for _, g in slots]
    selected = select(slots)
    result = {}
    for k, rows in (("all", selected), ("first_32", selected[:32]), ("last_33", selected[32:]),
                    ("exact_four", [(s,g) for s,g in selected if {r["symbol"] for r in g} == FOUR])):
        result[k] = {s:summarize([g for label,g in rows if s=="all" or s==label])
                     for s in ("all","accepted","rejected","missing")}
    by_coin = {}
    for symbol in sorted({r["symbol"] for g in groups for r in g}):
        partial = [[r for r in g if r["symbol"]==symbol] for g in groups]
        by_coin[symbol] = summarize([g for g in partial if g])
    return dict(protocol_sha256=PROTOCOL,workbook_sha256=sha256(BOOK.read_bytes()).hexdigest(),
                reference_source="Delta demo fill meta_data mark and spot",by_coin=by_coin,
                retrospective_baskets=result,new_orders=0)


if __name__ == "__main__":
    outcome = build()
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(outcome,indent=2)+"\n",encoding="utf8")
    assert json.loads(OUT.read_bytes()) == outcome
    for k, group in outcome["retrospective_baskets"].items():
        print(k, {label:(v["baskets"],v["net_positive_baskets"],v["net"]) for label,v in group.items()})
    print({k:outcome["retrospective_baskets"]["all"]["all"][k] for k in PARTS})
