"""Write workbook evidence only after the independent #30 replay audit succeeds."""

import gzip
import json
import sys
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import orjson

CASH_ATOMS = 10**16
COIN_ATOMS = 10**8


def main(root):
    def raw(file):
        return (root / file).read_bytes()

    def digest(file):
        return sha256(raw(file)).hexdigest()

    def usd(atoms):
        return float(Decimal(atoms) / CASH_ATOMS)

    job = orjson.loads(raw("job30.json"))
    checked = json.loads(raw("verified30.json"))
    raw_checked = json.loads(raw("verified30-raw.json"))
    replay = orjson.loads(raw("replay-first.json"))
    assert (
        checked["replay"] == digest("replay-first.json") == digest("replay-repeat.json")
    )
    assert checked["verifier"] == digest("verify30.py")
    assert raw_checked["replay_sha256"] == checked["replay"]
    assert raw_checked["verifier_sha256"] == digest("verify30_raw.py")
    assert checked["source"] == replay["source_sha256"] == job["javascript_sha256"]
    scores = checked["scores"]
    outcomes = Counter(f["role"] for f in replay["fills"])
    polls = orjson.loads(gzip.decompress(raw(job["quote_polls"]["file"])))
    end_mid = [
        Decimal(venue[-1][2] + venue[-1][3]) / (2 * COIN_ATOMS) for venue in polls
    ]
    terminal_mark = Decimal(scores["end_total_cash_delta_atoms"]) / CASH_ATOMS + sum(
        Decimal(wallet["coins"] - job["starting_coin_atoms_per_venue"])
        / COIN_ATOMS
        * mark
        for wallet, mark in zip(checked["wallets"], end_mid, strict=True)
    )
    dd_pct = float(
        Decimal(scores["net_dd_atoms"])
        / CASH_ATOMS
        / Decimal(checked["reference_start_equity_usdt"])
    )
    assert (
        scores["gross_cash_atoms"] - scores["fee_cash_atoms"]
        == scores["net_cash_atoms"]
    )
    assert checked["orders"] // 2 == scores["rows"] + len(scores["unresolved"])

    result = {
        "id": 30,
        "group": "Authored FMZ spot / recorded same-quote dual venue",
        "period": "2021-09-01 00:00 to 2021-09-02 00:00 UTC",
        "market": "Binance and Huobi spot BTCUSDT",
        "interval": "300 ms polling, archived quotes and L2, causal signed trade tape",
        "exit": "Both 0.02 BTC limits fully filled within the paired order group",
        "quote_currency": "USDT",
        "trades": scores["rows"],
        "unsettled": len(scores["unresolved"]),
        "gross": usd(scores["gross_cash_atoms"]),
        "fees": usd(scores["fee_cash_atoms"]),
        "after_fees": usd(scores["net_cash_atoms"]),
        "execution": 0,
        "funding": 0,
        "net": usd(scores["net_cash_atoms"]),
        "gross_wins": scores["gross_wins"],
        "fee_wins": scores["net_wins"],
        "net_wins": scores["net_wins"],
        "gross_dd": usd(scores["gross_dd_atoms"]),
        "fee_dd": usd(scores["net_dd_atoms"]),
        "net_dd": usd(scores["net_dd_atoms"]),
        "net_dd_pct": dd_pct,
    }
    summary = {
        "schema": "fmz_exact_javascript_tape_replay_v1",
        "coverage": [
            [
                30,
                "Tested - authored dual-venue BTCUSDT order replay",
                "The unchanged published spot source ran on a preselected shared Binance and Huobi day with independent in-order quote, order-book and signed trade tapes. The host modeled both limits, reserves, partial fills and asynchronous API boundaries. No author venue/date was archived. Results describe this compatible historical scenario only.",
            ]
        ],
        "results": [result],
        "author": {
            "page": "https://www.fmz.com/strategy/113278",
            "published_markdown": "https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/50%E8%A1%8C%E5%A4%9A%E5%B9%B3%E5%8F%B0%E5%AF%B9%E5%86%B2%E7%AD%96%E7%95%A5%E6%95%99%E5%AD%A6.md",
            "pinned_markdown_sha256": job["pinned_markdown_sha256"],
            "author_html_sha256": job["author_sha256"],
            "source_sha256": job["javascript_sha256"],
            "numeric_defaults": job["params"],
            "missing_preset": "No site or source venue, date, pair or starting balances were fixed. The exact source uses distinct exchange names and spot Stocks/Balance fields.",
        },
        "scope": {
            "date_selection": "Preselected 2021-09-01 UTC full public sample day before inspecting performance, as both named venues recorded the same BTCUSDT pair.",
            "starting_state": "Per venue 1 BTC and 50,000 USDT. Separate reservations and fee-inclusive checks. Source retains its cached account behavior.",
            "price_clock": "Both BBOs use only rows received by each 300ms poll in Tardis local capture time. The order path is sequential with zero added client latency and uses causal L2 on each venue. No time beyond the selected UTC day enters this outcome.",
            "execution": "The pinned thresholds and order size are unchanged. The shared midpoint limit is truncated to two decimal places as in live FMZ. Marketable amounts consume observed L2 inside the limit and each level revision can be consumed only once. Remaining orders persist, and subsequent opposite-aggressor strict-through signed prints are allocated once in price/time order. Trades at equality alone provide no fill. Archive quantities are conservatively truncated to eight BTC decimals. Huobi archive prints below one satoshi contribute no modeled liquidity and are logged with their exact IDs. No forced end-of-day exits.",
            "costs": "Modeled flat quote fees of 10 bps on Binance and 20 bps on Huobi for both resting and crossing executions. Fees use exact integer cash arithmetic. No VIP, rebates, transferred assets or publication-date venue fills were assumed.",
            "settlement": "A completed observation has both 0.02 BTC legs filled. Net uses complete pairs only. Unsettled groups, all execution charges and terminal mark are reported separately. Max realized drawdown follows closed-pair timestamps and is scaled by initial seed value at the first usable pair of mids. The audit also computes fee-aware marked drawdown at each quote poll using both wallets and venue mids versus holding the original inventory unchanged.",
            "limitations": "No explicit matching-engine queue rank or venue-bound transmission delay is known for a hypothetical order. Recorded provider arrival clocks are the causal ordering under this replay assumption. The provider documents possible brief Huobi depth uncertainty while a missing sequence is resynchronized. The six normalized tapes lack matching-engine queue ranks and raw sequence IDs. Economic estimates are for this one historical scenario only.",
            "platform_sources": [
                "https://www.fmz.com/syntax-guide/fun/exchange/exchange.setprecision",
                "https://www.fmz.com/syntax-guide/fun/threads/exchange.go",
            ],
            "market_sources": [
                "https://docs.tardis.dev/faq/order-books#how-can-i-reconstruct-full-order-book-state-from-incremental_book_l2-csv-dataset",
                "https://docs.tardis.dev/historical-data-details/binance",
                "https://docs.tardis.dev/historical-data-details/huobi.md",
            ],
            "fee_context": [
                "https://www.binance.com/en/support/announcement/detail/75e7ec0fd096403f9733e0e2688feb8b",
                "https://square.htx.com/huobi-global-lowers-fees-for-institutional-high-volume-traders/",
            ],
        },
        "audit": {
            **checked,
            "raw_tape_checks": raw_checked,
            "source_scans_300ms": replay["counters"]["scans"],
            "qualified_bbo_scans": len(job["qualified_polls"]),
            "by_fill_kind": dict(outcomes),
            "end_passive_inventory_relative_mark_usdt": float(terminal_mark),
            "all_fees_usdt": usd(scores["all_trade_fees_atoms"]),
            "end_total_cash_delta_usdt": usd(scores["end_total_cash_delta_atoms"]),
            "end_net_base_delta_btc": scores["ending_base_delta_atoms"] / COIN_ATOMS,
        },
        "market_inputs": job["raw"],
        "reproduction": {
            "stage": "Retrieve author HTML and six recorded files matching the listed paths and hashes, then run stage30.py with the scratch directory.",
            "replay": "Use sandbox.ps1 with the supplied VM host, target replay30.cjs and output replay-first.json. Repeat into replay-repeat.json under the same no-network scratch restriction.",
            "audit": "python verify30.py <scratch> reconstructs every authored decision, maker/taker fill, capital reservation and closed pair in a separate Python implementation, then compares every result to both primary receipts.",
            "raw_audit": "python verify30_raw.py <scratch> checks six raw file hashes, all ticker polls and each executed L2 and signed trade witness directly against the provider CSVs.",
            "sha256": {
                name: digest(name)
                for name in (
                    "stage30.py",
                    "replay30.cjs",
                    "verify30.py",
                    "verify30_raw.py",
                    "report30.py",
                    "verified30.json",
                    "verified30-raw.json",
                )
            },
        },
    }
    target = root / "fmz-native-round57-30-dual-venue-spot.json"
    target.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf8",
        newline="\n",
    )
    print(target.name, digest(target.name), result, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
