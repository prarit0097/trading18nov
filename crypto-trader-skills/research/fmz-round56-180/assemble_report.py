"""Create the workbook-ready report from independently audited Bybit scenario receipts."""

import gzip
import hashlib
import json
import pathlib
import sys

s = pathlib.Path(sys.argv[1])
box = s / "sandbox"


def read(name):
    return json.loads((s / name).read_text(encoding="utf-8"))


def zipped(name):
    with gzip.open(s / name, "rt", encoding="utf-8") as src:
        return json.load(src)


def sha(name):
    with (s / name).open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


source = read("author-parameters.json")
manifest = read("round56-180-manifest.json")
marks = read("raw-mark-audit.json")
full = read("independent-extended-audit.json")
short = read("independent-first-audit.json")
first_hour = read("independent-extended-1000-audit.json")
raw_archive = read("bybit-raw-provenance.json")
assert first_hour["first_hour_prefix_exact"] and len(full) == 2 and len(short) == 4
assert sha("sandbox/authored.js") == source["source_sha256"]
assert all(v["summary"]["endingPosition"] == 0 for v in [*full, short[1], short[3]])
assert [v["summary"]["fills"] for v in [*full, short[1], short[3]]] == [4, 0, 0, 0]
assert [v["summary"]["netWins"] for v in [full[0], full[1], short[1], short[3]]] == [
    1,
    0,
    0,
    0,
]
assert all(
    v["summary"]["closedDrawdown"] == 0 for v in [full[0], full[1], short[1], short[3]]
)


def row(verified, window, mark_data):
    m = verified["summary"]
    control = m["preload"] == 200
    close_dd = m["closedDrawdown"]
    mark_dd = float(mark_data["continuous_raw_mark_drawdown_btc"]) if mark_data else 0
    if not mark_data:
        assert m["markedDrawdown"] == 0 and m["maximumSize"] == 0
    assert m["closed"] <= 1 and close_dd == 0
    return {
        "id": 180,
        "group": "200-record no-fill control"
        if control
        else "1000-record authored-source research replay",
        "period": window,
        "market": "Bybit BTCUSD inverse perpetual / BitMEX XBTUSD liquidation signals",
        "interval": f"1m accumulating VWAP, {m['preload']} initial 1m records, 600ms polling",
        "exit": "Authored stop and full-position trailing market exit, modeled L2 fills",
        "quote_currency": "BTC",
        "gross": m["gross"],
        "fees": m["fees"],
        "after_fees": m["net"],
        "net": m["net"],
        "gross_dd": close_dd,
        "fee_dd": close_dd,
        "net_dd": close_dd,
        "net_dd_pct": close_dd,
        "gross_wins": int(m["gross"] > 0 and m["closed"] == 1),
        "fee_wins": m["netWins"],
        "net_wins": m["netWins"],
        "trades": m["closed"],
        "unsettled": 0,
        "execution": 0,
        "funding": 0,
        "marked_drawdown_btc": mark_dd,
        "sampled_marked_drawdown_btc": m["markedDrawdown"],
        "closed_trade_drawdown_btc": close_dd,
        "after_fee_win_rate": m["netWins"] / m["closed"] if m["closed"] else None,
        "net_profit_per_closed_order_btc": m["net"] / m["closed"]
        if m["closed"]
        else None,
        "preload_records": m["preload"],
        "is_control": control,
        "market_fills": m["fills"],
    }


mar = "2021-03-01 00:00–07:30 UTC"
jul = "2021-07-01 06:40–07:20 UTC"
author = "https://www.fmz.com/strategy/182656"
report = {
    "schema": "FMZ #180 exact authored JavaScript and dated Bybit inverse BTCUSD archival scenarios",
    "coverage": [
        [
            180,
            "Tested · archived Bybit inverse BTCUSD source replay",
            "The unchanged source and author defaults run in a documented 1000-record research preload. March closes one position on observed L2 and July correctly stays flat on raw packet ordering. The matched 200-record controls stay flat. The historical deployment clock and legacy live cache remain unverified.",
        ]
    ],
    "results": [
        row(full[0], mar, marks[2]),
        row(short[1], jul, marks[1]),
        row(full[1], mar, None),
        row(short[3], jul, None),
    ],
    "scope": {
        "author": author,
        "revision": manifest["catalogue_revision"],
        "published_numeric_args": source["defaults"],
        "historical_fmz_records": "https://www.fmz.com/bbs-topic/5447",
        "fmz_bybit_host": "https://www.fmz.com/syntax-guide/exchanges/cex/bybit",
        "fifo_doc": "https://www.fmz.com/syntax-guide/struct/otherstruct/dial-return",
        "bitmex_archive": "https://docs.tardis.dev/historical-data-details/bitmex",
        "bybit_archive": "https://docs.tardis.dev/historical-data-details/bybit",
        "primary_warmup_archive": "https://public.bybit.com/trading/BTCUSD/",
        "bybit_historical_taker_fees": "https://www.bybit.com/en/learn/strategies/how-to-trade-bitcoin",
        "one_way_inverse_accounting": "https://www.bybit.com/en/learn/bybit-guide/close-a-trade",
        "scenario_assumptions": "Author defaults with source preserved. Initially flat one-way account, separate 1 BTC research collateral, exact 600 ms ideal-response polling, unrounded BTC, Bybit inverse 1 USD contracts and 0.075% taker fee each side. No within-scope funding after a position opens. The two dates were event-selected and provide no out-of-sample profitability estimate.",
        "comparison": "Identical dated archives for paired 1000/200 preloads, with accumulating genuine 1m records and original one-row splice after 1440. All results are conditional on the stated archival host rather than a restored author deployment.",
        "drawdown_measurements": "Workbook gross_dd, fee_dd and net_dd are closed-position equity curves with initial zero profit. The separately reported marked drawdown uses every archived causal derivative mark with trading fees and open inventory. Ratios use 1 BTC research collateral.",
        "execution_cost_field": "Recorded market fills use the actual bid or ask and displayed capacity, so spread/crossing is already reflected in realized prices. Zero means no additional execution haircut.",
    },
    "case_audits": {
        "march_1000": {
            **full[0],
            "raw_mark_audit": marks[2],
            "first_hour_prefix_exact": first_hour["first_hour_prefix_exact"],
            "modeled_market_fills_confirmed_against_archive": [
                {
                    "utc": "2021-03-01T00:16:24.600000Z",
                    "side": "sell",
                    "quantity": 1,
                    "price": 45827.5,
                },
                {
                    "utc": "2021-03-01T00:18:04.200000Z",
                    "side": "sell",
                    "quantity": 1,
                    "price": 46258.5,
                },
                {
                    "utc": "2021-03-01T00:30:41.400000Z",
                    "side": "sell",
                    "quantity": 1,
                    "price": 46452,
                },
                {
                    "utc": "2021-03-01T01:13:53.400000Z",
                    "side": "buy",
                    "quantity": 3,
                    "price": 46092,
                    "exit": "authored trailing",
                },
            ],
        },
        "march_200": full[1],
        "july_1000": {**short[1], "raw_mark_audit": marks[1]},
        "july_200": short[3],
        "july_blocked_raw_insert": {
            "utc": "2021-07-01T06:46:06.7948137Z",
            "action": "insert",
            "symbol": "XBTUSD",
            "side": "Sell",
            "first_leavesQty": 24200,
            "second_leavesQty": 320400,
            "source_min_threshold_exclusive": 250000,
            "source_action": "No order because the source reads only data[0].",
        },
    },
    "proof": {
        "source_url": author,
        "pinned_document_sha256": source["pinned_document_sha256"],
        "public_author_html_sha256": source["page_sha256"],
        "source_sha256": source["source_sha256"],
        "author_metadata_sha256": sha("author-parameters.json"),
        "node_sha256": sha("sandbox/node.exe"),
        "isolated_worker_sha256": sha("sandbox/replay-extended.cjs"),
        "short_isolated_worker_sha256": sha("sandbox/replay.cjs"),
        "stage_sha256": sha("stage.py"),
        "verify_sha256": sha("verify.py"),
        "verify_marks_sha256": sha("verify_marks.py"),
        "isolation_probe_sha256": sha("sandbox/round3-isolation-js.json"),
        "isolation_probe": read("sandbox/round3-isolation-js.json"),
        "archive_manifest_sha256": sha("round56-180-manifest.json"),
        "bitmex_scope_manifest_sha256": sha("bitmex-raw-provenance.json"),
        "bitmex_extension_manifest_sha256": sha("bitmex-extended-provenance.json"),
        "bybit_sources": raw_archive,
        "raw_mark_audit_sha256": sha("raw-mark-audit.json"),
        "raw_order_and_ledger_audit_sha256": sha("independent-extended-audit.json"),
        "first_hour_and_july_audit_sha256": sha("independent-first-audit.json"),
        "first_hour_prefix_audit_sha256": sha("independent-extended-1000-audit.json"),
        "raw_july_grouped_insert_minute_sha256": sha(
            "2021-07-01-bitmex-liquidation-0406.ndjson"
        ),
        "short_scope_repeat_hashes": {
            name: value
            for name, value in manifest["artifact_hashes_sha256"].items()
            if name.endswith("-repeat.json.gz")
        },
        "extended_case_receipts": {
            name: value
            for name, value in manifest["artifact_hashes_sha256"].items()
            if name.endswith("-extended.json.gz")
        },
    },
}
output = s / "fmz-native-round56-180-bybit-vwap.json"
output.write_text(
    json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
)
print(output, sha(output.name), flush=True)
