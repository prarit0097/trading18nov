"""Verify reproducible #1850 native failure and exact public-default no-fill control."""
from bisect import bisect_left, bisect_right
from decimal import Decimal as D
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

BTC = 100_000_000
CENTS = 100
FEE = D(".001")


def check(root, out):
    hash_of = lambda name: sha256((root / name).read_bytes()).hexdigest()
    archive = "round45-5094-input.json.gz"
    first_path = root / "r52-1850-first.json.gz"
    assert first_path.read_bytes() == (root / "r52-1850-repeat.json.gz").read_bytes()
    raw_file, input_file = root / archive, root / "r52-rebalance-input.json"
    data = json.loads(gzip.decompress(raw_file.read_bytes()))
    spec = json.loads(input_file.read_bytes())["1850"]
    result = json.loads(gzip.decompress(first_path.read_bytes()))
    assert result["input_sha256"] == hash_of(input_file.name)
    assert result["source_sha256"] == spec["source_sha256"] == sha256(spec["source"].encode()).hexdigest()
    assert result["recorded_sha256"] == hash_of(archive)
    assert result["worker_sha256"] == hash_of("replay_postfill_1850.cjs")
    assert result["engine_sha256"] == hash_of("fmz-wasm-engine.cjs")
    assert "leftStocks=leftStocks-orderList[i].Amount" in spec["source"]
    assert spec["parameters"] == dict(buyjingdu=2, buymount=3, buypersent=1,
                                      buylimit=.01, reffertime=3000, moneybt=100, startpricex=0, liruncha=.1)
    book, tape = data["book"], data["tape"]
    quote_at, trade_at = [q[1] for q in book], [t[0] for t in tape]
    base, configured = result["results"]
    assert base["style"]["startpricex"] == 0 and base["currentTime"] == base["end"] - 1
    assert base["sourceErrors"] == [] and base["inventory"] == 0 and base["marked"] == 10000
    orders = [x for x in base["trace"] if x[0] == "order"]
    cancels = [x for x in base["trace"] if x[0] == "cancel"]
    reads = [x for x in base["reads"] if x[0] == "ticker"]
    assert len(orders) == len(reads) == 18000
    assert len(cancels) == 17999 and len(base["trace"]) == len(orders) + len(cancels)
    assert base["pending"] == [18000]
    slots_with_through_prints, max_through_qty = 0, 0
    for j, (order, read) in enumerate(zip(orders, reads)):
        _, posted, order_id, side, limit, quantity, raw_limit, raw_qty = order
        _, read_at, seen, ask, bid = read
        q = book[bisect_right(quote_at, posted) - 1]
        read_quote = book[bisect_right(quote_at, read_at) - 1]
        assert read_quote[1] == seen and read_quote[4][0] == ask and read_quote[4][2] == bid
        assert posted == read_at + 400_000 and q[4][0] > limit
        assert order_id == j + 1 and side == 1 and limit == bid - 10_000
        assert D(str(raw_limit)) * CENTS == limit
        assert abs(raw_qty - (100*CENTS/limit)) < 1e-12 and raw_qty > .01
        assert round(raw_qty, 3) == quantity/BTC
        cancel_at = cancels[j][1] if j < len(cancels) else base["end"]
        if j < len(cancels):
            assert cancels[j][2] == order_id and cancel_at == posted + 3_600_000
        possible = sum(r[6] for r in tape[bisect_right(trade_at, posted):bisect_right(trade_at, cancel_at)]
                       if r[4] == 0 and r[5] < limit)
        assert possible < quantity
        slots_with_through_prints += bool(possible)
        max_through_qty = max(max_through_qty, possible)
    assert D(str(base["cash"])) + D(str(base["lockedCash"])) == 10000

    [order, fill] = configured["trace"]
    _, submitted, oid, side, limit, quantity, raw_limit, raw_qty = order
    _, executed, fill_id, fill_side, fill_quantity, fill_px, kind, proof, fee = fill
    opening = book[bisect_right(quote_at, configured["start"]) - 1]
    plan = D(opening[4][0] + 10_001) / CENTS
    assert D(str(configured["style"]["startpricex"])) == plan
    assert limit == (plan - 100) * CENTS and raw_qty > .01 and quantity == round(raw_qty, 3)*BTC
    assert oid == fill_id == 1 and side == fill_side == 1 and submitted == executed and kind == "taker"
    q = book[bisect_right(quote_at, submitted) - 1]
    assert proof == q[1:4] + [0]
    assert fill_quantity == quantity == 1_000_000 and fill_quantity <= q[4][1]
    assert fill_px == q[4][0] <= limit and D(str(fee)) == D(fill_px*quantity)/(BTC*CENTS)*FEE
    assert configured["counts"].get("Sell", 0) == 0
    assert configured["reads"][-1] == ["get_order", configured["start"] + 4_000_000, oid, 1]
    assert configured["sourceErrors"] == [[configured["start"] + 4_000_000, "ReferenceError: leftStocks is not defined"]]
    assert configured["currentTime"] == configured["start"] + 4_000_000
    assert configured["inventory"] == quantity and configured["pending"] == []
    assert D(str(configured["cash"])) == D(10_000) - D(fill_px*quantity)/(BTC*CENTS) - D(str(fee))
    isolation = json.loads((root / "round3-isolation-js.json").read_bytes())
    assert isolation["privateRead"] == "ERR_ACCESS_DENIED" and isolation["network"] in ("EACCES", "EPERM")
    report = {
        "schema": "FMZ recorded native spot branch diagnostic",
        "strategy_id": 1850, "source": {k:v for k,v in spec.items() if k != "source"},
        "performed_scope": "Binance spot BTCUSDT 2019-09-01 01:00–22:00 UTC recorded bid/ask, depth and signed prints",
        "baseline": {"submissions": len(orders), "cancellations": len(cancels), "resting_at_cut": 1, "fills": 0,
                     "slots_with_strict_through_trades": slots_with_through_prints,
                     "maximum_btc_trade_quantity_strictly_through_one_resting_order": max_through_qty/BTC},
        "configured_start_control": {"startpricex_USDT": str(plan), "price_rule": "opening observed ask + publisher $100 offset + one penny",
                                     "fill_quantity_BTC": quantity/BTC, "fill_price_USDT": fill_px/CENTS, "fee_USDT": fee,
                                     "depth_at_touch_BTC": q[4][1]/BTC, "elapsed_seconds_until_failure": 4,
                                     "position_at_failure_BTC": configured["inventory"]/BTC,
                                     "native_failure": configured["sourceErrors"][0][1]},
        "interpretation": "The archived entry executes and the active sell path raises a native ReferenceError before it can submit an exit. The default no-fill run does not exercise that path. A strategy rewrite would require semantic choices about variables that the author's active path never initializes.",
        "proof": {**{k:v for k,v in result.items() if k != "results"},
                  "identical_receipt_sha256": hash_of(first_path.name),
                  "verifier_sha256": sha256(Path(__file__).read_bytes()).hexdigest(), "sandbox": isolation}
    }
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("SHA256", sha256(out.read_bytes()).hexdigest(), "baseline", report["baseline"])


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
