"""Run pinned FMZ callbacks on June 14, 2022 with causally delayed trade-print scenarios."""
import argparse
from bisect import bisect_right
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import sys
from types import SimpleNamespace

D = Decimal
MAJORS = ("BTC_USDT", "ETH_USDT")
BAR_MS = 900_000
BUY = {"buy", "closesell"}

class SegmentFinished(Exception):
    pass

class Tape:
    def __init__(self, prior, archive, market, manifest):
        name = f"{market.replace('_','')}-aggTrades-2022-06-14.zip"
        self.timestamps, self.prices, self.ids, self.amounts, self.buy = [], [], [], [], []
        self.receipt = manifest[name]
        for row in prior.csv_rows(archive, name, self.receipt["sha256"]):
            stamp = int(row[5])
            if stamp >= prior.ms("2022-06-14T04:10"):
                break
            self.timestamps.append(stamp)
            self.ids.append(int(row[0]))
            self.prices.append(row[1])
            self.amounts.append(row[2])
            self.buy.append(row[6].lower() == "false")
        assert all(a <= b for a, b in zip(self.timestamps, self.timestamps[1:]))
        assert all(a < b for a, b in zip(self.ids, self.ids[1:]))

    def last(self, clock):
        index = bisect_right(self.timestamps, clock) - 1
        assert index >= 0
        return self.timestamps[index], D(self.prices[index])

    def opening_evidence(self, clock, expected):
        start = bisect_right(self.timestamps, clock - 1)
        end = bisect_right(self.timestamps, clock + 10_000)
        def event(i):
            return dict(clock_ms=self.timestamps[i], price=self.prices[i], id=self.ids[i])
        return dict(first=event(start),
                    first_matching_official_open=event(next(i for i in range(start, end)
                                                             if D(self.prices[i]) == expected)))

    def consume(self, arrival, is_buy, quantity):
        taken, prices_times_quantity = [], D(0)
        index = bisect_right(self.timestamps, arrival)
        for i in range(index, bisect_right(self.timestamps, arrival + 1000)):
            if self.buy[i] != is_buy:
                continue
            amount = min(quantity, D(self.amounts[i]))
            taken.append(dict(id=self.ids[i], time_ms=self.timestamps[i], price=self.prices[i],
                              printed_amount=self.amounts[i], modeled_amount=str(amount)))
            prices_times_quantity += D(self.prices[i]) * amount
            quantity -= amount
            if quantity == 0:
                return taken, prices_times_quantity
        raise AssertionError(f"Incomplete modeled print capacity after {arrival}: {quantity} remaining")

class ModelExchange:
    def __init__(self, tapes, pair, fee, quantity_places, eth_price_places, route_ms):
        self.tapes = tapes
        self.pair = pair
        self.fee = fee
        self.quantity_places = quantity_places
        self.eth_price_places = eth_price_places
        self.route_ms = route_ms
        self.quantity = D(0)
        self.wallet = D(1000)
        self.entry = self.entry_fees = D(0)
        self.orders, self.observations = [], []
        self.close_count = self.partial_count = 0
        self.clock = 0

    def SetCurrency(self, pair):
        if pair not in MAJORS:
            assert self.quantity == 0
            raise SegmentFinished(pair)
        self.pair = pair

    def GetCurrency(self):
        return self.pair

    def SetMarginLevel(self, leverage):
        assert leverage == 1

    def GetTicker(self):
        stamp, last = self.tapes[self.pair].last(self.clock)
        self.observations.append((self.clock, stamp))
        return SimpleNamespace(Last=float(last), Buy=None, Sell=None)

    def GetDepth(self):
        # DAO reads decimal lengths of asks. Values are explicit controls for unknown historic ask data.
        price_places = 1 if self.pair == "BTC_USDT" else self.eth_price_places
        return {"Asks": [{"Amount": float(D(1).scaleb(-self.quantity_places)),
                          "Price": 100 + float(D(1).scaleb(-price_places))}]}

    def GetPosition(self):
        if not self.quantity:
            return []
        mark = self.tapes[self.pair].last(self.clock)[1]
        info = SimpleNamespace(entryPrice=str(self.entry), leverage="1", liquidationPrice="0",
                               marginType="cross", markPrice=str(mark), positionAmt=str(self.quantity),
                               symbol=self.pair.replace("_",""), unRealizedProfit=str(self.quantity*(mark-self.entry)),
                               positionSide="LONG" if self.quantity > 0 else "SHORT")
        return [SimpleNamespace(Info=info)]

    def GetAccount(self):
        unrealized = D(0)
        if self.quantity:
            unrealized = D(self.GetPosition()[0].Info.unRealizedProfit)
        assets = [
            dict(asset=asset, walletBalance=str(wallet), marginBalance=str(margin),
                 positionInitialMargin="0", openOrderInitialMargin="0", availableBalance=str(margin))
            for asset, wallet, margin in (("USDT", self.wallet, self.wallet + unrealized), ("BUSD", 0, 0))
        ]
        return SimpleNamespace(Info=SimpleNamespace(assets=assets, totalMarginBalance=str(self.wallet + unrealized)))

    def SetDirection(self, direction):
        self.direction = direction

    def Buy(self, price, amount, message):
        assert self.direction in BUY
        return self.order(price, amount)

    def Sell(self, price, amount, message):
        assert self.direction not in BUY
        return self.order(price, amount)

    def order(self, price, amount):
        assert price == -1
        quantity = D(str(amount))
        assert quantity > 0 and quantity % D("0.001") == 0
        is_buy = self.direction in BUY
        arrival = self.clock + self.route_ms
        fills, notional = self.tapes[self.pair].consume(arrival, is_buy, quantity)
        px = notional / quantity
        paid_fee = notional * self.fee
        record = dict(pair=self.pair, action=self.direction, quantity=str(quantity),
                      submitted_ms=self.clock, modeled_arrival_ms=arrival, assigned_prints=fills,
                      assigned_price=str(px), fee_usdt=str(paid_fee), notional_usdt=str(notional))
        self.clock = fills[-1]["time_ms"]
        if self.direction in ("closesell", "closebuy"):
            assert self.quantity * (1 if is_buy else -1) < 0 and quantity <= abs(self.quantity)
            gross = (px - self.entry) * quantity * (1 if self.quantity > 0 else -1)
            prorated_entry_fee = self.entry_fees * quantity / abs(self.quantity)
            self.entry_fees -= prorated_entry_fee
            self.wallet += gross
            self.quantity += quantity * (1 if is_buy else -1)
            self.close_count += self.quantity == 0
            self.partial_count += self.quantity != 0
            record.update(gross_closed_usdt=str(gross), net_closed_usdt=str(gross-paid_fee-prorated_entry_fee))
        else:
            assert self.quantity == 0 and notional >= D(5)
            self.quantity = quantity * (1 if is_buy else -1)
            self.entry = px
            self.entry_fees = paid_fee
        self.wallet -= paid_fee
        self.orders.append(record)
        return len(self.orders)

def run_segment(prior, codes, defaults, symbols, tapes, timeline, data, first, fee, size_places, latency):
    scanner_ms, route_ms = latency
    modules, _, state, _ = prior.runtime(codes, defaults)
    service = modules[4548]
    symbol = next(s for s in MAJORS if data[s][first]["Time"] == timeline[first] and
                  abs(data[s][first]["Open"] / data[s][first-168]["Open"] - 1) ==
                  max(abs(data[s2][first]["Open"] / data[s2][first-168]["Open"] - 1) for s2 in symbols))
    adapter = ModelExchange(tapes, symbol, fee, size_places, 2, route_ms)
    for module in modules.values():
        module.update(exchange=adapter, exchanges=[adapter, adapter], LogProfit=lambda *_: None)
    state.update(defaults, symbols=symbols, isUpdate=1, totalRevenue=0)
    decisions, next_poll = [], 0
    for i in range(first, first + 5):
        decision_clock = timeline[i] + BAR_MS + scanner_ms
        assert next_poll <= decision_clock + 3000
        while next_poll and next_poll < decision_clock:
            assert next_poll >= adapter.clock
            adapter.clock = next_poll
            service["StopSurplusService"]()
            next_poll = adapter.clock + defaults["tickInterval"]
        decision_clock = max(decision_clock, next_poll)
        adapter.clock = decision_clock
        service["RECORDS"] = {s: data[s][i-168:i+1] for s in symbols}
        assert all(row["Trades"] > 0 for seq in service["RECORDS"].values()
                   for row in (seq[0], seq[-1]))
        service["GetMaxSymbolService"]()
        decision = dict(state["symbolRecord"], bar_open_ms=timeline[i], decision_ms=decision_clock)
        decisions.append(decision)
        try:
            service["FirstSignalService"]()
        except SegmentFinished as stop:
            assert adapter.quantity == 0 and stop.args[0] == decision["symbol"]
            break
        service["StopSurplusService"]()
        next_poll = adapter.clock + defaults["tickInterval"]
    else:
        raise AssertionError("Expected parsed cross-market rotation to end modeled segment")
    assert fee > 0 and all(received <= observed for observed, received in adapter.observations)
    return dict(start_symbol=symbol, start_bar_ms=timeline[first], fee_fraction=str(fee),
                assumed_ask_quantity_places=size_places, scanner_delay_ms=scanner_ms,
                order_route_delay_ms=route_ms, decisions=decisions, orders=adapter.orders,
                fully_closed_positions=adapter.close_count, partial_exit_orders=adapter.partial_count,
                end_quantity=str(adapter.quantity), net_closed_usdt=str(adapter.wallet - 1000),
                prior_print_ticker_observations=len(adapter.observations))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--round75-verifier", type=Path, required=True)
    parser.add_argument("--official-receipts", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.round75_verifier))
    import verify_ghost4547 as prior
    directory = args.archive
    codes, defaults = prior.validate_source(directory)
    symbols = prior.universe(codes[4547])
    assert len(symbols) == len(set(symbols)) == 51
    raw = (directory / "binance-archive-manifest.json").read_bytes()
    assert prior.sha(raw) == prior.ARCHIVE_SHA
    manifest = json.loads(raw)
    data, timeline = prior.market_set(directory, manifest, "15m", ("2022-05", "2022-06"), symbols, BAR_MS)
    scan = prior.scan(codes, defaults, symbols, data, timeline, BAR_MS, prior.ms("2022-05-16"),
                      prior.ms("2022-06-17T08:30"), serviceable=True)
    candidates = scan["btc_eth_candidates"]
    assert Counter(c["symbol"] for c in candidates) == {"BTC_USDT":3, "ETH_USDT":1}
    tape_manifest = json.loads((directory / "binance-trade-manifest.json").read_bytes())
    tapes = {s: Tape(prior, directory, s, tape_manifest) for s in MAJORS}
    for candidate in candidates:
        candidate["signed_aggregate_open_evidence"] = tapes[candidate["symbol"]].opening_evidence(
            candidate["bar_open_ms"], D(str(candidate["latest_open"])))
    book = json.loads(args.official_receipts.read_bytes())
    assert len([v for k, v in book.items() if k.startswith("exact:") and v["status"] == 404]) == 8
    assert "0.0400%" in book["vip_notice"]["excerpt_parts"]
    scenarios = [
        run_segment(prior, codes, defaults, symbols, tapes, timeline, data, timeline.index(candidate["bar_open_ms"]),
                    D(fee), qty, latency)
        for candidate in candidates
        for fee, qty, latency in (("0.0004", 3, (500, 40)), ("0.0004", 3, (3500, 250)),
                                  ("0.0004", 3, (16250, 1000)), ("0.0005", 3, (3500, 250)),
                                  ("0.0004", 2, (3500, 250)))
    ]
    assert all(s["fully_closed_positions"] == (2 if s["start_bar_ms"] == candidates[0]["bar_open_ms"] else 1)
               for s in scenarios)
    for s in scenarios:
        calc_times = [int(row["calc_time"]) for row in book[f"funding:{s['start_symbol'].replace('_','')}"]["records_near_replay"]]
        assert calc_times[1] < s["orders"][0]["submitted_ms"]
        assert s["orders"][-1]["assigned_prints"][-1]["time_ms"] < calc_times[2]
        s["historical_funding_cashflow_usdt"] = "0"
    report = {
        "coverage": [[4547, "Pending · Causal BTC and ETH branch exits, deployment still unverified",
                      "Exact 51-market 15m ranks and source callbacks gave four flat-start BTC/ETH segments with later reversal or rotation exits on signed Binance prints. The outcomes depend on modeled depth precision, starting portfolio, candle timing and execution. Official historical BBO/depth and the legacy FMZ adapter configuration are missing."]],
        "results": [],
        "source_revision": prior.REV,
        "pinned_git_and_code": prior.SOURCE_SHA,
        "market_archive_manifest_sha256": prior.ARCHIVE_SHA,
        "market_candle_files_verified": 102,
        "strategy_defaults": defaults,
        "prior_same_source_candle_scope_ranked_clocks": scan["ranked_comparison_clocks"],
        "candidates": candidates,
        "tape_manifest": tape_manifest,
        "tape_parsed_rows": {s: len(tape.ids) for s, tape in tapes.items()},
        "official_receipts_sha256": prior.sha(args.official_receipts.read_bytes()),
        "scenarios": scenarios,
        "settings_and_limits": [
            "Each segment starts independently flat with modeled 1000 USDT, numeric published defaults, and two logically separate FMZ roles. It runs the pinned selector, entry, exit and take-profit business callbacks with exact DAO functions on an offline simulated adapter.",
            "May–June 2022 archive ranks cover every one of the 51 instruments before SC delisted. The 15-minute setting is a sensitivity. GetRecords(-1) uses a configured interval and the historical deployment setting was not published.",
            "Ranks use only older and newly completed bar opens; 500 ms source update wait and modeled scan delays precede decisions. The exact first print matching each candidate's candle open is recorded separately. We lack the proving last-member first-arrival clock and historical API receive timestamps for a developing-bar reconstruction.",
            "Subsequent source 3-second take-profit polls use the last print at or before query time. At rotation the held major is closed before the out-of-scope alternative symbol entry. Held exposure before each initial major selection and cross-market direction inheritance are unknown.",
            "The adapter models BUSD zero and a retained swap. It supplies synthetic ask decimal lengths because the source derives sizing from the actual ask depth and the Binance archives have no June 2022 matching files. The nominal BTC tick is documented; ETH price decimals and the displayed quantity precisions are explicit model inputs.",
            "Fill proxy walks next same-aggressor-side official prints, strictly after modeled route arrival, for at most one second; consumes actual printed amounts until modeled size is satisfied. The captured prints belong to other participants and do not prove contemporaneous executable quotes. Trade source has exchange timestamps, without local receive timestamps or actual account order IDs.",
            "Binance's December 2021 futures table quotes 4 bp regular undiscounted taker fees; 5 bp is a sensitivity. Actual deployed discounts and fee tier are unknown. Official funding prints bracket every modeled exposure, so no interval cashflow occurs.",
            "Older FMZ API instructions and the round16 native simulator require resetting the futures contract after switching. Modern syntax documentation says the contract is retained and defaults to swap. This run tests the latter as a conditional modeling assumption, not a dated live-runtime proof.",
            "The June author post links all three files. The pinned strategy was modified October 1 after the June 17 SCUSDT retirement. The published links do not establish that the pinned bytes were the June deployed revision.",
        ],
        "sources": {
            "author_post": "https://www.fmz.com/bbs-topic/9431",
            "publisher_strategy": "https://www.fmz.com/strategy/363409",
            "legacy_fmz_api": "https://www.fmz.com/bbs-topic/5447",
            "current_fmz_contract_switch": "https://www.fmz.com/syntax-guide/fun/futures/exchange.setcontracttype",
            "fmz_number_truncation": "https://www.fmz.com/user-guide/strategy-framework-and-api-functions/global-functions",
            "binance_archive": "https://github.com/binance/binance-public-data",
            "binance_trade_fee": "https://www.binance.com/en/support/announcement/detail/88ee9834fef947de96e01b77e888414e",
        },
    }
    payload = (json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()
    args.output.write_bytes(payload)
    print(prior.sha(payload), len(scenarios), "scenarios")
    for s in scenarios:
        print(s["start_symbol"], prior.utc(s["start_bar_ms"]), s["fee_fraction"], s["assumed_ask_quantity_places"],
              s["scanner_delay_ms"], s["order_route_delay_ms"], s["fully_closed_positions"], s["partial_exit_orders"],
              s["net_closed_usdt"])

if __name__ == "__main__":
    main()
