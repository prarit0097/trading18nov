from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime
from decimal import Decimal
import gzip
from hashlib import file_digest
import json
from pathlib import Path
import re

from probe_archive import END, HOUR, ROLES, ROOT, START, UTC, get

SCRATCH = ROOT.parents[1]
LEGACY = SCRATCH / "round95" / "hedge643"
TRADES = SCRATCH / "round66" / "342"
REPO = Path("E:/coding/code/Trade/crypto-trader-skills")
PRIOR = REPO / "research/round101-643/nonpine-round103-643-okex-post-warmup-boundary.json"
SOURCE_HASH = "125808d890147d2898263d46fad0377c607d135dd6ebe27b463c72b6ed0bce47"
SCHEMA = ["time", "open", "high", "low", "close", "vol"]
MS = 1000
US = 1_000_000


def sha(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def utc(ms):
    return datetime.fromtimestamp(ms / MS, UTC).isoformat()


def verified_receipts(path):
    content = json.loads(path.read_bytes())
    for row in content["requests"]:
        assert row["bytes"] == (ROOT / row["file"]).stat().st_size
        assert row["sha256"] == sha(ROOT / row["file"])
        assert not row["capped"] and row["url"] == row["final_url"]
    return {(row["label"], row["symbol"]): row for row in content["requests"]}


def read_fmz(receipt, start, end):
    assert receipt["status"] == 200
    data = json.loads((ROOT / receipt["file"]).read_bytes(), parse_float=Decimal)
    assert data["schema"] == SCHEMA
    assert data["detail"]["eid"] == "Futures_OKX"
    assert data["detail"]["symbol"] == receipt["symbol"]
    rows = data["data"]
    assert [row[0] for row in rows] == list(range(start * MS, (end + HOUR) * MS, HOUR * MS))
    for row in rows:
        assert len(row) == 6
        _, open_, high, low, close, vol = row
        assert 0 < low <= min(open_, close) <= max(open_, close) <= high and vol >= 0
    return data["detail"], dict((row[0], row[1:5]) for row in rows[:-1]), rows[-1]


def dated_high_low(symbol, expected):
    path = TRADES / f"{symbol}.csv.gz"
    assert sha(path) == expected["sha256"] and path.stat().st_size == expected["bytes"]
    buckets = {}
    count = 0
    with gzip.open(path, "rt", encoding="ascii", newline="") as file:
        previous = 0
        for row in csv.DictReader(file):
            assert row["symbol"] == symbol and row["exchange"] == "okex-futures"
            ts, received = int(row["timestamp"]), int(row["local_timestamp"])
            assert ts <= received and previous <= received and END * US <= received < (END + 24 * HOUR) * US
            if count == 0:
                assert received == expected["first_received"]
            previous = received
            count += 1
            if not END * US <= ts < (END + 24 * HOUR) * US:
                continue
            bucket = ts // (HOUR * US) * HOUR * MS
            price = Decimal(row["price"])
            assert price > 0
            high, low = buckets.get(bucket, (price, price))
            buckets[bucket] = (max(high, price), min(low, price))
    assert count == expected["rows"] and previous == expected["last_received"]
    assert sorted(buckets) == list(range(END * MS, (END + 24 * HOUR) * MS, HOUR * MS))
    return buckets


def source_boundary():
    source_path = LEGACY / "643.md"
    assert sha(source_path) == SOURCE_HASH
    source = source_path.read_text(encoding="utf-8")
    gates = re.findall(r'exchange.GetRecords,PERIOD_H1\);\s*if \((\w+)_records.length<=50\)', source)
    assert gates == ["tw", "nw", "qt"]
    assert source.index("var position=_C(exchange.GetPosition);") > source.index("qt_records.length<=50")
    for key in ("price_n", "num_n", "minestbuy", "price_step", "contract_min"):
        match = re.search(r"var " + key + r"=\{([^}]+)\}", source)
        assert match and match.group(1).split(":")[0] == "Futures_OKCoin_BSV_USD"
        assert "," not in match.group(1)
    assert "ok_future_target='bsv'" in source
    for function in ("$.set_params(", "$.retry_get_account(", "$.perform_limited_order("):
        assert function in source
    return {"sha256": SOURCE_HASH, "minimum_closed_h1_per_role": 51,
            "contract_configuration_key": "Futures_OKCoin_BSV_USD", "account_target": "bsv",
            "helper_calls": ["set_params", "retry_get_account", "perform_limited_order"],
            "remaining_host_boundary": "Authored Botvstools template and original BTC/ETH configuration are unavailable."}


def main():
    raw_receipt = ROOT / "archive-probe.json"
    receipts = verified_receipts(raw_receipt)
    prior = json.loads(PRIOR.read_bytes())
    assert prior["source_sha256"] == SOURCE_HASH
    sources = {
        "strategy": "https://www.fmz.com/strategy/157635",
        "historical_eid": "https://www.fmz.com/user-guide/backtesting-system/supported-languages-and-exchanges",
        "runtime_aliases": "https://www.fmz.com/bbs-topic/5447",
        "dated_archive": "https://docs.tardis.dev/historical-data-details/okex-futures",
        "exchange_download_window": "https://www.okx.com/historical-data",
    }
    coverage = {}
    for coin in ("BTC", "ETH"):
        for role, expiry in ROLES.items():
            exact, rolling = f"{coin}-USD-{expiry}", f"{coin}_USD.{role}"
            raw = receipts["fmz-dated", exact]
            composite = receipts["fmz-composite", f"{coin}_USD.{exact}"]
            assert raw["status"] == composite["status"] == 500
            assert exact in raw["error_body"] and exact in composite["error_body"]
            warmup = receipts["fmz-alias", rolling]
            overlap = receipts["fmz-alias-overlap", rolling]
            metadata, warmup_rows, end_row = read_fmz(warmup, START, END)
            overlap_metadata, overlap_rows, _ = read_fmz(overlap, END, END + 24 * HOUR)
            assert metadata == overlap_metadata and metadata["alias"] != exact
            assert metadata["contractType"] == role
            assert metadata["baseCurrency"] == coin and metadata["quoteCurrency"] == "USD"
            tape = prior["exact_venues"][exact]["tape"]
            trade_rows = dated_high_low(exact, tape)
            probes = []
            for ratio in (Decimal(1), Decimal("0.1") if coin == "BTC" else Decimal("0.01")):
                highs_match = lows_match = both_match = disjoint = 0
                for hour, (actual_high, actual_low) in trade_rows.items():
                    _, served_high, served_low, _ = overlap_rows[hour]
                    served_high, served_low = ratio * served_high, ratio * served_low
                    highs_match += served_high == actual_high
                    lows_match += served_low == actual_low
                    both_match += served_high == actual_high and served_low == actual_low
                    disjoint += served_low > actual_high or served_high < actual_low
                probes.append({"price_multiplier": str(ratio), "matching_highs": highs_match,
                               "matching_lows": lows_match, "matching_high_and_low": both_match,
                               "disjoint_ranges": disjoint})
            assert probes[0]["disjoint_ranges"] == 24
            assert probes[1]["matching_high_and_low"] < 24
            first_high, first_low = trade_rows[END * MS]
            coverage[exact] = {
                "role": role, "rolling_symbol": rolling, "reported_alias": metadata["alias"],
                "dated_status": raw["status"], "composite_status": composite["status"],
                "warmup_rows_after_end_exclusive_filter": len(warmup_rows),
                "first_hour_utc": utc(next(iter(warmup_rows))), "last_hour_utc": utc(next(reversed(warmup_rows))),
                "dropped_boundary_row_utc": utc(end_row[0]),
                "overlap_hour_count": len(overlap_rows), "overlap_tape": tape,
                "first_overlap_fmz_high_and_low": [str(value) for value in overlap_rows[END * MS][1:3]],
                "first_overlap_tardis_high_and_low": [str(first_high), str(first_low)],
                "overlap_price_checks": probes,
                "eligible_dated_warmup_rows": 0,
            }
    tardis = receipts["tardis-warmup-boundary", "BTC-USD-200612"]
    assert tardis["status"] == 401 and "first day of each month" in tardis["error_body"]
    assert receipts["fmz-control", "BTC_USD.swap"]["status"] == 200
    report = {
        "id": 643, "status": "pending", "replay_run": False, "eligible_exact_contracts": 0,
        "interval_utc": {"start": utc(START * MS), "end_exclusive": utc(END * MS)},
        "source": source_boundary(), "links": sources, "contracts": coverage,
        "raw_request_receipt": {"file": raw_receipt.name, "sha256": sha(raw_receipt)},
        "prior_overlap_evidence": {"file": str(PRIOR.relative_to(REPO)), "sha256": sha(PRIOR)},
        "anonymous_exact_trade_warmup_boundary": tardis,
        "remaining_market_boundary": "Require six dated 51-bar hourly histories and validated mapping of FMZ legacy contract aliases and startup prefetch to those histories. The exact dated trades archived for June 1 cannot supply preceding bars.",
        "basis": "Dated FMZ forms fail. Rolling responses expose other maturities and their overlapping hourly price ranges fail the dated market checks. All 51 in-range timestamp labels per rolling response are therefore ineligible.",
    }
    output = ROOT / "strategy-643-archive-boundary.json"
    output.write_bytes((json.dumps(report, indent=2) + "\n").encode())
    print(output.name, sha(output))
    for exact, result in coverage.items():
        print(exact, result["reported_alias"], result["first_overlap_fmz_high_and_low"],
              result["first_overlap_tardis_high_and_low"], result["overlap_price_checks"])


if __name__ == "__main__":
    main()

