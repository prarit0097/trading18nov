"""Verify the exact Ghost Trend source, real full-universe rankings, and adapter limits."""

import argparse
from collections import Counter
import csv
from datetime import UTC, datetime
from decimal import Decimal, ROUND_DOWN
import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

from bs4 import BeautifulSoup

from collect_ghost4547 import DELIST, DELIST_PUBLIC_CMS, INTERVALS, PINNED, POST, REV, TRADE_DAY, code_text, sha, universe


REPORT = "fmz-native-round75-4547-ghost-trend.json"
ARCHIVE_SHA = "73c48c88925bf32e9453130281d00bcf9f21358c568330f044501a255fa6c2dc"
SOURCE_SHA = {
    4547: ("6774fdfc28cc9593e36ab71235d0320e0896ea50", "f6eb906d702d6514a6734cf87241c3eb07fb6a4b8d8eb21ebaa6a622eb61e567"),
    4548: ("a8d9c3394892e7d0a6f08fb23fcb62fbe3e42f4c", "2b694e154e59323fc5f8adff0d7c789232f27809e1c2fa5e000cc98ab833f001"),
    4549: ("5291112dc774b584cf9f4a2d2f865d2ccc659c6c", "f7fd5696da7eb77c39a76d5ff3995746e153b148f3a9c71bab990a7981faf0ea"),
}
DEFAULT_NAMES = ("leverage", "tickInterval", "orderValue", "bfCount", "isFlag", "stopSurplus", "stopSurplusCount")
MAJORS = {"BTC_USDT", "ETH_USDT"}


def ms(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp() * 1000)


def utc(milliseconds):
    return datetime.fromtimestamp(milliseconds / 1000, UTC).isoformat()


def validate_source(folder):
    codes, pages = {}, {}
    for source_id, (_, publisher, digest) in PINNED.items():
        blob = (folder / f"{source_id}.md").read_bytes()
        expected_git, expected_code = SOURCE_SHA[source_id]
        assert sha(blob) == digest
        assert hashlib.sha1(f"blob {len(blob)}\x00".encode() + blob).hexdigest() == expected_git
        codes[source_id] = text = code_text(blob)
        assert sha(text.encode()) == expected_code
        pages[source_id] = document = BeautifulSoup((folder / f"fmz-{publisher}.html").read_bytes(), "html.parser")
        assert [item.get_text().strip() for item in document.select("pre")] == [text]
    values = [int(el["value"]) for el in pages[4547].select('input[role="spinbutton"]')]
    assert values == [1, 3000, 50, 168, 0, 3, 50, 10, 10]
    forum = BeautifulSoup((folder / "fmz-9431.html").read_bytes(), "html.parser")
    for _, page, _ in PINNED.values():
        assert f"https://www.fmz.com/strategy/{page}" in forum.get_text()
    notice = json.loads((folder / "binance-sc-delist.json").read_bytes())
    assert notice["code"] == DELIST.rsplit("/", 1)[-1]
    assert "2022-06-17 09:00 (UTC)" in notice["body"] and "SC Perpetual Contract" in notice["title"]
    return codes, dict(zip(DEFAULT_NAMES, values[:7]))


def truncate(value, places=0):
    return float(Decimal(str(value)).quantize(Decimal(1).scaleb(-places), rounding=ROUND_DOWN))


class FixtureExchange:
    """No-network ABI fixture. Contract binding intentionally matches the prior native probe."""

    def __init__(self):
        self.pair = "BTC_USDT"
        self.contracts = {}
        self.account = SimpleNamespace(Balance=1000, Equity=1000)

    def SetCurrency(self, pair):
        self.pair = pair

    def SetContractType(self, code):
        self.contracts[self.pair] = code

    def SetMarginLevel(self, value):
        assert value == 1

    def GetCurrency(self):
        return self.pair

    def GetRecords(self):
        if self.contracts.get(self.pair) != "swap":
            raise RuntimeError(f"symbol {self.pair} not set contract on Futures_Binance")
        raise AssertionError("no fictitious futures records in an ABI fixture")

    def GetPosition(self):
        return []

    def GetAccount(self):
        return self.account


def runtime(codes, defaults):
    extension = SimpleNamespace()
    state = {}

    def get_set(key, *values):
        if values:
            state[key] = values[0]
        return state.get(key)

    exchanges = [FixtureExchange(), FixtureExchange()]
    inject = {**defaults, "_G": get_set, "Log": lambda *_args: None, "_C": lambda f, *args: f(*args),
              "_N": truncate, "exchange": exchanges[0], "exchanges": exchanges, "ext": extension}
    modules = {}
    for i in (4549, 4548, 4547):
        modules[i] = dict(inject)
        exec(compile(codes[i], f"{i}.md:python", "exec"), modules[i])  # Only exact hash-verified sources.
    return modules, extension, state, exchanges


def raised(cls, callback):
    try:
        callback()
    except cls as err:
        return err
    raise AssertionError(f"expected {cls.__name__}")


def native_guards(codes, defaults, symbols):
    mods, ext, state, exchanges = runtime(codes, defaults)
    err = raised(AttributeError, mods[4547]["init"])
    assert err.name == "Info"
    ext.SetCurrencyDao("ETH_USDT", 1)
    contract = raised(RuntimeError, lambda: ext.GetRecordsDao(-1, 1))
    assert str(contract) == "symbol ETH_USDT not set contract on Futures_Binance"

    def details(asset, balance):
        return {"asset": asset, "walletBalance": balance, "marginBalance": balance,
                "positionInitialMargin": "0", "openOrderInitialMargin": "0", "availableBalance": balance}

    assets = [details("USDT", "1000")]
    exchanges[0].account = SimpleNamespace(Info=SimpleNamespace(totalMarginBalance="1000", assets=assets))
    assert raised(KeyError, ext.GetAccountDao).args == ("walletBalance",)
    assets.append(details("BUSD", "0"))
    assert ext.GetAccountDao().totalMarginBalance == 1000
    mods[4547]["init"]()
    assert state["initialTotalMarginBalance"] == 1000
    assert exchanges[0].pair == symbols[-1] and exchanges[1].pair == "ETH_USDT"
    state["symbols"] = symbols
    # The per-market fallback computes the rank with short history, then winner re-index fails.
    mods[4548]["RECORDS"] = {s: [{"Time": i, "Open": 1.0} for i in range(168)] for s in symbols}
    raised(IndexError, mods[4548]["GetMaxSymbolService"])
    return {
        "missing_account_Info_produced_initialization_failure": True,
        "closed_book_ABI_fixture_pair_switch_error": str(contract),
        "pair_switch_source_adds_contract_rebind": False,
        "account_Info_fixture_USDT_only_produced_walletBalance_keyerror": True,
        "account_Info_fixture_USDT_and_zero_BUSD_margin_balance": 1000,
        "winner_reindex_fails_with_168_bars_despite_short_history_fallback": True,
        "scope": "Captured offline ABI calls. The pair binding policy reproduces the independently tested native behavior in round16; its exception is not attributed to the real June market. Account data here are synthetic schema controls.",
    }


def csv_rows(folder, name, digest):
    blob = (folder / name).read_bytes()
    assert sha(blob) == digest, name
    with ZipFile(io.BytesIO(blob)) as zip_input:
        assert len(zip_input.namelist()) == 1
        with zip_input.open(zip_input.namelist()[0]) as file:
            for row in csv.reader(io.TextIOWrapper(file, encoding="ascii")):
                if row[0].isdigit():
                    yield row


def market_set(folder, manifest, interval, months, symbols, step):
    data = {}
    for symbol in symbols:
        sequence = []
        for month in months:
            raw = f"{symbol.replace('_','')}-{interval}-{month}.zip"
            for row in csv_rows(folder, raw, manifest[raw]["sha256"]):
                open_time, close_time = int(row[0]), int(row[6])
                assert close_time - open_time + 1 == step
                sequence.append({"Time": open_time, "Open": float(row[1]), "Trades": int(row[8]),
                                 "QuoteVolume": Decimal(row[7]), "Ohlc": tuple(row[1:5])})
        data[symbol] = sequence
    timeline = [row["Time"] for row in data[symbols[0]]]
    assert all(a + step == b for a, b in zip(timeline, timeline[1:]))
    assert all([row["Time"] for row in series] == timeline for series in data.values())
    return data, timeline


def scan(codes, defaults, symbols, archive, timeline, step, start, stop, *, serviceable):
    modules, _, state, _ = runtime(codes, defaults)
    state.update(symbols=symbols, bfCount=defaults["bfCount"])
    lookback = defaults["bfCount"]
    counts, candidates, exclusions, inactive = Counter(), [], [], Counter()
    scope = [i for i, clock in enumerate(timeline) if start <= clock and clock + step <= stop]
    for i in scope:
        window = {s: archive[s][i - lookback : i + 1] for s in symbols}
        assert all(len(seq) == lookback + 1 for seq in window.values())
        unavailable = [s for s, seq in window.items() if seq[-1]["Trades"] == 0]
        inactive.update(unavailable)
        if serviceable and any(seq[0]["Trades"] == 0 or seq[-1]["Trades"] == 0 for seq in window.values()):
            exclusions.append(utc(timeline[i]))
            continue
        modules[4548]["RECORDS"] = window
        modules[4548]["GetMaxSymbolService"]()
        picked = dict(state["symbolRecord"])
        independent = max(symbols, key=lambda s: abs(archive[s][i]["Open"] - archive[s][i - lookback]["Open"])
                          / archive[s][i - lookback]["Open"])
        assert picked["symbol"] == independent
        counts[independent] += 1
        if independent in MAJORS:
            candidates.append({
                "symbol": independent, "bar_open_utc": utc(timeline[i]), "bar_open_ms": timeline[i],
                "record_safe_after_bar_completion_utc": utc(timeline[i] + step),
                "flat_account_direction": "BUY" if picked["side"] == 1 else "SELL",
                "lookback_open": picked["initPrice"], "latest_open": picked["close"],
                "absolute_return_fraction": picked["chg"], "trades_in_bar": archive[independent][i]["Trades"],
            })
    return {"total_possible_comparison_clocks": len(scope), "ranked_comparison_clocks": sum(counts.values()),
            "excluded_zero_trade_comparison_clocks": exclusions, "zero_trade_latest_bars_by_symbol": dict(inactive),
            "winner_counts_by_symbol": dict(counts), "btc_eth_candidates": candidates,
            "all_market_summed_trade_count_at_latest_bars": sum(archive[s][i]["Trades"] for s in symbols for i in scope)}


def first_venue_prints(folder, candidates):
    receipt = json.loads((folder / "binance-trade-manifest.json").read_bytes())
    books = json.loads((folder / "binance-quote-availability.json").read_bytes())
    assert list(books.values()) == [404] * 4

    def print_data(row, timestamp, bar_open):
        return {"observed_utc": utc(timestamp), "aggregate_trade_id": row[0], "price": row[1], "amount": row[2],
                "delay_ms_from_bar_boundary": timestamp - bar_open,
                "aggressor_side": "SELL" if row[6].lower() == "true" else "BUY"}

    evidence = []
    for symbol in sorted(MAJORS):
        market = symbol.replace("_", "")
        targets = sorted([x for x in candidates if x["symbol"] == symbol], key=lambda x: x["bar_open_ms"])
        name = f"{market}-aggTrades-{TRADE_DAY}.zip"
        tape = csv_rows(folder, name, receipt[name]["sha256"])
        first = None
        for row in tape:
            if not targets:
                break
            timestamp = int(row[5])
            target = targets[0]
            if timestamp < target["bar_open_ms"]:
                continue
            assert timestamp < target["bar_open_ms"] + 10_000
            observed = print_data(row, timestamp, target["bar_open_ms"])
            if first is None:
                first = observed
            if Decimal(row[1]) == Decimal(str(target["latest_open"])):
                evidence.append({"symbol": symbol, "bar_open_utc": target["bar_open_utc"],
                                 "first_aggregate_print_after_boundary": first,
                                 "first_aggregate_print_matching_official_candle_open": observed})
                targets.pop(0)
                first = None
        assert not targets, market
    assert len(evidence) == 4
    return {"raw_tape_inputs": receipt, "official_daily_book_archive_probes": books,
            "first_matched_trade_by_candidate": evidence,
            "scope": "Venue aggregate-trade print and direction evidence. These trades do not identify the source order, executable BBO, or subsequent inventory close."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    folder = args.folder
    codes, defaults = validate_source(folder)
    symbols = universe(codes[4547])
    assert len(symbols) == len(set(symbols)) == 51
    archive = (folder / "binance-archive-manifest.json").read_bytes()
    assert sha(archive) == ARCHIVE_SHA
    archive = json.loads(archive)
    assert len(archive) == 408
    ranked = {}
    for scope in INTERVALS:
        step = 900_000 if scope == "15m" else 3_600_000
        data, timeline = market_set(folder, archive, scope, ("2022-05", "2022-06"), symbols, step)
        # Trading was delisted at the right boundary. The final safety sample finishes earlier.
        active = scan(codes, defaults, symbols, data, timeline, step, ms("2022-05-16"),
                      ms("2022-06-17T08:30"), serviceable=True)
        data, timeline = market_set(folder, archive, scope, ("2022-09", "2022-10"), symbols, step)
        assert all(row["Trades"] == 0 and row["QuoteVolume"] == 0 and set(row["Ohlc"]) == {"0.003653"}
                   for row in data["SC_USDT"])
        october = scan(codes, defaults, symbols, data, timeline, step, ms("2022-10-01"),
                       ms("2022-11-01"), serviceable=False)
        ranked[scope] = {"earlier_active_basket": active, "october_archive_math_unserviceable": october,
                         "monthly_sc_post_delist_zero_trade_flat_bars": len(data["SC_USDT"])}
    candidates = ranked["15m"]["earlier_active_basket"]["btc_eth_candidates"]
    assert Counter(x["symbol"] for x in candidates) == {"BTC_USDT": 3, "ETH_USDT": 1}
    assert not ranked["1h"]["earlier_active_basket"]["btc_eth_candidates"]
    report = {
        "coverage": [[4547, "Pending · Delisted member and source-window signals verified",
                       "408 Binance candle archives cover the authored 51-market basket. SCUSDT is a zero-trade placeholder after its June 2022 delisting, so October archive winners cannot run the full deployment. Earlier serviceable 15m window yields three BTC and one ETH leader clock; 1h yields none. Source interval, historical BBO and native account/contract semantics prevent scoring."]],
        "results": [], "strategy_id": 4547, "source_revision": REV, "authored_numeric_fmz_defaults": defaults,
        "archived_markdown_type_artifact": "leverage=true in GitHub export corresponds to numeric 1 in FMZ rendered params; isFlag=false corresponds to numeric 0. Neither document specifies the scanner's candle interval.",
        "authored_symbols": symbols, "linked_git_blob_and_publisher_code_hashes": SOURCE_SHA,
        "candle_manifest_sha256": ARCHIVE_SHA, "verified_candle_zip_count": len(archive),
        "sc_delisting_utc": "2022-06-17T09:00:00+00:00", "publisher_archive_data_sc_flat_price": "0.003653",
        "scope_and_causality": "Retrospective exact selector replay at completion of observed bars, no forward read. Previous close is not used: the source compares latest and 168-back bar opens. The two periods are deliberately labeled sensitivity checks; source GetRecords(-1) inherits scanner configuration. Real market turnover is reported; October archive ranks keep zero rows solely to expose the archival issue, without trading through a delisting.",
        "native_adapter_guards": native_guards(codes, defaults, symbols), "portfolio_rank_sensitivity": ranked,
        "dated_prints": first_venue_prints(folder, candidates),
        "sources": {
            "publisher": "https://www.fmz.com/strategy/363409", "publisher_post": POST,
            "official_binance_delisting": DELIST, "official_notice_public_api": DELIST_PUBLIC_CMS,
            "official_archive": "https://github.com/binance/binance-public-data",
            "fmz_contract_binding_examples": "https://www.fmz.com/syntax-guide/fun/futures/exchange.setcontracttype",
            "fmz_record_input": "https://www.fmz.com/syntax-guide/fun/market/exchange.getrecords",
            "binance_balance_schema": "https://developers.binance.com/docs/derivatives/usds-margined-futures/account/rest-api/Account-Information-V2",
        },
    }
    payload = (json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    target = folder / REPORT
    if args.write:
        target.write_bytes(payload)
    else:
        assert target.read_bytes() == payload
    print("Verified #4547", len(archive), "official candle zips,", len(candidates), "eligible major-asset rank clocks. SHA", sha(payload))


if __name__ == "__main__":
    main()
