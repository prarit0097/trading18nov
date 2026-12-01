"""Compare the two observed KuCoin limit-crossing clocks and verify available costs."""

import argparse
from bisect import bisect_left
import csv
from decimal import Decimal as D
import gzip
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZipFile

from screen5767 import read_trades, POLL_MS, DAY_MS


def checked_zip(data, file):
    raw = (data / file).read_bytes()
    md5, named_file = (data / (file + ".CHECKSUM")).read_text(encoding="ascii").split()
    assert named_file == file and hashlib.md5(raw).hexdigest() == md5
    with ZipFile(io.BytesIO(raw)) as archive:
        assert archive.testzip() is None
        rows = list(csv.DictReader(archive.read(archive.namelist()[0]).decode("utf-8-sig").splitlines()))
    return rows, hashlib.sha256(raw).hexdigest()


def crossing_audit(data, quarter, open_b, close_b, open_print):
    day = "2024-09-01"
    limit_windows = (
        (open_b["arrival_us"], open_print["exchange_trade_ms"] * 1000, "bid_price", D(open_b["limit"])),
        (close_b["arrival_us"], close_b["first_strict_through_print"]["exchange_trade_ms"] * 1000,
         "ask_price", D(close_b["limit"])),
    )
    findings = [{"count": 0, "first": None} for _ in range(2)]
    with gzip.open(data / f"{day}-{quarter}-quotes.csv.gz", "rt", encoding="ascii") as stream:
        for q in csv.DictReader(stream):
            t = int(q["local_timestamp"])
            assert q["symbol"] == quarter and int(q["timestamp"]) <= t
            for (start, end, field, limit), out in zip(limit_windows, findings, strict=True):
                if not start < t < end:
                    continue
                p = D(q[field])
                through = p > limit if field == "bid_price" else p < limit
                if through and D(q[field.replace("price", "amount")]) >= 1:
                    out["count"] += 1
                    if out["first"] is None:
                        out["first"] = q
    return findings


def next_long_close(a, b, visibility_us):
    starts = (visibility_us // (POLL_MS * 1000) + 1) * POLL_MS
    finish = (starts // DAY_MS + 1) * DAY_MS
    clocks = [[r[0] for r in z] for z in (a, b)]
    for now in range(starts, finish, POLL_MS):
        apos, bpos = (bisect_left(ticks, now) - 1 for ticks in clocks)
        assert apos >= 0 and bpos >= 0
        pa, pb = a[apos][1], b[bpos][1]
        if pa - pb > D(35):
            return {"poll_ms": now, "spread": str(pa - pb), "perpetual_sell_limit": str(pa + 1),
                    "quarterly_buy_limit": str(pb - 1), "exchange_trade_ms": [a[apos][0], b[bpos][0]]}
    raise AssertionError("No later long close predicate")


def main(data, gtc_report, output):
    raw = gtc_report.read_bytes()
    gtc = json.loads(raw)
    assert gtc["strategy_id"] == 5767 and gtc["results"] == []
    case, = [r for r in gtc["cases"] if r["date"] == "2024-09-01"]
    day, q = case["date"], "XBTMU24"
    path, = [p for p in case["conditional_paths"] if p["resting_close_policy"] == "print_can_fill"]
    no_rest, = [p for p in case["conditional_paths"] if p["resting_close_policy"] == "unverified_resting"]
    assert path["stop"] == "both_conditionally_flat" and list(path["end_lots"].values()) == [0, 0]
    assert no_rest["end_lots"] == {"XBTUSDM": 0, q: -1}
    assert not path["duplicate_before_flat"]
    last, = path["close_polls"]
    a_close, b_close = last["orders"]
    assert a_close["book"]["immediate_model_eligible"] and not b_close["book"]["immediate_model_eligible"]
    b_open = case["opening_b_hypothetical_limit"]
    b_open_print = case["opening_b_first_strict_through_signed_print"]
    quote_crossings = crossing_audit(data, q, b_open, b_close, b_open_print)
    assert [r["count"] for r in quote_crossings] == [17338, 901]
    a, ra = read_trades(data, "BTCUSDM", day)
    b, rb = read_trades(data, q, day)
    assert all(bi["first"] for bi in quote_crossings)
    quote_first_close = next_long_close(a, b, int(quote_crossings[0]["first"]["local_timestamp"]))
    trade_first_close = next_long_close(a, b, b_open_print["exchange_trade_ms"] * 1000)
    assert quote_first_close["poll_ms"] == 1725171240000
    assert trade_first_close["poll_ms"] == last["poll_ms"] == 1725192060000
    assert quote_first_close["perpetual_sell_limit"] != trade_first_close["perpetual_sell_limit"]
    checks = {}
    for span in ("1m", "1h", "12h"):
        rows, digest = checked_zip(data, f"BTCUSDM-{span}-{day}.zip")
        at, = [r for r in rows if r["time"] == "1725192000000"]
        assert D(at["open"]) == D("58208.95")
        checks[span] = {"archive_sha256": digest, "observed_mark_ohlc": at}
    event, funding_digest = checked_zip(data, f"BTCUSDM-fundingRates-{day}.zip")
    fix, = [r for r in event if r["time"] == "1725192000000"]
    assert D(fix["fundingRate"]) == D(".000048")
    contracts = {}
    for coin in ("XBTUSDM", q):
        raw_market = (data / f"contract-{coin}.json").read_bytes()
        data_contract = json.loads(raw_market, parse_float=D)["data"]
        assert data_contract["lotSize"] == 1 and data_contract["tickSize"] == D(".1")
        assert data_contract["isInverse"] and data_contract["settleCurrency"] == "XBT"
        assert data_contract["makerFeeRate"] == D(".0002") and data_contract["takerFeeRate"] == D(".0006")
        contracts[coin] = {key: str(data_contract[key]) for key in ("lotSize", "tickSize", "makerFeeRate",
                                                                  "takerFeeRate", "settleCurrency", "multiplier")}
        contracts[coin]["sha256"] = hashlib.sha256(raw_market).hexdigest()
    bundle = {
        "strategy_id": 5767,
        "coverage": [[5767, "Pending · resting quote and trade clocks change paired KuCoin exit",
                      "Ten fixed days yielded seven archived predicate paths. None of 28 immediate-fill replays reached a paired close. A later trade-through scenario closes conditionally, but earlier displayed quote crossings imply a different native exit poll and prices. Historical order state remains unknown. Dated funding and inverse fees were verified separately."]],
        "results": [],
        "source_report_sha256": hashlib.sha256(raw).hexdigest(),
        "earlier_crossing_quotes": quote_crossings,
        "conditional_quote_visibility_path": quote_first_close,
        "conditional_trade_visibility_path": trade_first_close,
        "trade_archives": [ra, rb],
        "contract_receipts": contracts,
        "funding_at_12_utc": {"archive_sha256": funding_digest, "row": fix, "mark_open_crosschecks": checks},
        "scope": "The two candidate clocks condition on hypothetical acknowledgement. Public quotes and prints leave acceptance and timing of the hypothetical resting orders uncertain. The two deadlines change the exact source orders and likely exposure to the noon funding. No qualified completed P&L is reported.",
        "sources": ["https://www.fmz.com/strategy/207009",
                    "https://www.kucoin.com/support/26686295987353", "https://www.kucoin.com/support/26686077277721",
                    "https://www.kucoin.com/docs-new/rest/futures-trading/orders/add-order",
                    "https://historical-data.kucoin.com/index.html?prefix=data/futures/daily/mark/BTCUSDM/"],
    }
    output.write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print("Verified first possible quote and signed print visibility create different pinned-source orders.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("gtc_report", type=Path)
    p.add_argument("output", type=Path)
    opt = p.parse_args()
    main(opt.data, opt.gtc_report, opt.output)
