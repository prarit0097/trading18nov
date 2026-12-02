"""Independently recompute fees, funding and marked equity for both modeled AXS legs."""

import argparse
from decimal import Decimal
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

RATE = Decimal("0.0004")


def load_prior():
    path = Path(__file__).resolve().parent.parent / "round112-4547" / "verify_4547_issuer_math.py"
    spec = spec_from_file_location("published_issuer_math", path)
    prior = module_from_spec(spec)
    spec.loader.exec_module(prior)
    return prior


def check_drawdown(series):
    peak = Decimal("-Infinity")
    max_decline = Decimal(0)
    for value in series:
        peak = max(value, peak)
        max_decline = max(max_decline, peak-value)
    return max_decline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--market-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    args.market_dir.mkdir(parents=True, exist_ok=True)
    prior = load_prior()
    data = args.report.read_bytes()
    report = json.loads(data)
    assert report["strategy_id"] == 4547 and not report["results"]
    filters, _ = prior.get_filters(args.market_dir, args.fetch)
    marks, mark_pin = prior.archive(args.market_dir, "mark-file", args.fetch)
    funding, funding_pin = prior.archive(args.market_dir, "funding-file", args.fetch)
    assert mark_pin["sha256"] == report["signed_independent_sources"]["mark_sha256"]
    assert funding_pin["sha256"] == report["signed_independent_sources"]["funding_sha256"]
    orders = report["marketable_order_witnesses"]
    assert [r["direction"] for r in orders] == ["buy", "closebuy", "sell", "closesell"]
    amounts = [Decimal(r["conditional_base_quantity"]) for r in orders]
    prices = [Decimal(r["conditional_price"]) for r in orders]
    times = [r["arrival_ms"] for r in orders]
    assert amounts == list(map(Decimal,(20,20,21,21))) and times == sorted(set(times))
    assert not any(times[0] <= int(r[0]) <= times[-1] for r in funding[1:])
    fees = []
    balance = Decimal(report["conditional_combined"]["starting_usdt"])
    realized = [Decimal(0), (prices[1]-prices[0])*amounts[0], Decimal(0), (prices[2]-prices[3])*amounts[2]]
    leg_net = []
    all_equity = [balance]
    for i, order in enumerate(orders):
        qty, price, arrival = amounts[i], prices[i], times[i]
        side = "ask" if i in (0,3) else "bid"
        clocks = order["native_bbo"]
        received, venue = clocks["collector_clock"], clocks["exchange_clock"]
        assert received["received_us"] <= arrival * 1000
        assert venue["exchange_ms"] <= arrival
        assert Decimal(received[side]) == Decimal(venue[side]) == price
        assert qty <= min(Decimal(c[side+"_size"]) for c in (received,venue))
        lot = filters["MARKET_LOT_SIZE"]
        assert Decimal(lot["minQty"]) <= qty <= Decimal(lot["maxQty"])
        assert (qty-Decimal(lot["minQty"])) % Decimal(lot["stepSize"]) == 0
        f = price * qty * RATE
        fees.append(f)
        assert f == Decimal(order["fee_usdt"])
        balance += realized[i] - f
        assert balance == Decimal(order["wallet_after"])
        all_equity.append(balance)
        if i in (0,2):
            position = qty if i == 0 else -qty
            leg_before_fee = balance + f
            selected = [r for r in marks if arrival <= int(r[0]) and int(r[6])+1 < times[i+1]]
            assert len(selected) == (29 if i == 0 else 59)
            equity = [balance + (Decimal(r[4])-price)*position for r in selected]
            all_equity.extend(equity)
            next_fee = prices[i+1]*amounts[i+1]*RATE
            net = realized[i+1]-f-next_fee
            leg_dd = check_drawdown([leg_before_fee,balance,*equity,leg_before_fee+net])
            leg_net.append({"gross_usdt":str(realized[i+1]),"fees_usdt":str(f+next_fee),
                            "net_usdt":str(net),"drawdown_usdt":str(leg_dd)})
    assert balance == Decimal("986.6709")
    combined = report["conditional_combined"]
    dd = check_drawdown(all_equity)
    assert dd == Decimal(combined["sampled_drawdown_usdt"])
    assert Decimal(leg_net[1]["drawdown_usdt"]) == Decimal(report["conditional_short"]["sampled_drawdown_usdt"])
    assert not combined["whole_strategy_ends_here"] and Decimal(combined["terminal_axs_quantity"]) == 0
    out = {"strategy_id":4547,"report_sha256":sha256(data).hexdigest(),"mark_receipt":mark_pin,
           "funding_receipt":funding_pin,"modeled_legs":leg_net,"gross_usdt":str(sum(realized)),
           "fees_usdt":str(sum(fees)),"funding_usdt":"0","net_usdt":str(balance-Decimal(1000)),
           "drawdown_usdt":str(dd),"winning_legs":sum(Decimal(leg["net_usdt"])>0 for leg in leg_net),
           "out_of_scope":"Subsequent SUSHI orders, actual account fees and original FMZ order admissions remain unverified.",
           "results":[]}
    args.out.write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8",newline="\n")
    print("Verified four quoted sizes, fee lines, both closed positions and 88 mark samples.")
    print(json.dumps(out))


if __name__ == "__main__":
    main()

