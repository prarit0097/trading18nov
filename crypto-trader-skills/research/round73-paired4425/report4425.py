"""Independently check the paired-wallet bounded replay and publish its disposition."""
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import sys


def main(folder, target):
    inputs = json.loads((folder/"scope4425.json").read_bytes(),parse_float=D)
    first = (folder/"receipt4425.json").read_bytes()
    assert first == (folder/"repeat4425.json").read_bytes()
    trace = json.loads(first,parse_float=D)
    opening = trace["opening"]["calls"]
    locks = [c for c in opening if c[1] == "cross"]
    assert locks == [["wallet0", "cross", True,"BTCUSDT"],["wallet1","cross",False,"BTCUSDT"]]
    assert [c[2:] for c in opening if c[1] == "leverage"] == [[50], [50]]

    ask, bid = (inputs["initial_quote"][key] for key in ("ask_price","bid_price"))
    quantity = (D(5)*50*D("0.99")/(2*ask-bid)).quantize(D("0.001"),rounding="ROUND_DOWN")
    assert quantity == inputs["quantity"] == D("0.022")
    long_entry, short_entry = inputs["entry_prices"]
    fee = inputs["fixture_taker_fee"]
    maint = inputs["fixture_maintenance"]
    funded = sum(quantity*D(x["rate"])*D(x["mark"]) for x in inputs["funding_fixture"])
    assert funded == sum(D(x["long_debit_short_credit"]) for x in inputs["funding_fixture"])
    assert len(inputs["funding_fixture"]) == 2
    long_liquid = (long_entry*(1+fee)-D(5)/quantity+funded/quantity)/(1-maint)
    short_liquid = (short_entry*(1+D(1)/50)+funded/quantity)/(1+maint)
    mark = inputs["trigger"]["mark_price"]
    for modeled, independently_calculated in zip(inputs["trigger"]["liquidation_prices"],(long_liquid,short_liquid),strict=True):
        assert abs(modeled-independently_calculated) < D("1e-10")
    assert long_liquid < mark <= long_liquid+10
    long_stop, short_stop = [c[2] for c in opening if c[1] == "protect"]
    assert abs(long_stop["stopPrice"]-(inputs["opening_liquidation_prices"][0]+10)) < D(".01")
    assert abs(short_stop["stopPrice"]-(inputs["opening_liquidation_prices"][1]-10)) < D(".01")
    assert long_stop["stopPrice"]-long_stop["price"] == short_stop["price"]-short_stop["stopPrice"] == 9
    assert long_stop["stopPrice"] < mark
    assert trace["orphan"]["halt"] == "orphan-close"
    assert trace["hypothetical_second_market_overwrites_filters"]["minQty"] == D("0.01")
    bid_quote, ask_quote = inputs["post_poll_quote_witnesses"]
    assert min(D(bid_quote["bid_amount"]), D(ask_quote["ask_amount"])) >= quantity
    assert len(inputs["quote_snapshot_crosschecks"]) == 5

    pretty_inputs = json.loads((folder/"scope4425.json").read_bytes())
    out = {
        "coverage": [[4425, "Pending · BTC dual-wallet source orders and mark fallback replayed",
                      "Publisher-identical JavaScript requests a 0.022 BTC pair on a modeled two-wallet setup using archived USD-M top quotes and triggers both market-flatten requests at a verified historical mark. Static stops, target queue, margin state and native acknowledgments lack a validated joint fill sequence. No scored P&L."]],
        "results": [],
        "scope": "October 1 is the first public monthly sample following the September 8, 2020 revision. Exact FMZ JavaScript with fixture wallet, margin, market metadata, and order acknowledgments. Source closures are requests only. The account emulator neither models target/stop priority nor claims actual fills.",
        "pinned_source": "https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E5%B8%81%E5%AE%89%E6%B0%B8%E7%BB%AD%E5%8F%8C%E8%B4%A6%E6%88%B7%E5%8D%95%E5%B8%81%E7%A7%8D%E5%AF%B9%E5%86%B2YNRUN.md",
        "market_sources": {
            "provider": "https://docs.tardis.dev/historical-data-details/binance-futures",
            "mark_zip": "https://data.binance.vision/data/futures/um/daily/markPriceKlines/BTCUSDT/1m/BTCUSDT-1m-2020-10-01.zip",
            "fmz_truncation": "https://www.fmz.com/bbs-topic/5447",
            "fee_assumption_reference": "https://www.binance.com/en-IN/blog/futures/421499824684902239",
        },
        "assumptions": [
            "Wallet 0 starts with 5 USDT and switches to cross, wallet 1 starts with 8 USDT and remains isolated. The source accepts new orders on simulated acknowledgments. 50x is authored.",
            "The 0.01 quote tick, 0.001 quantity step and minimum, regular 4 bp fee, 0.4% maintenance and funding attribution are model fixtures. No assertion about the chronological native exchangeInfo response ordering or authenticated account state.",
            "The hypothetical collision test makes another BTC-base instrument last and reproduces overwrite of BTC quantity and price precision. It demonstrates source behavior without treating the fixture as an October 2020 market listing.",
            "Top quotes and marks are joined in capture receipt order. Five selected BBO rows match top-of-book in the 25-level snapshots. Order latency offsets are hypothetical. Binance mark bars confirm the observed launch-day fallback minute's range.",
            "Intent to flatten both positions remains conditional on both being open at the poll. Native target fill, stop queue/activation, liquidation precedence and sequential market acknowledgments require a synchronized matching model.",
        ],
        "market_inputs": pretty_inputs,
        "offline_receipt_sha256": sha256(first).hexdigest(),
        "verification_program_sha256": {name:sha256((folder/name).read_bytes()).hexdigest()
                                         for name in ("stage4425.py","replay4425.cjs","report4425.py")},
        "controller_decisions": json.loads(first),
    }
    target.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n",encoding="utf8",newline="\n")
    print("Verified pinned source offline repeat, quantity, paired funding, liquidation fixture, stop offsets and two fallback requests.")


if __name__ == "__main__":
    main(*map(Path,sys.argv[1:]))
