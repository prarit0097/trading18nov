from __future__ import annotations

import argparse
import ast
from bisect import bisect_left
import csv
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from io import TextIOWrapper
import json
from pathlib import Path
import re
from zipfile import ZipFile

from bs4 import BeautifulSoup


PIN = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
FILE = "%E5%86%B2%E5%B8%81%E5%AE%89%E6%96%B0%E4%B8%8A%E5%B8%81%E5%BC%80%E7%9B%98.md"
FMZ = "https://www.fmz.com/strategy/324178"
ARCHIVE = "https://data.binance.vision/data/spot/daily/trades"
ANNOUNCEMENTS = {
    "DAR": "28c68286fe9340cd97740774b4e13af9",
    "MOVR": "cfef2fc1127d4a9fbeb8f29f4f223cf8",
    "ENS": "6dcf651bba03484b87666d49474f8c07",
}
OPENS = {
    "DAR": "2021-11-04T08:00:00+00:00",
    "MOVR": "2021-11-08T06:00:00+00:00",
    "ENS": "2021-11-10T07:00:00+00:00",
}
PAIRS = {
    "DAR": ["DARBTC", "DARBNB", "DARBUSD", "DARUSDT"],
    "MOVR": ["MOVRBTC"],
    "ENS": ["ENSBTC"],
}
OUTPUT = "fmz-native-round81-1384-binance-listing.json"


def sha(body):
    return sha256(body).hexdigest()


def original(folder):
    document = (folder / "1384.md").read_bytes()
    h_doc = sha(document)
    assert h_doc == "b53c9680909c6640b0af00566160eec148e90d8a25b285b33d0b8ea506bbcf13"
    text = document.decode("utf-8").replace("\r\n", "\n")
    code = re.search(r"``` python\n(.*?\n)```", text, re.S).group(1)
    h_code = sha(code.encode())
    assert h_code == "28f948c182d18f238e54ac794af7e6131a0a5f5157b03553dacae3f1335daa8a"
    assert "|XX|200|" in text
    soup = BeautifulSoup((folder / "fmz324178.html").read_bytes(), "html.parser")
    assert soup.select_one("pre code").get_text().strip() == code.strip()
    assert "2021/11/4" in soup.get_text() and "10%" in soup.get_text()
    tree = ast.parse(code)
    assert len(tree.body) == 1 and tree.body[0].name == "main"
    calls = sorted((n.lineno, ast.unparse(n.func)) for n in ast.walk(tree) if isinstance(n, ast.Call))
    expected = {
        "Log", "Sleep", "exchange.GetAccount", "exchange.GetCurrency", "exchange.GetTicker",
        "exchange.SetPrecision", "exchange.Buy", "exchange.Sell",
    }
    assert {name for _, name in calls} == expected
    assert [name for _, name in calls].count("exchange.Buy") == 5
    assert [name for _, name in calls].count("exchange.Sell") == 1
    return compile(tree, "digest-bound FMZ source", "exec"), {
        "document_sha256": h_doc, "extracted_python_sha256": h_code,
        "exact_fmz_public_preview_match": True, "calls": calls,
    }


def archive(folder, pair, opening):
    day = opening[:10]
    t0 = int(datetime.fromisoformat(opening).timestamp() * 1_000)
    name = f"{pair}-trades-{day}.zip"
    path = folder / name
    digest = sha(path.read_bytes())
    checksum, checksum_name = (folder / (name + ".CHECKSUM")).read_text().split()
    assert checksum == digest and checksum_name == name
    start, total_quote, total_base = [], Decimal(0), Decimal(0)
    last_t, last_id = t0, -1
    with ZipFile(path) as zipped:
        assert len(zipped.namelist()) == 1
        with zipped.open(zipped.namelist()[0]) as body:
            for idx, row in enumerate(csv.reader(TextIOWrapper(body))):
                trade_id, time_ms = int(row[0]), int(row[4])
                assert time_ms >= last_t and trade_id > last_id
                last_t, last_id = time_ms, trade_id
                if time_ms <= t0 + 120_000:
                    start.append((trade_id, time_ms, row[1], row[2], row[3], row[5]))
                    if time_ms < t0 + 15_000:
                        total_quote += Decimal(row[3])
                        total_base += Decimal(row[2])
    assert start[0][0] == 0 and start[0][1] == t0 and start[1][0] == 1
    return t0, start, {
        "archive_url": f"{ARCHIVE}/{pair}/{name}",
        "checksum_url": f"{ARCHIVE}/{pair}/{name}.CHECKSUM",
        "sha256": digest, "rows": idx + 1,
        "first_trade": trade_record(start[0], t0),
        "second_trade": trade_record(start[1], t0),
        "observed_first_15s_print_turnover_quote": str(total_quote),
        "observed_first_15s_print_turnover_base": str(total_base),
    }


def trade_record(row, t0):
    trade_id, time_ms, price, base_amount, quote_amount, buyer_maker = row
    return {
        "id": trade_id, "listing_offset_ms": time_ms - t0, "price_quote_per_base": price,
        "base_amount": base_amount, "quote_amount": quote_amount, "buyer_is_maker": buyer_maker == "True",
    }


class Fixture:
    def __init__(self, pair, rows, start_ms, cutoff_ms):
        self.pair, self.rows, self.clock, self.cutoff = pair, rows, start_ms, cutoff_ms
        self.times = [row[1] for row in rows]
        self.first, self.last, self.orders = None, None, []
        self.sell_returned_empty = False
        self.precision = None
        self.ticker_count = 0

    def GetAccount(self):
        return {}

    def GetCurrency(self):
        return self.pair

    def GetTicker(self):
        self.ticker_count += 1
        index = bisect_left(self.times, self.clock) - 1
        if index < 0:
            return None
        self.last = self.rows[index]
        if self.first is None:
            self.first = self.last
        return {"Last": float(self.last[2])}

    def SetPrecision(self, price, amount):
        self.precision = [price, amount]

    def Buy(self, price, amount):
        self.orders.append(("buy", self.clock, price, amount, self.last))
        return None

    def Sell(self, price, amount):
        self.orders.append(("sell", self.clock, price, amount, self.last))
        self.sell_returned_empty = True
        return None

    def Sleep(self, millis):
        assert millis in {20, 30, 15_000}
        self.clock += millis
        if self.clock > self.cutoff:
            raise EndWindow


class EndWindow(BaseException):
    pass


def call_fixture(code, pair, rows, t0, start_ms):
    fx = Fixture(pair, rows, start_ms, t0 + 120_000)
    env = {"exchange": fx, "Sleep": fx.Sleep, "Log": lambda *_: None, "XX": 200, "__builtins__": {}}
    exec(code, env)
    try:
        env["main"]()
    except EndWindow:
        returned = False
    else:
        returned = True
    assert fx.precision == [1, 0]
    assert len(fx.orders) in {5, 6}
    assert [x[0] for x in fx.orders[:5]] == ["buy"] * 5
    assert all(x[2] == -1 for x in fx.orders)
    assert len({x[1] for x in fx.orders[:5]}) == 1
    assert fx.orders[0][3] == 200 / float(fx.first[2])
    calls = [
        {"side": side, "listing_offset_ms": stamp - t0, "fmz_price_argument": price,
         "raw_fmz_amount": float(format(amount, ".15g")), "documented_integer_truncation": int(amount),
         "last_print": trade_record(row, t0),
         "documented_amount_unit": "quote" if side == "buy" else "base"}
        for side, stamp, price, amount, row in fx.orders
    ]
    assert returned == fx.sell_returned_empty
    if returned:
        assert fx.orders[-1][1] >= fx.orders[0][1] + 15_000
        assert float(fx.orders[-1][-1][2]) > float(fx.first[2])
        assert fx.orders[-1][3] == fx.orders[0][3] / 3
    return {
        "start_listing_offset_ms": start_ms - t0,
        "quote_poll_count": fx.ticker_count,
        "returned_with_unchecked_empty_order_status": returned,
        "unfilled_mock_calls": calls,
        "sum_truncated_quote_requests": sum(x["documented_integer_truncation"] for x in calls if x["side"] == "buy"),
    }


def report(folder):
    code, source = original(folder)
    public_openings = {}
    for asset, pairs in PAIRS.items():
        opening = OPENS[asset]
        entry = {
            "listing_utc": opening,
            "official_announcement": "https://www.binance.com/en/support/announcement/detail/" + ANNOUNCEMENTS[asset],
            "role": "Author-reported opening, historical quote pair unspecified" if asset == "DAR"
                else "Exploratory follow-on BTC-quoted listing, no author-use claim",
            "pairs": {},
        }
        for pair in pairs:
            t0, rows, witness = archive(folder, pair, opening)
            witness["first_public_print_clock_mock"] = call_fixture(code, pair, rows, t0, t0 + 1)
            witness["second_public_print_clock_alternative"] = call_fixture(code, pair, rows, t0, rows[1][1] + 1)
            entry["pairs"][pair] = witness
        public_openings[asset] = entry

    return {
        "strategy_id": 1384,
        "catalogue_source_revision": PIN,
        "coverage": [[1384, "Pending · Binance listing prints verified, original fills and full close missing",
            "Recovered six checksum-verified listing tapes: the four advertised 4 Nov 2021 DAR markets and two later BTC-quoted openings. Exact published code generates five market-buy requests and at most one partial sell request, then returns without fill confirmation. Public trades cannot determine the author's pair, executable opening book, account fills and fees, or liquidation of residual inventory. Author's 10% loss is a self-report."]],
        "results": [],
        "source_audit": source,
        "sources": {
            "original_fmz": FMZ,
            "pinned_source": f"https://github.com/fmzquant/strategies/blob/{PIN}/{FILE}",
            "fmz_binance_spot_amount_units": "https://www.fmz.com/syntax-guide/exchanges/cex/binance",
            "fmz_historical_precision_documentation": "https://www.fmz.com/bbs-topic/5447",
            "binance_public_data_schema": "https://github.com/binance/binance-public-data/",
            "binance_quote_order_qty_2019_enablement": "https://github.com/binance/binance-spot-api-docs/blob/master/CHANGELOG.md#2019-11-22",
            "binance_standard_spot_fee": "https://www.binance.com/en/support/faq/detail/115000429332",
            "binance_2021_bnb_fee_discount": "https://www.binance.com/en/support/announcement/detail/2af5831727164545b8a2c665fae8bc04",
        },
        "public_opening_prints": public_openings,
        "mechanics_scope": {
            "input_model": "Diagnostic bridge uses last archived print strictly earlier than an emulated poll. Six first-print clocks start one millisecond after declared opening; exploratory alternate clocks start one millisecond after second print. Each clock has instantaneous mock API responses and only native Sleep intervals, with a 120-second diagnostic boundary. Neither clock establishes the author's actual GetTicker response or order submit time.",
            "admission": "Buy and sell mocks record arguments and return no order ID. No fill or cost is modeled from prints. FMZ documents quote-currency market buys, base-currency market sells and precision truncation, so the amount/3 sell argument is not one-third of known bought inventory.",
            "terminal": "The sole Sell runs after a strictly higher ticker and hard-coded 15-second wait. The source returns even if Sell reports no ID. It contains no further sell, protective stop, fill-status query, or liquidation of residual holdings.",
            "cost_reference": "Binance public regular rate 10 bps per filled leg, with 2021 option of 25% discount when paying with BNB. Rates are context only. Author account tier, rebate denomination and fills are absent.",
            "data_gap": "Public file checks for DARBTC bookTicker, bookDepth and depth on Binance Vision returned 404. A no-key Tardis incremental L2 probe for the exact date returned 404. The published archives establish prints; first ID 0 and timing cannot certify offered liquidity.",
        },
    }


if __name__ == "__main__":
    argp = argparse.ArgumentParser()
    argp.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    argp.add_argument("--write", action="store_true")
    args = argp.parse_args()
    result = report(args.folder)
    path = args.folder / OUTPUT
    blob = (json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if args.write:
        path.write_bytes(blob)
    else:
        assert path.read_bytes() == blob
    print(f"Verified six official checksummed opening tapes and 12 exact source clock probes. SHA-256 {sha(blob)}")
