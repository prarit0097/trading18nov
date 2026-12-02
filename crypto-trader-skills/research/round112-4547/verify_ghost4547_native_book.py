from argparse import ArgumentParser
from collections import Counter
import csv
from datetime import datetime
from decimal import Decimal as D
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
from urllib.parse import urlencode
from zipfile import ZipFile

DAY = 1654041600000
SCANNER_MS = 15_000
ROUTE_MS = 40
BASE = D("1000")
FEE = D("0.0004")
BOOK = "https://api.tardis.dev/v1/data-feeds/binance-futures"
VENUE = "https://data.binance.vision/data/futures/um"
PROVIDER = "https://cryptostruct.com"
EXACT_CASE_DAY = "2022-06-14"
IDS = {"BTCUSDT": 67824, "ETHUSDT": 67825}
NATIVE_HASH = {
    0: "333956d68f12b83e73213425e747b794c73ad748cdf40d9f7cddb4319ca17840",
    30: "f1081d0af54081ddcd06b222dfa9d5c7f2317b260529634807d36b1743fa5543",
}


def digest(payload):
    return sha256(payload).hexdigest()


def milliseconds(capture):
    return round(datetime.fromisoformat(capture).timestamp() * 1_000_000)


def source_book_url(offset):
    filters = [{"channel": channel, "symbols": ["axsusdt"]}
               for channel in ("depthSnapshot", "depth", "bookTicker", "trade")]
    return BOOK + "?" + urlencode({
        "from": "2022-06-01", "offset": offset,
        "filters": json.dumps(filters, separators=(",", ":")),
    })


def read_native(folder, minute):
    file = folder / f"tardis-axsusdt-20220601-minute{minute:03}.jsonl"
    raw = file.read_bytes()
    assert digest(raw) == NATIVE_HASH[minute]
    events = []
    for line in raw.splitlines():
        if not line:
            continue
        capture, body = line.decode().split(" ", 1)
        event = json.loads(body)
        market, kind = event["stream"].split("@", 1)
        assert market == "axsusdt"
        values = event["data"]
        assert kind == "depthSnapshot" or values["s"] == "AXSUSDT"
        events.append((milliseconds(capture), kind, values))
    assert all(a[0] <= b[0] for a, b in zip(events, events[1:]))
    return events


def book_at(events, poll):
    snapshots = [(clock, data) for clock, kind, data in events
                 if kind == "depthSnapshot" and clock <= poll * 1000]
    assert len(snapshots) == 1
    received, snapshot = snapshots[0]
    sequence = snapshot["lastUpdateId"]
    asks = {D(p): D(q) for p, q in snapshot["asks"]}
    bids = {D(p): D(q) for p, q in snapshot["bids"]}
    applied = 0
    for local, kind, update in events:
        if local > poll * 1000:
            break
        if kind != "depth@0ms" or update["u"] <= sequence:
            continue
        assert update["pu"] == sequence and update["T"] <= poll
        for levels, keys in ((asks, "a"), (bids, "b")):
            for price, amount in update[keys]:
                p, n = D(price), D(amount)
                if n:
                    levels[p] = n
                else:
                    levels.pop(p, None)
        sequence = update["u"]
        applied += 1
    assert applied > 0 and min(asks) > max(bids)
    return sorted(asks.items()), bids, {
        "snapshot_exchange_ms": snapshot["T"],
        "snapshot_received_us": received,
        "snapshot_start_ask_levels": len(snapshot["asks"]),
        "snapshot_start_bid_levels": len(snapshot["bids"]),
        "applied_native_depth_updates": applied,
        "last_depth_update_id": sequence,
    }


def bbo_at(events, now):
    quotes = [(stamp, data) for stamp, kind, data in events if kind == "bookTicker"]
    received, active = max(((stamp, data) for stamp, data in quotes if stamp <= now * 1000),
                           key=lambda row: row[1]["u"])
    _, exchange = max(((stamp, data) for stamp, data in quotes if data["T"] <= now),
                      key=lambda row: row[1]["u"])
    assert active["T"] <= now
    assert all(active[key] == exchange[key] for key in ("b", "B", "a", "A"))
    bid, ask = D(active["b"]), D(active["a"])
    bid_size, ask_size = D(active["B"]), D(active["A"])
    assert 0 < bid < ask and min(bid_size, ask_size) > 0
    return {"exchange_time_ms": active["T"], "received_us": received,
            "observer_update_id": active["u"], "exchange_time_update_id": exchange["u"],
            "bid": bid, "ask": ask,
            "bid_size": bid_size, "ask_size": ask_size}


def signed_rows(folder, file, checksum_file, basename):
    path = folder / file
    want, name = (folder / checksum_file).read_text().split()
    actual = digest(path.read_bytes())
    assert actual == want and name == basename
    with ZipFile(path) as zipped, zipped.open(zipped.namelist()[0]) as source:
        records = [row for row in csv.reader(TextIOWrapper(source, encoding="ascii")) if row[0].isdigit()]
    return records, want


def catalog(folder):
    archive, hashes = {}, {}
    for symbol, number in IDS.items():
        stem = f"{number}.json"
        search = f"cs-search-{symbol.lower()}.json"
        calendar = "cs-calendar-" + stem
        daily = "cs-days-" + stem
        for name in (search, calendar, daily):
            hashes[name] = digest((folder / name).read_bytes())
        found, = [row for row in json.loads((folder/search).read_bytes())["results"]
                  if row["instrument_id"] == number and row["type"] == "perpetual"
                  and row["code"] == symbol and row["exchange"]["code"] == "binance_swap"]
        views = [json.loads((folder / name).read_bytes()) for name in (calendar, daily)]
        day_sizes = [next(row["size"] for row in view["days"] if row["date"] == EXACT_CASE_DAY)
                     for view in views if view["instrument_id"] == number]
        assert len(day_sizes) == 2 and day_sizes[0] == day_sizes[1] > 0
        archive[symbol] = {
            "instrument_id": number, "compressed_bytes": day_sizes[0],
            "capture_start_day": found["data"]["first_day"],
            "calendar_url": f"{PROVIDER}/api/instrument/{number}/calendar?month=2022-06",
            "days_url": f"{PROVIDER}/api/instrument/{number}/days?limit=4&before=2022-06-16",
            "search_url": f"{PROVIDER}/api/search?q={symbol}&venue=binance_swap&class=perpetual",
        }
    for name in ("cs-samples.json", "cs-quote-june14.json"):
        hashes[name] = digest((folder / name).read_bytes())
    samples = json.loads((folder / "cs-samples.json").read_bytes())["files"]
    assert not any(s["instrumentId"] in IDS.values() and s["date"] == EXACT_CASE_DAY for s in samples)
    quote = json.loads((folder / "cs-quote-june14.json").read_bytes())
    assert quote["items_available"] == 2 and quote["missing"] == []
    assert quote["total_cents"] == 200 and quote["currency"] == "EUR"
    assert {i["instrument_id"] for i in quote["available"] if i["date"] == EXACT_CASE_DAY} == set(IDS.values())
    return {"instruments": archive, "quote_total_eur": "2.00", "date": EXACT_CASE_DAY,
            "free_sample_on_target_day": False, "captured_response_sha256": hashes,
            "quote_url": PROVIDER + "/api/quote",
            "documentation": PROVIDER + "/docs/api",
            "qualification": "Keyless file catalogue and price quote only. The named June 14 L2 file payloads were not delivered, and continuous coverage at the four BTC/ETH decisions has not been inspected."}


def native_case(exact, codes, defaults, ranks, entry_feed, close_feed, high):
    start, nxt, reversal = ranks[:3]
    assert [r["symbol"] for r in (start, nxt, reversal)] == ["AXS_USDT"] * 3
    assert [r["close"] for r in (start, nxt, reversal)] == [23.69, 23.8, 23.1]
    assert all(row["side"] == 1 for row in (start, nxt, reversal))
    modules, _, state, _ = exact.runtime(codes, defaults)
    service = modules[4548]
    submit_open, submit_close = DAY + SCANNER_MS, DAY + 30*60_000 + SCANNER_MS
    asks, bids, continuity = book_at(entry_feed, submit_open)
    entry_bbo = bbo_at(entry_feed, submit_open + ROUTE_MS)
    exit_bbo = bbo_at(close_feed, submit_close + ROUTE_MS)
    results = []

    class EndAfterClose(Exception):
        pass

    class Adapter:
        quantity = D(0)
        wallet = BASE
        commission = D(0)
        entry = D(0)
        now = submit_open
        ticker = D(str(start["close"]))

        def SetCurrency(self, pair):
            assert pair == "AXS_USDT"

        def SetMarginLevel(self, leverage):
            assert leverage == defaults["leverage"] == 1

        def SetDirection(self, direction):
            self.direction = direction

        def GetTicker(self):
            return NS(Last=float(self.ticker), Buy=None, Sell=None)

        def GetPosition(self):
            if not self.quantity:
                return []
            return [NS(Info=NS(entryPrice=str(self.entry), markPrice=str(self.ticker),
                    leverage="1", liquidationPrice="0", marginType="cross",
                    positionAmt=str(self.quantity), symbol="AXSUSDT",
                    unRealizedProfit="0", positionSide="LONG"))]

        def GetAccount(self):
            def asset(name, wallet):
                return dict(asset=name, walletBalance=str(wallet), marginBalance=str(wallet),
                            positionInitialMargin="0", openOrderInitialMargin="0", availableBalance=str(wallet))
            return NS(Info=NS(assets=[asset("USDT", self.wallet), asset("BUSD", 0)]))

        def GetDepth(self):
            if self.now == submit_close and not self.quantity:
                raise EndAfterClose
            assert self.now == submit_open
            return {"Asks": [{"Price": exact_number(p), "Amount": exact_number(q)} for p,q in asks]}

        def Buy(self, price, amount, message):
            assert (self.direction, price, self.now, self.quantity) == ("buy", -1, submit_open, 0)
            self.quantity = D(str(amount))
            self.entry = entry_bbo["ask"]
            assert 0 < self.quantity <= entry_bbo["ask_size"]
            self.record(entry_bbo, amount)
            return 1

        def Sell(self, price, amount, message):
            assert (self.direction, price, self.now) == ("closebuy", -1, submit_close)
            assert 0 < D(str(amount)) == self.quantity <= exit_bbo["bid_size"]
            self.wallet += self.quantity * (exit_bbo["bid"] - self.entry)
            self.record(exit_bbo, amount)
            self.quantity = D(0)
            return 2

        def record(self, bbo, amount):
            px = bbo["ask"] if self.direction == "buy" else bbo["bid"]
            fee = D(str(amount)) * px * FEE
            self.commission += fee
            self.wallet -= fee
            results.append({"direction": self.direction, "market_sentinel": -1,
                            "scenario_submitted_ms": self.now, "modeled_arrival_ms": self.now+ROUTE_MS,
                            "base_quantity": D(str(amount)), "displayed_cross_price": px,
                            "fee_usdt": fee, "venue_bbo": bbo})

    def exact_number(n):
        return json.loads(format(n.normalize(), "f"))

    adapter = Adapter()
    for module in modules.values():
        module.update(exchange=adapter, exchanges=[adapter, adapter], LogProfit=lambda *_: None)
    state.update(defaults, isUpdate=1, totalRevenue=0, symbolRecord=start)
    service["FirstSignalService"]()
    assert state["initPrice"] == 23.69 and state["initSide"] == 1
    assert adapter.quantity == D(20) and state["num"] == 0
    adapter.now += 15*60_000
    state.update(isUpdate=1, symbolRecord=nxt)
    service["FirstSignalService"]()
    assert len(results) == 1
    adapter.ticker = high
    service["StopSurplusService"]()
    assert len(results) == 1 and service["FLAGE"] == 0
    adapter.now = submit_close
    adapter.ticker = D(str(reversal["close"]))
    state.update(isUpdate=1, symbolRecord=reversal)
    try:
        service["FirstSignalService"]()
    except EndAfterClose:
        pass
    else:
        raise AssertionError("Expected new sizing after the existing long was closed")
    assert adapter.quantity == 0 and len(results) == 2
    return {
        "entry_sizing": {"quantity_decimal_places": state["num"], "price_decimal_places": state["num2"],
                         "ask_levels_visible_to_callback": len(asks), "best_ask_at_depth_poll": asks[0],
                         "best_bid_price_at_depth_poll": max(bids), "continuity": continuity},
        "decisions": [{**row, "scenario_decision_ms": row["bar_open_ms"]+900_000+SCANNER_MS}
                      for row in (start, nxt, reversal)],
        "position_state": {"entry_reference_price": state["initPrice"], "initial_side": 1,
                           "take_profit_flag_after_high_upper_bound": service["FLAGE"],
                           "closed_leg_terminal_quantity": str(adapter.quantity),
                           "whole_strategy_terminal_position_verified": False},
        "no_take_profit": {"verified_signed_candle_high_upper_bound": high,
                           "rounded_entry_for_trigger": exact.truncate(float(adapter.entry), state["num2"]),
                           "threshold_fraction": D(str(defaults["stopSurplus"]))/100},
        "orders": results, "starting_balance_usdt": BASE, "gross_usdt": (exit_bbo["bid"]-entry_bbo["ask"])*D(20),
        "modeled_commission_usdt": adapter.commission, "fee_fraction": FEE,
        "end_equity_usdt": adapter.wallet, "net_usdt": adapter.wallet-BASE,
        "candidate_quote_is_actual": True, "order_acceptance_or_fill_observed": False,
    }


def main():
    parser = ArgumentParser()
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--research-root", required=True, type=Path)
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(args.repo / "research/round75-ghost4547"))
    import verify_ghost4547 as exact
    base = args.research_root / "round75/ghost4547/reproducibility"
    codes, defaults = exact.validate_source(base)
    rank_path = folder / "june1-exact-selector.json"
    ranks = json.loads(rank_path.read_bytes())
    assert len(ranks) == 96
    manifest_bytes=(base/"binance-archive-manifest.json").read_bytes()
    assert digest(manifest_bytes)==exact.ARCHIVE_SHA
    digest_15m=json.loads(manifest_bytes)["AXSUSDT-15m-2022-06.zip"]["sha256"]
    trade_bars=list(exact.csv_rows(base, "AXSUSDT-15m-2022-06.zip", digest_15m))
    high=max(D(row[2]) for row in trade_bars if DAY<=int(row[0])<=DAY+30*60_000)
    case=native_case(exact, codes, defaults, ranks, read_native(folder,0),read_native(folder,30),high)
    entry, exit_ = case["orders"]
    t0, t1 = entry["modeled_arrival_ms"], exit_["modeled_arrival_ms"]
    mark_base = "AXSUSDT-1m-2022-06-01.zip"
    marks, mark_digest = signed_rows(folder, mark_base+".mark", mark_base+".mark.CHECKSUM", mark_base)
    fbase = "AXSUSDT-fundingRate-2022-06.zip"
    funding, funding_digest = signed_rows(folder, fbase, fbase+".CHECKSUM", fbase)
    eligible = [row for row in marks if t0 <= int(row[0]) and int(row[6])+1 < t1]
    assert len(eligible) == 29 and int(eligible[0][0]) == DAY+60_000
    cash_after_entry = BASE - entry["fee_usdt"]
    size = entry["base_quantity"]
    entry_price = entry["displayed_cross_price"]
    equity = [BASE, cash_after_entry]
    equity += [cash_after_entry+(D(row[4])-entry_price)*size for row in eligible]
    equity.append(case["end_equity_usdt"])
    peak = BASE
    max_abs_dd = max_frac_dd = D(0)
    for value in equity:
        peak = max(peak, value)
        max_abs_dd = max(max_abs_dd, peak-value)
        max_frac_dd = max(max_frac_dd, (peak-value)/peak)
    fy = sorted(int(row[0]) for row in funding)
    assert not any(t0 <= time <= t1 for time in fy)
    prior_funding, next_funding = max(time for time in fy if time < t0), min(time for time in fy if time > t1)
    rest = json.loads((folder/"aux-axs-funding-rest.json").read_bytes())
    for time in [prior_funding, next_funding]:
        value = next(D(row["fundingRate"]) for row in rest if row["fundingTime"] == time)
        assert next(D(row[-1]) for row in funding if int(row[0]) == time) == value
    case["funding"] = {"signed_schedule_sha256": funding_digest, "prior_ms": prior_funding, "next_ms": next_funding,
                       "usd_cashflow": "0", "signed_archive": VENUE+"/monthly/fundingRate/AXSUSDT/"+fbase,
                       "public_rest_matches_both_rates": True}
    case["marked_drawdown"] = {"signed_archive_sha256": mark_digest, "complete_mark_minutes": len(eligible),
                               "closing_mark_peak_to_trough_usdt": max_abs_dd,
                               "closing_mark_peak_to_trough_fraction": max_frac_dd,
                               "signed_candle_archive": VENUE+"/daily/markPriceKlines/AXSUSDT/1m/"+mark_base,
                               "cadence": "Complete one-minute marks fully inside modeled exposure plus initial and terminal equity. Intraminute drawdown is unmeasured."}
    case["clock_assumptions"] = {"simulated_scanner_delay_ms":SCANNER_MS,"simulated_route_delay_ms":ROUTE_MS,
        "trading_candle_period_ms":900_000,"causality":"Use only completed signed candles for selection and delivered native depth for sizing. For both marketable order witnesses, exchange-clock and received-clock best prices and displayed sizes agree at both execution cutoffs. A 15-second scanner delay is a stated sensitivity, not the author's measured timing."}
    assert case["net_usdt"] == case["gross_usdt"]-case["modeled_commission_usdt"]
    report={"strategy_id":4547,
      "coverage":[[4547,"Pending · native June AXS depth supports a modeled long close",
        "Signed 51-market ranks and real Binance USDⓈ-M AXS book events support a modeled 20-AXS long and reversal close on June 1 with full displayed quantity. The historical scanner, deployed FMZ adapter, actual fills and account fee remain unverified. CryptoStruct separately lists both needed June 14 BTC/ETH tick files, which require paid access."]],
      "results":[], "source_revision":exact.REV, "pinned_sources_sha256":exact.SOURCE_SHA,
      "source_defaults":defaults, "signed_candle_manifest_sha256":exact.ARCHIVE_SHA,
      "axs_candle_sha256":digest_15m, "selector_output_sha256":digest(rank_path.read_bytes()),
      "conditional_axs_long_close":case,
      "native_receipts":{str(offset):{"source_url":source_book_url(offset),"sha256":value}
                         for offset,value in NATIVE_HASH.items()},
      "june14_btc_eth_catalogue":catalog(folder),
      "sources":{
        "tardis_native_feed": "https://docs.tardis.dev/historical-data-details/binance-futures",
        "dated_regular_taker_fee": "https://www.binance.com/en/support/announcement/detail/88ee9834fef947de96e01b77e888414e",
        "signed_binance_market_archive": "https://github.com/binance/binance-public-data",
        "fmz": "https://www.fmz.com/strategy/363409",
      },
      "limits":[
        "June 1 is a different market and day from the June 14 BTC/ETH witness. First-day selection was chosen using published 51-market ranking and free order-book availability before inspecting the AXS book.",
        "FMZ contract retention, BUSD zero, 1,000 USDT base wallet and the numerical precision wrapper are explicit scenario assumptions. Exchange book display supports capacity at the modeled time. Exchange acknowledgements, queue behavior, competing orders, market impact and author receipts are absent.",
        "Source then attempts to size the reverse short. The existing long close is complete in the scenario, but the new short and overall terminal portfolio are outside this witness. No scored strategy row is created.",
      ]}
    output=folder/"fmz-native-round112-4547-axs-depth-and-june14-access.json"
    payload=(json.dumps(report,indent=2,ensure_ascii=False,default=str)+"\n").encode()
    output.write_bytes(payload)
    print(output.name,digest(payload))
    print(json.dumps(case,indent=2,default=str))

if __name__=="__main__":
    main()
