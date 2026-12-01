from __future__ import annotations

import argparse
import ast
from hashlib import sha256
import json
from pathlib import Path
import re
from types import SimpleNamespace

from bs4 import BeautifulSoup


PIN = "7853bb2bf262c4567ac238d3552d97f0e50cb801"
SOURCE_FILE = "BTC-V%E5%8F%8D%E7%AD%96%E7%95%A5.md"
DOCUMENT_SHA = "2c37cfb5a50ddecb80c78a6ef4358f483a8b7c9e9ed78301da08a441a9bede07"
EXTRACT_SHA = "db3ac8393adda86204809dd1fc09b6b1c78eb482b47313db1966efeeeff025f3"
FMZ = "https://www.fmz.com/strategy/117202"
AUTHOR = "https://www.fmz.com/user/8e13fa4489380f8531589af72649dc8c"
CATEGORY = "https://www.fmz.com/square/9/s%3Atag%3APython/1"
OUTPUT = "fmz-native-round81-115-btc-v-follower.json"


def digest(body):
    return sha256(body).hexdigest()


def source_and_calls(folder):
    raw = (folder / "115.md").read_bytes()
    assert digest(raw) == DOCUMENT_SHA
    document = raw.decode("utf-8").replace("\r\n", "\n")
    code = re.search(r"``` python\n(.*?\n)```", document, flags=re.S).group(1)
    assert digest(code.encode()) == EXTRACT_SHA
    site = BeautifulSoup((folder / "strategy117202.html").read_bytes(), "html.parser")
    assert site.select_one("pre code").get_text().strip() == code.strip()
    assert any(link.get("href", "").endswith(AUTHOR.split("/")[-1]) for link in site.select("a"))
    page_text = " ".join(site.stripped_strings)
    assert re.search(r"Created\s*:\s*2018-09-17 22:00:11", page_text)
    assert re.search(r"All comments\s*\(\s*0\s*\)", page_text)
    author = BeautifulSoup((folder / "author.html").read_bytes(), "html.parser")
    author_text = " ".join(author.stripped_strings)
    assert "Digest 0 Topics 0 Strategies 1 Lives 0" in author_text
    migrated = code.replace("except timeout, error:", "except timeout as error:", 1)
    assert migrated != code
    tree = ast.parse(migrated)
    definitions = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
    assert set(definitions) == {"trade", "recServer", "main"}
    calls = sorted(
        (node.lineno, ast.unparse(node.func))
        for node in ast.walk(tree) if isinstance(node, ast.Call)
    )
    exchange_calls = [(line, name) for line, name in calls if name.startswith("exchange.")]
    wire_calls = [(line, name) for line, name in calls if name in {"c.recvfrom", "c.sendto", "eval"}]
    assert [name for _, name in exchange_calls] == [
        "exchange.GetTicker", "exchange.Buy", "exchange.Sell", "exchange.GetAccount",
        "exchange.GetAccount", "exchange.GetAccount",
    ]
    assert [name for _, name in wire_calls].count("c.recvfrom") == 2
    assert [name for _, name in wire_calls].count("eval") == 1
    return definitions, exchange_calls, wire_calls


class FakeExchange:
    def __init__(self, delayed_buy):
        self.stocks = 0.05
        self.delayed_buy = delayed_buy
        self.orders = []
        self.ticker_reads = 0

    def GetTicker(self):
        self.ticker_reads += 1
        return SimpleNamespace(Sell=100)

    def GetAccount(self):
        return SimpleNamespace(Balance=0, FrozenBalance=0, Stocks=self.stocks, FrozenStocks=0)

    def Buy(self, price, amount):
        self.orders.append(["buy", price, amount])
        if not self.delayed_buy:
            self.stocks = round(self.stocks + amount, 4)
        return f"fixture-{len(self.orders)}"

    def Sell(self, price, amount):
        self.orders.append(["sell", price, amount])
        self.stocks = round(self.stocks - amount, 4)
        return f"fixture-{len(self.orders)}"


class FakeDatagrams:
    def __init__(self, payloads):
        self.payloads = iter(payloads)
        self.acks = []

    def recvfrom(self, size):
        assert size == 1024
        item = next(self.payloads)
        if item is None:
            raise TimeoutError
        return item, ("fixture", 0)

    def sendto(self, message, sender):
        assert sender == ("fixture", 0)
        self.acks.append(message)


def fixture(definitions, payloads, delayed_buy=False):
    driver = FakeExchange(delayed_buy)
    trade = ast.Module(body=[definitions["trade"]], type_ignores=[])
    receiver = next(node for node in definitions["recServer"].body if getattr(node, "name", None) == "recSig")
    listener = ast.Module(body=[receiver], type_ignores=[])
    env = {
        "__builtins__": {"round": round},
        "Log": lambda *_: None,
        "exchange": driver,
        "pos": {"btcusdt": driver.stocks},
        "prct": 0.1,
        "timeout": TimeoutError,
        "error": OSError,
        "eval": ast.literal_eval,
    }
    exec(compile(trade, "pinned source trade", "exec"), env)
    exec(compile(listener, "pinned source recSig", "exec"), env)
    socket = FakeDatagrams(payloads)
    state = SimpleNamespace(rcv=True)
    env["recSig"](state, socket)
    assert not state.rcv
    return {"orders": driver.orders, "final_stocks": driver.stocks,
            "ack_count": len(socket.acks), "ticker_reads": driver.ticker_reads}


def report(folder):
    definitions, exchange_calls, wire_calls = source_and_calls(folder)
    switch = [None, "ok", "{'btcusdt':0.5}", "{'btcusdt':1.6}", "{'btcusdt':1.6}", "{'btcusdt':0.4}"]
    stop = fixture(definitions, switch + [""])
    flat = fixture(definitions, switch + ["{'btcusdt':0}", ""])
    stale = fixture(definitions, ["{'btcusdt':1.6}", "{'btcusdt':1.6}", "send password"], delayed_buy=True)
    assert stop == {"orders": [["buy",110,.11],["sell",-1,.12]], "final_stocks": .04, "ack_count": 4, "ticker_reads": 2}
    assert flat == {"orders": [["buy",110,.11],["sell",-1,.12],["sell",-1,.04]], "final_stocks": 0, "ack_count": 5, "ticker_reads": 3}
    assert stale == {"orders": [["buy",110,.11],["buy",110,.11]], "final_stocks": .05, "ack_count": 2, "ticker_reads": 2}
    return {
        "strategy_id": 115,
        "catalogue_source_revision": PIN,
        "sources": {
            "archived_source": f"https://github.com/fmzquant/strategies/blob/{PIN}/{SOURCE_FILE}",
            "original_fmz_listing": FMZ,
            "author_profile": AUTHOR,
            "fmz_python_tools_listing": CATEGORY,
            "fmz_order_semantics": "https://www.fmz.com/bbs-topic/9091",
            "fmz_current_pair_semantics": "https://www.fmz.com/syntax-guide/fun/trade",
        },
        "source_audit": {
            "document_sha256": DOCUMENT_SHA,
            "code_sha256": EXTRACT_SHA,
            "line_basis": "One-based lines in the exported Python source block",
            "live_preview_source_matches_export": True,
            "publisher_created_local_display": "2018-09-17 22:00:11",
            "exporter_modified_local_display": "2018-09-27 21:45:01",
            "publisher_public_comments": 0,
            "author_profile_public_strategy_count": 1,
            "author_profile_public_topics_count": 0,
            "author_profile_public_lives_count": 0,
            "exchange_call_sites": exchange_calls,
            "wire_call_sites": wire_calls,
        },
        "protocol_and_source_scope": {
            "input": "Old Python UDP receives a symbol-to-target-holdings mapping computed outside the client. No timestamp, sequence number, fill identifier, or venue identifier is read from a signal payload.",
            "local_formula": "round(external target × 0.1, 4), compared with stored rounded Stocks. Ticker is queried only after the target differs from those holdings.",
            "order_mapping": "Positive difference submits a buy limit at the observed ask plus 10; negative difference submits a market sell through the FMZ -1 convention. The configured exchange/current pair is reused, even when a different dictionary key appears. The local string 'buy-market' is unused.",
            "state": "Starting inventory and a 60-tick heartbeat refresh read the configured account. After an order the strategy rereads available Stocks without querying order status.",
            "terminal_policy": "A zero upstream target can request a complete sell. Programme termination closes the receiver thread and has no flatten/cancel path.",
            "missing_historical_inputs": [
                "Identifiable upstream producer or complete published original timestamped datagram sequence",
                "Bound FMZ venue/pair, starting holdings and fill/account updates",
                "Market quotes aligned to receipt/submit time, actual fee terms and terminal position",
            ],
        },
        "mechanics_fixture": {
            "scope": "Exact pinned trade and recSig function bodies only. Synthetic input, fake exchange and fake datagram transport, local literal parsing substitute. Original main and network never started. No economic history or performance score inferred.",
            "unchanged_target_and_termination": stop,
            "explicit_upstream_zero_before_termination": flat,
            "repeated_target_when_buy_fill_not_visible": stale,
        },
        "coverage": [[115, "Excluded · Published BTC target-position follower",
            "The original FMZ publication and pinned source verify a spot-position executor. It consumes externally calculated UDP targets and supplies no V-reversal decision formula or autonomous entry/exit policy. The published client is covered by local mechanics checks. The upstream signal strategy remains unevaluable without its producer or dated signal records and matched account/venue evidence."]],
        "results": [],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    observed = report(args.folder)
    path = args.folder / OUTPUT
    blob = (json.dumps(observed, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if args.write:
        path.write_bytes(blob)
    else:
        assert path.read_bytes() == blob
    print(f"Verified exact FMZ source and 3 socket-free fixtures. SHA-256 {digest(blob)}")
