"""Bind unchanged FMZ #2398 and prepare two recorded inverse quarter markets."""

import csv
import gzip
import json
import sys
from datetime import UTC, datetime
from hashlib import file_digest, sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOC_SHA = "cba03381bcb61bb3757c89a5213f2f292cf212b228c96db7277266060bb3fcbb"
DAY = sys.argv[1] if len(sys.argv) > 1 else "2019-12-01"
T0 = int(datetime.fromisoformat(DAY).replace(tzinfo=UTC).timestamp()) * 1_000_000
START = T0 + 600 * 1_000_000
END = T0 + 27900 * 1_000_000
ACTIVE = {
    "2019-12-01": "191227",
    "2020-02-01": "200327",
    "2020-03-01": "200327",
    "2020-05-01": "200626",
}[DAY]
VENUES = (("okex-futures", "BTC-USD-" + ACTIVE), ("huobi-dm", "BTC_CQ"))


def raw_sha(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def fixed_p(s):
    if not s:
        return 0
    result = round(float(s) * 1000)
    assert abs(result / 1000 - float(s)) < 1e-8
    return result


def get_original():
    original = ROOT / "2398.md"
    raw = original.read_bytes()
    assert sha256(raw).hexdigest() == DOC_SHA
    src = (
        raw.decode()
        .split("\x60\x60\x60 javascript\n", 1)[1]
        .split("\n\x60\x60\x60", 1)[0]
    )
    pub = ROOT / "fmz-134174.html"
    page = pub.read_text(encoding="utf8")
    point = "window.__reactRouterContext.streamController.enqueue("
    text, _ = json.JSONDecoder().raw_decode(page.split(point, 1)[1])
    response = json.loads(text)
    assert src.rstrip() == response[response.index("source") + 1].rstrip()
    args = json.loads(response[response.index("args") + 1])
    params = {a[0]: a[3] for a in args if not a[0].startswith("$$$__cmd__$$$")}
    assert (
        params["ContractTypeIdxString"] == "quarter|quarter"
        and params["VarietiesCount"] == 1
    )
    assert params["MarginLevelIdxString"] == "10|10" and params["MarketState"] is True
    assert params["BuyDepthIndex"] == params["SellDepthIndex"] == 1
    return (
        src,
        params,
        {
            "publisher_html_sha256": raw_sha(pub),
            "document_sha256": DOC_SHA,
            "source_sha256": sha256(src.encode()).hexdigest(),
        },
    )


def capture(venue, symbol, kind):
    market_dir = ROOT / "book2398"
    if DAY != "2019-12-01":
        market_dir = market_dir / DAY
    path = market_dir / f"{venue}-{symbol}-{kind}.csv.gz"
    arr = []
    bad = 0
    last = 0
    with gzip.open(path, "rt", newline="") as stream:
        reader = csv.reader(stream)
        assert next(reader)[:4] == [
            "exchange",
            "symbol",
            "timestamp",
            "local_timestamp",
        ]
        for raw in reader:
            assert tuple(raw[:2]) == (venue, symbol)
            event, arrival = int(raw[2]), int(raw[3])
            assert arrival >= last
            last = arrival
            if arrival >= END:
                break
            at = max(event, arrival)
            if not T0 <= at < END:
                continue
            if kind == "trades":
                p, q = fixed_p(raw[6]), int(raw[7])
                assert p > 0 and q > 0 and raw[5] in ("buy", "sell")
                arr.append([at, arrival, event, p, q, raw[4], raw[5]])
                continue
            ans = []
            for i in range(4, 24, 4):
                a, aq, b, bq = raw[i : i + 4]
                ans.extend((fixed_p(a), int(aq or 0), fixed_p(b), int(bq or 0)))
            if not (
                0 < ans[2] < ans[0]
                and 0 < ans[6] <= ans[2]
                and ans[4] >= ans[0]
                and all(x > 0 for x in (ans[1], ans[3], ans[5], ans[7]))
            ):
                bad += 1
                continue
            arr.append([at, arrival, event, *ans])
    arr.sort(key=lambda x: (x[0], x[1]))
    assert arr[0][0] < START and arr[-1][0] > END - 30_000_000
    return arr, {
        "rows": len(arr),
        "excluded_invalid": bad,
        "sha256": raw_sha(path),
        "url": f"https://datasets.tardis.dev/v1/{venue}/{kind}/{DAY.replace('-', '/')}/{symbol}.csv.gz",
    }


def main():
    src, params, descriptors = get_original()
    venues = []
    for venue, market in VENUES:
        book, book_src = capture(venue, market, "book_snapshot_5")
        trades, trade_src = capture(venue, market, "trades")
        venues.append(
            {
                "venue": venue,
                "market": market,
                "depth": book,
                "prints": trades,
                "book_origin": book_src,
                "trade_origin": trade_src,
            }
        )
        print(venue, market, book_src["rows"], trade_src["rows"], flush=True)
    data = {
        "source": src,
        "defaults": params,
        "source_evidence": descriptors,
        "start": START,
        "end": END,
        "venues": venues,
    }
    out = ROOT / "book2398" / f"tape-{DAY}.json.gz"
    document = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    out.write_bytes(gzip.compress(document, mtime=0, compresslevel=4))
    print(raw_sha(out))


if __name__ == "__main__":
    main()
