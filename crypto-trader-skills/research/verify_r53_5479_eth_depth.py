"""Independently reconstruct every ETH/USD book evaluation in FMZ #5479."""

import csv
import gzip
import json
import re
import sys
from datetime import UTC, datetime
from decimal import Decimal as D
from gzip import open as gzip_open
from hashlib import sha256
from heapq import merge
from pathlib import Path
from urllib.parse import unquote
from zipfile import ZipFile

EXCHANGES = ("bitfinex", "okcoin")
SYMBOLS = ("ETHUSD", "ETH-USD")
MIDNIGHT = int(datetime(2019, 12, 1, tzinfo=UTC).timestamp()) * 1_000_000
START, END, DELAY = MIDNIGHT + 300_000_000, MIDNIGHT + 86_400_000_000, 200_000
LEVELS = (
    "asks[0].price",
    "asks[0].amount",
    "bids[0].price",
    "bids[0].amount",
    "asks[1].price",
    "asks[1].amount",
    "bids[1].price",
    "bids[1].amount",
)


def sha(data):
    return sha256(data).hexdigest()


def feed(filename, exchange, symbol):
    with gzip_open(filename, "rt", encoding="utf-8", newline="") as stream:
        rows = csv.reader(stream)
        header = next(rows)
        assert tuple(header[4:12]) == LEVELS
        previous = 0
        for market, instrument, venue_time, local_time, *q in rows:
            assert market == exchange and instrument == symbol
            receive = max(int(venue_time), int(local_time))
            assert receive >= previous
            previous = receive
            if MIDNIGHT <= receive < END:
                yield receive, q[2], q[4], q[5], q[6], q[7]


def independent_decisions(paths):
    streams = list(map(feed, paths, EXCHANGES, SYMBOLS))
    fronts = [next(stream) for stream in streams]
    current = [None, None]
    depth = [0, 0]
    accounts = [0, 0]
    completed = [0, 0]
    ages = [0, 0]
    max_ratios = [0, 0]
    terminal = [None, None]
    witness = sha256()

    def observed(i, at):
        while fronts[i] and fronts[i][0] <= at:
            current[i], fronts[i] = fronts[i], next(streams[i], None)
        q = current[i]
        assert q and q[0] <= at
        depth[i] += 1
        ages[i] = max(ages[i], at - q[0])
        terminal[i] = [at, q[0]]
        witness.update(f"{i},{at},{q[0]}\n".encode())
        return q

    for n, at in enumerate(range(START, END, 4 * DELAY)):
        sell = n % 2
        buy = 1 - sell
        sell_q = observed(sell, at + DELAY)
        accounts[sell] += 1
        buy_q = observed(buy, at + 3 * DELAY)
        if at + 4 * DELAY >= END:
            break
        accounts[buy] += 1
        qty = min(float(sell_q[5]), float(buy_q[3]), 10, 5000 / float(buy_q[2]))
        ratio = float(sell_q[4]) / float(buy_q[2])
        assert qty > 0 and ratio < 1.02
        max_ratios[sell] = max(max_ratios[sell], ratio)
        completed[sell] += 1
    events = {
        "depth": depth,
        "accounts": accounts,
        "completed": completed,
        "maxRate": max_ratios,
        "maxBookAge": ages,
        "submissions": [],
        "terminal": terminal,
        "cutoff": END,
        "depth_witness_sha256": witness.hexdigest(),
    }
    return events


def marks(paths):
    def sequence(path, exchange, symbol, venue):
        return ((r[0], venue, D(r[1])) for r in feed(path, exchange, symbol))

    bids = [None, None]
    starting = peak = None
    max_dd = max_pct = D(0)
    for t, venue, bid in merge(
        *(
            sequence(path, exchange, symbol, no)
            for no, (path, exchange, symbol) in enumerate(
                zip(paths, EXCHANGES, SYMBOLS, strict=True)
            )
        )
    ):
        if t < START:
            bids[venue] = bid
            continue
        if starting is None:
            assert all(x and x > 0 for x in bids)
            starting = peak = D(10000) + 10 * sum(bids)
        bids[venue] = bid
        marked = D(10000) + 10 * sum(bids)
        peak = max(peak, marked)
        max_dd = max(max_dd, peak - marked)
        max_pct = max(max_pct, (peak - marked) / peak)
    return starting, marked, max_dd, max_pct


def main(root, manifest, archive, output):
    first = (root / "r53-5479-first.json").read_bytes()
    repeat = (root / "r53-5479-repeat.json").read_bytes()
    assert first == repeat
    native = json.loads(first)
    payload = (root / "r53-5479-eth-depth-input.json.gz").read_bytes()
    assert native["input_sha256"] == sha(payload)
    staged = json.loads(gzip.decompress(payload))
    assert (staged["start"], staged["end"], staged["params"]) == (
        START,
        END,
        {"minRate": 1.02},
    )
    assert native["worker_sha256"] == sha(
        (root / "replay_5479_eth_depth.cjs").read_bytes()
    )
    assert native["engine_sha256"] == sha((root / "fmz-wasm-engine.cjs").read_bytes())
    (row,) = (
        r for r in json.loads(manifest.read_bytes())["disposition"] if r["id"] == 5479
    )
    with ZipFile(archive) as book:
        raw = book.read("strategies-" + unquote(row["source"].split("/blob/", 1)[1]))
    assert sha(raw) == row["pinned_document_sha256"] == staged["pinned_document_sha256"]
    (source,) = re.findall(
        r"(?ms)^> Source \(javascript\)\s*^\x60{3} javascript[^\n]*\n(.*?)^\x60{3}",
        raw.decode(),
    )
    assert (
        source == staged["source"]
        and sha(source.encode()) == staged["source_sha256"] == native["source_sha256"]
    )
    witness = [item["summary"] for item in staged["markets"]]
    assert [i["id"] for i in staged["markets"]] == list(EXCHANGES)
    paths = [root / f"{venue}-2019-12-01-eth-depth-raw.csv.gz" for venue in EXCHANGES]
    for path, original, expected in zip(paths, witness, staged["markets"], strict=True):
        assert (
            original["sha256"] == sha(path.read_bytes())
            and original["bytes"] == path.stat().st_size
        )
        assert original["rows"] == len(expected["book"])
    del staged
    audit = independent_decisions(paths)
    assert audit == native["replay"]
    starting, ending, marked_dd, marked_pct = marks(paths)
    isolation = json.loads((root / "round3-isolation-js.json").read_bytes())
    assert isolation["privateRead"] == "ERR_ACCESS_DENIED" and isolation["network"] in (
        "EACCES",
        "EPERM",
    )
    result = {
        "id": 5479,
        "name": "Cross-platform arbitrage test",
        "source": "https://www.fmz.com/strategy/115574",
        "market": "Bitfinex and OKCoin spot ETH/USD",
        "period": "2019-12-01 00:05–24:00 UTC",
        "group": "Exact FMZ source / same-venue alternate day",
        "interval": "Causal five-level depth; modeled 200ms per API call",
        "exit": "No signal or submitted order. Initial ETH was held and marked at each venue's observed best bid.",
        "currency": "USD",
        "quote_currency": "USD",
        "currency_decimal_places": 8,
        "starting_equity": starting,
        "gross": 0,
        "fees": 0,
        "net": 0,
        "after_fees": 0,
        "funding": 0,
        "execution": 0,
        "trades": 0,
        "gross_dd": 0,
        "gross_dd_pct": 0,
        "fee_dd": 0,
        "fee_dd_pct": 0,
        "net_dd": 0,
        "net_dd_pct": 0,
        "gross_wins": 0,
        "fee_wins": 0,
        "net_wins": 0,
        "unsettled": 0,
        "mark_to_market_net": ending - starting,
        "marked_dd": marked_dd,
        "marked_dd_pct": marked_pct,
    }
    output_payload = {
        "schema": "FMZ original two-venue ETH spot source and same-market alternative day",
        "coverage": [
            [
                5479,
                "Tested · recorded same-venue ETH/USD no-order day",
                "Original Bitfinex and OKCoin ETH spot code and 1.02 ratio executed unchanged on both venue order books for the first overlapping free sample day. No threshold breach, orders or closes. Saved January–August 2018 data remain unavailable in checked archives.",
            ]
        ],
        "results": [result],
        "scope": {
            "saved_period": "2018-01-01 00:00 to 2018-08-01 14:00 as in publisher header",
            "selected_period": "First free first-of-month sample after overlapping documented dataset coverage. Start five minutes into day for books to initialize.",
            "source_clock": "Matched both feeds independently by monotonic max(exchange event, dataset receipt) clock. Five depth levels. Sequential 200ms latency per call.",
            "fees": "No fees were incurred in replay because no order path was reached. Market-buy adapter and fills were not exercised.",
            "prices": "Closed equity reflects orders. Marked equity separately includes 10 ETH seeded per exchange and retains the latest received bid on each venue.",
        },
        "official_market_settings": {
            "Bitfinex market buy units": "base ETH",
            "source": "https://www.fmz.com/syntax-guide/exchanges/cex/bitfinex",
            "legacy OKCoin_EN quote currency": "USD",
            "legacy source": "https://www.fmz.com/bbs-topic/2362",
        },
        "source_documents": {
            "pinned_document_sha256": row["pinned_document_sha256"],
            "source_url": row["source"],
        },
        "depth_inputs": witness,
        "audit": audit,
        "proof": {
            **{k: v for k, v in native.items() if k != "replay"},
            "native_first_repeat_sha256": sha(first),
            "stage_sha256": sha((root / "stage_5479_eth_depth.py").read_bytes()),
            "verifier_sha256": sha(Path(__file__).read_bytes()),
            "sandbox": isolation,
        },
    }
    output.write_text(
        json.dumps(output_payload, indent=2, ensure_ascii=False, default=float) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    print(sha(output.read_bytes()), audit, starting, ending, marked_dd, flush=True)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
