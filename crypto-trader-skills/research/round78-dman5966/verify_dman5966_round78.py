
"""Check the independent candle signal, raw venue receipts and closed P&L for #5966."""
from argparse import ArgumentParser
import csv
from decimal import Decimal as D
from hashlib import sha256
from io import TextIOWrapper
import json
import math
from pathlib import Path
from statistics import mean, stdev
import sys
from zipfile import ZipFile

START = 1769936400
CANDLE_SHA = "cba2c63c228bfe78417cd59870333264c5fc308121903afcd5cf09a07e8fc0c0"


def signals(file, examined):
    assert sha256(file.read_bytes()).hexdigest() == CANDLE_SHA
    with ZipFile(file) as archive:
        with archive.open(archive.namelist()[0]) as pipe:
            rows = list(csv.DictReader(TextIOWrapper(pipe, encoding="utf8", newline="")))
    assert len(rows) == 480 and len(examined) == 34
    for i, bar in enumerate(examined):
        when = START + i*180
        assert when == bar["epoch_s"] == bar["closed_at_s"]
        closed = [r for r in rows if int(r["close_time"]) < when*1000][-100:]
        assert int(closed[-1]["close_time"]) + 1 == when*1000
        assert len(closed) == 100
        values = [float(r["close"]) for r in closed]
        avg, width = mean(values), 2*stdev(values)
        prc = (values[-1] - (avg-width))/(2*width)
        assert math.isclose(prc, bar["percent_b"], abs_tol=1e-10)
        assert int(prc < 0) - int(prc > 1) == bar["signal"] == int(i == len(examined)-1)
    return {"checked_candidates": len(examined), "selected_signal": examined[-1]}


def main(args):
    sys.path.insert(0, str(args.prior_verifier.parent))
    from verify_dman5987 import AGG_SHA, METADATA_SHA, check_archive, check_window
    raw = args.first.read_bytes()
    assert raw == args.repeat.read_bytes()
    doc = json.loads(raw)
    candle = signals(args.candles,doc["causal_decision_candidates"])
    depth = check_window(args.window,doc["market_input"])
    assert doc["terminal_status"] == "TERMINATED" and doc["source_exit"] == "TIME_LIMIT"
    assert doc["open_orders_at_end"] == 0
    [trade] = doc["closed"]
    bought, sold = trade["fills"]
    order = doc["source_executor_config"]
    assert order["take_profit"] is None and order["time_limit"] == 2700
    assert order["stop_loss"] == "0.03" and order["trailing_stop"] == {"activation_price":"0.015","trailing_delta":"0.005"}
    start = int(order["timestamp"])
    assert start == trade["begin_s"] == candle["selected_signal"]["epoch_s"]
    limit, opening, closing = D(order["prices"][0]),D(bought["price"]),D(sold["price"])
    assert limit == D(doc["signal_mid"]) * D("0.999")
    assert opening == limit//D(".01")*D(".01")
    size = D(bought["amount"])
    assert size == D(sold["amount"]) == D(doc["opened_eth"]) == D(doc["closed_eth"])
    assert size == D(order["amounts_quote"][0])/limit//D(".001")*D(".001")
    assert bought["side"] == "BUY" and bought["action"] == "OPEN"
    assert sold["side"] == "SELL" and sold["action"] == "CLOSE"
    aw, bw = bought["receipt"], sold["receipt"]
    assert aw["type"] == "strict_signed_print" and aw["side"] == "sell"
    assert D(aw["price"]) < opening and size <= D(aw["amount"])
    assert bought["eligible_from_us"] <= aw["exchange_us"] <= aw["receipt_us"] == bought["filled_us"]
    assert bw["type"] == "event_grid_cross"
    assert sold["eligible_from_us"] == (start+2701)*1_000_000
    assert sold["eligible_from_us"] <= sold["filled_us"] == bw["receipt_us"] <= sold["eligible_from_us"]+250_000
    book = depth[sold["filled_us"]]
    assert int(book["timestamp"]) == bw["exchange_us"] <= bw["receipt_us"]
    assert closing == D(book["bids[0].price"])
    assert size <= D(bw["displayed_amount"]) == D(book["bids[0].amount"])
    official = check_archive(args.agg,{int(aw["id"]):aw})
    opened_fee = size*opening*D(".0002")
    closed_fee = size*closing*D(".0005")
    assert opened_fee == D(bought["fee"]) and closed_fee == D(sold["fee"])
    gross, fees = size*(closing-opening), opened_fee+closed_fee
    net = gross-fees
    assert (gross,fees,net) == tuple(D(trade[k]) for k in ("gross","fees","net"))
    assert all(not start*1_000_000<=k<=(start+2715)*1_000_000
               for k in doc["funding_timestamps_associated_with_window_us"])
    row = {
        "id": 5966, "group": "Hummingbot V3 / D-Man ETH", "market": "Binance ETHUSDT perpetual",
        "period": "2026-02-01 10:39 UTC, 45-minute replay", "exit": "Native time limit",
        "interval": "3m signal / 1 s transport", "archive_interval": "3m candles + event stream",
        "order_family": "Maker ladder + market", "repairs": "Historical clock and explicit ETH risk configuration",
        "quote_currency": "USDT", "trades": 1, "unsettled": 0, "gross_wins": int(gross>0),
        "fee_wins": int(net>0), "net_wins": int(net>0), "gross": float(gross), "fees": float(fees),
        "after_fees": float(net), "net": float(net), "funding": 0, "execution": 0,
        "gross_dd": float(max(0,-gross)), "fee_dd": float(max(0,-net)), "net_dd": float(max(0,-net)),
        "net_dd_pct": float(max(0,-net)/D(doc["starting_capital_usdt"])),
        "realized_gross": float(gross), "realized_after_fees": float(net), "realized_net": float(net),
    }
    artifact = {
        "coverage": [[5966,"Tested · D-Man V3 causal ETH signal and one closed native DCA cycle",
                      "The first admitted ETH signal in the registered 09:00–14:00 UTC screen closed 0.104 ETH at the source time limit. "
                      "The public signed maker print and closing depth checks support the 1-second execution model. "
                      "The scope isolates one source action with explicit 2,000 USDT configuration and a historical clock."]],
        "results": [row],
        "source_commit": "3351adad0a09f6a57a202219d3e52fe794672421",
        "source": "https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/controllers/directional_trading/dman_v3.py",
        "candles": "https://data.binance.vision/data/futures/um/daily/klines/ETHUSDT/3m/ETHUSDT-3m-2026-02-01.zip",
        "signed_trades": "https://data.binance.vision/data/futures/um/daily/aggTrades/ETHUSDT/ETHUSDT-aggTrades-2026-02-01.zip",
        "signed_trades_sha256": AGG_SHA, "venue_rule_fixture_sha256": METADATA_SHA,
        "replay_receipt_sha256": sha256(raw).hexdigest(), "candle_verification": candle,
        "independent_binance_agg_trade": official, "replay": doc,
        "limits": ["One causal ETH signal, one executor and one public market day.",
                   "Configured total quote budget 2,000 USDT gives the eligible executor a 1,000 USDT ladder. The cash fixture is 5,000 USDT.",
                   "Explicit static spread and target flags and the precise historical clock are test controls.",
                   "The parent take-profit default is unused by the generated native DCA executor.",
                   "The venue rule fixture is later than the replay date. Fees and execution are model assumptions.",
                   "Private queue position, actual deployment and original WLD settings remain unverified."],
    }
    args.output.write_text(json.dumps(artifact,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print("Verified first trigger, terminal quantity and P&L:",gross,fees,net)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for name in ("prior_verifier","first","repeat","candles","window","agg","output"):
        p.add_argument("--"+name.replace("_","-"),type=Path,required=True)
    main(p.parse_args())
