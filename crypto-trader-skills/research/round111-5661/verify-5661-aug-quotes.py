from argparse import ArgumentParser
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal as D
import csv
import gzip
from hashlib import sha256
import importlib.util
import json
from math import inf, nextafter
from pathlib import Path
import sys

DAY = "2024-08-01"
MARKET = "ETHUSDTM"
REPORT = "fmz-native-round111-5661-aug-bbo.json"
SIGNALS_SHA = "d0ccf9ec81259e9d16f52ce200875d0e965fef4ca53ef6dccbf977358acefa27"
TRADES_SHA = "a5222d8a6bcfdc7c11ef5533c6ed305a5c48aab23f88e8fb6968f569458ff7e8"
QUOTES_SHA = "6ffacd6a0bdf3c635ff7d48426bf7a7bfa9b4e1c871f64b68d41cfb56fdf57d7"
QUOTES_URL = "https://datasets.tardis.dev/v1/kucoin-futures/quotes/2024/08/01/ETHUSDTM.csv.gz"


def main():
    parser = ArgumentParser()
    for name in ("root", "late", "verifier", "source"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("round106", args.verifier)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.MARKET = MARKET
    m.START = int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp()) * m.SECOND
    m.END = m.START + 86400 * m.SECOND
    previous_path = args.late / "eth5661-late-signal-paths.json"
    assert m.digest(previous_path) == SIGNALS_SHA
    source = args.source
    assert m.digest(source) == m.SOURCE_DOC
    fence = chr(96) * 3
    code = source.read_text(encoding="utf-8").split(f"{fence} python\n", 1)[1].split(f"\n{fence}", 1)[0] + "\n"
    assert sha256(code.encode()).hexdigest() == m.SOURCE_CODE
    code = compile(code, "pinned FMZ 5661", "exec")
    trades_path = args.late / (DAY + ".csv.gz")
    quotes_path = args.root / (DAY + "-quotes.csv.gz")
    assert m.digest(trades_path) == TRADES_SHA
    assert m.digest(quotes_path) == QUOTES_SHA
    rows, extrema, stats = m.trade_census(trades_path)
    assert len(rows) == 1021
    for r in rows:
        lo, hi = float(r["low"]), float(r["high"])
        r["width"] = (hi - lo) / (hi + lo)
    upper = [r for r in rows if r["price"] > r["high"]]
    lower = [r for r in rows if r["price"] < r["low"] and r["boundary"] > upper[0]["boundary"]]
    assert len(upper) == 10 and len(lower) == 13
    valve = min(nextafter(r["width"], inf) for r in upper)
    eligible_prior = [r for r in rows if r["boundary"] < upper[0]["boundary"]
                      and r["price"] < r["high"] and r["width"] < valve]
    assert eligible_prior
    first_short = eligible_prior[0]
    earlier_floor = min(eligible_prior, key=lambda r: r["width"])
    assert m.utc(earlier_floor["receipt"]) == "2024-08-01T08:35:00.363740+00:00"
    candidates = ([("earliest_eligible_short", first_short, "sell"),
                   ("minimum_threshold_earlier_short", earlier_floor, "sell")]
                  + [("hypothetical_flat_long", r, "buy") for r in upper]
                  + [("hypothetical_held_long_exit", r, "sell") for r in lower])
    quotes, quote_stats = m.quote_census(quotes_path, [r for _, r, _ in candidates])
    windows = []
    for role, row, side in candidates:
        price = D(row["price"])
        assert price > 0 and price % D("0.01") == 0
        assumed_position = 1 if role.endswith("_exit") else 0
        request = m.exact_source(code, row, extrema, assumed_position, valve)
        assert request == [(MARKET, side, 3, 1, row["price"])]
        at = row["receipt"] + m.WAIT
        quote = quotes[at]
        quote_out = None
        validation = "no_causal_usable_book"
        if quote is not None:
            event, receipt, bid, ask, bid_lots, ask_lots = quote
            if event <= receipt <= at:
                assert D(str(bid)) % D("0.01") == D(str(ask)) % D("0.01") == 0
                quote_out = dict(event_utc=m.utc(event), receipt_utc=m.utc(receipt),
                                 age_us=at-receipt, bid=str(bid), ask=str(ask),
                                 bid_lots=bid_lots, ask_lots=ask_lots)
                matched = D(str(ask)) <= price and ask_lots >= 1 if side == "buy" else D(str(bid)) >= price and bid_lots >= 1
                validation = "crosses_visible_one_lot" if matched else "does_not_cross_visible_one_lot"
        is_short = role in ("earliest_eligible_short", "minimum_threshold_earlier_short")
        cut = upper[0]["receipt"] + m.WAIT if is_short else row["boundary"] + m.WIDTH
        record = dict(role=role, observed_utc=m.utc(row["receipt"]), model_arrival_utc=m.utc(at),
                      source_order=request[0], quote=quote_out, immediate_quote_result=validation,
                      positive_size_on_one_lot_grid=True, integer_limit_on_0_01_grid=True,
                      gtc_witness_window_end_utc=m.utc(cut), gtc_at_limit_contracts=0,
                      gtc_through_limit_contracts=0, first_gtc_through=None)
        windows.append((at, cut, side, price, record))
    end_of_study = max(w[1] for w in windows)
    with gzip.open(trades_path, "rt", encoding="ascii", newline="") as stream:
        for trade in csv.DictReader(stream):
            event, receipt = int(trade["timestamp"]), int(trade["local_timestamp"])
            if receipt > end_of_study:
                break
            for start, end, side, price, record in windows:
                if not start < event <= receipt <= end or side == trade["side"]:
                    continue
                traded = D(trade["price"])
                through = traded < price if side == "buy" else traded > price
                lots = int(trade["amount"])
                if traded == price:
                    record["gtc_at_limit_contracts"] += lots
                elif through:
                    record["gtc_through_limit_contracts"] += lots
                    if record["first_gtc_through"] is None:
                        record["first_gtc_through"] = dict(event_utc=m.utc(event), receipt_utc=m.utc(receipt),
                                                          id=trade["id"], price=str(traded), contracts=lots,
                                                          reported_aggressor_side=trade["side"])
    counters = {}
    for _, _, _, _, r in windows:
        counters.setdefault(r["role"], Counter())[r["immediate_quote_result"]] += 1
    assert quote_stats["valid_bbo_by_arrival"] == 24
    assert counters["hypothetical_flat_long"]["does_not_cross_visible_one_lot"] == 10
    assert counters["hypothetical_held_long_exit"]["crosses_visible_one_lot"] == 13
    assert all(w[-1]["immediate_quote_result"] == "crosses_visible_one_lot" for w in windows[:2])
    report = dict(id=5661, market=MARKET, date_utc=DAY, results=[],
                  coverage=[[5661, "Pending · August earlier short requests cross dated bids",
                             "Both earlier ETHUSDTM sell witnesses cross visible one-lot bids at 100 ms. All ten hypothetical buys miss the immediate ask, and 536 shared contracts later trade through their limit on the sell-aggressor tape. All thirteen held-long exits cross. Original polls, order admission and filled positions remain unverified."]],
                  prior_signal_sha256=SIGNALS_SHA, source_document_sha256=m.SOURCE_DOC,
                  source_python_sha256=m.SOURCE_CODE, quote_source=QUOTES_URL,
                  quote_sha256=QUOTES_SHA, trades_sha256=TRADES_SHA,
                  quote_audit=quote_stats, trade_audit=stats,
                  candidate_valve_for_diagnostic=repr(valve),
                  eligible_prior_short_prefixes=len(eligible_prior),
                  immediate_quote_summary=counters, requests=[w[-1] for w in windows],
                  scope={"clock":"Use the last BBO received by signal receipt +100 ms, requiring venue clock no later than receipt.",
                         "gtc":"Opposite-side actual prints at or strictly through the hypothetical limit after the modeled arrival. For prior short candidates the horizon ends at the first hypothetical long arrival; for long and exit candidates it ends at the next five-minute boundary. Public prints have no strategy order IDs and do not establish queue, admission, any fill or position.",
                         "config":"The original valve, actual clock, SDK version and position are unknown. Each candidate is replayed independently under an explicit seeded position. The lower breach calls are conditional on a long having existed.",
                         "rules":"Positive one contract and prices on 0.01 grid pass the displayed public ETHUSDTM rules. The original per-account checks and margin are unverified. Historical KuMEX SDK forwards negative quantity even though the order size must be positive.",
                         "quotes":"The archive records top-of-book from collector receipt. No placement or authenticated call occurred."},
                  references={"dated_tick": "https://www.kucoin.com/announcement/en-announcement-of-the-adjustment-tick-size-for-eth-usdt-margined-perpetual-contract-on-july-15-2023",
                              "current_contract_fields": "https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-all-symbols",
                              "time_in_force": "https://www.kucoin.com/support/26686562304793",
                              "trade_sign": "https://docs.tardis.dev/downloadable-csv-files/data-types",
                              "strategy": "https://www.fmz.com/strategy/207155"})
    path = args.root / REPORT
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"sha256": m.digest(path), "quote_sha256": report["quote_sha256"],
                      "counts":counters,"shorts": [w[-1] for w in windows[:2]]}))


if __name__ == "__main__":
    main()

