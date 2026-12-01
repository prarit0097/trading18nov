"""Prepare the pinned FMZ copy bots and April 1, 2021 OKEx snapshots."""

import csv
import gzip
import json
from datetime import UTC, datetime
from hashlib import file_digest, sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = "https://datasets.tardis.dev/v1"
DAY = datetime(2021, 4, 1, tzinfo=UTC)
DATE = int(DAY.timestamp()) * 1_000_000
START = DATE + (5 * 3600 + 25 * 60) * 1_000_000
END = DATE + (7 * 3600 + 50 * 60) * 1_000_000
VENUES = {"4680": "BTC-USD-210625", "5463": "BTC-USD-SWAP"}
PIN = {
    "4680": ("270012", "ddd8e34d622267ec739eb26b5c31991f3aa718359bbbb68bdfb2c448f2f8e6a0"),
    "5463": ("423776", "a3f5e3b39ad2adf9afffe232639a987d4145904b7ca84e6b4151086e8f8f7e6f"),
}


def digest(path):
    with path.open("rb") as raw:
        return file_digest(raw, "sha256").hexdigest()


def source(bot):
    publisher_id, expected_hash = PIN[bot]
    pinned = ROOT / f"{bot}.md"
    page = ROOT / f"publisher-{bot}.html"
    assert digest(pinned) == expected_hash
    fence = chr(96) * 3
    original = pinned.read_text(encoding="utf-8").split(fence + " javascript\n", 1)[1]
    original = original.split("\n" + fence, 1)[0]
    marker = "window.__reactRouterContext.streamController.enqueue("
    payload, _ = json.JSONDecoder().raw_decode(page.read_text(encoding="utf-8").split(marker, 1)[1])
    data = json.loads(payload)
    live = data[data.index("source") + 1].replace("\r\n", "\n")
    assert original.rstrip() == live.rstrip()
    args = {a[0]: a[3] for a in json.loads(data[data.index("args") + 1])}
    assert set(args) == {"refCurrency", "refCt", "isSimulate", "pricePrecision", "amountPrecision"}
    assert args["refCt"] == ("quarter" if bot == "4680" else "swap")
    return original, args, {
        "document_sha256": expected_hash,
        "source_sha256": sha256(original.encode()).hexdigest(),
        "publisher_html_sha256": digest(page),
        "publisher": f"https://www.fmz.com/strategy/{publisher_id}",
    }


def market(symbol):
    exchange = "okex-swap" if symbol.endswith("-SWAP") else "okex-futures"
    files = []
    quotes = []
    prints = []
    start = START - 2_000_000
    for kind, segment in (("book", "book_snapshot_5"), ("trades", "trades")):
        path = ROOT / f"{symbol}-{kind}.csv.gz"
        if kind == "trades" and not path.exists():
            continue
        count, previous = 0, 0
        with gzip.open(path, "rt", newline="") as csvfile:
            for row in csv.DictReader(csvfile):
                venue, arrival = int(row["timestamp"]), int(row["local_timestamp"])
                assert row["exchange"] == exchange and row["symbol"] == symbol
                assert arrival >= previous
                previous = arrival
                if arrival < start:
                    continue
                if arrival > END:
                    break
                assert venue > 0
                if kind == "book":
                    b, bq, a, aq = (float(row[k]) for k in (
                        "bids[0].price", "bids[0].amount", "asks[0].price", "asks[0].amount"
                    ))
                    if not (0 < b <= a and bq > 0 and aq > 0):
                        continue
                    quotes.append([max(venue, arrival), venue, arrival, b, int(bq), a, int(aq)])
                else:
                    assert row["id"] and row["side"] in ("buy", "sell")
                    assert float(row["price"]) > 0 and float(row["amount"]) > 0
                    prints.append([venue, row["side"] == "buy", float(row["price"]), row["id"]])
                count += 1
        files.append({"sha256": digest(path), "rows": count,
                      "url": f"{BASE}/{exchange}/{segment}/2021/04/01/{symbol}.csv.gz"})
    assert quotes and files
    return sorted(quotes), sorted(prints), files


doc = {"start": START, "end": END, "programs": {}}
for bot, symbol in VENUES.items():
    code, defaults, origin = source(bot)
    quotes, prints, market_sources = market(symbol)
    doc["programs"][bot] = {"code": code, "defaults": defaults, "source": origin,
                            "quotes": quotes, "prints": prints, "market": symbol, "market_sources": market_sources}
    print(bot, defaults, len(quotes), flush=True)
payload = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode()
(ROOT / "input-copy.json.gz").write_bytes(gzip.compress(payload, mtime=0, compresslevel=4))
print("Staged", digest(ROOT / "input-copy.json.gz"))
