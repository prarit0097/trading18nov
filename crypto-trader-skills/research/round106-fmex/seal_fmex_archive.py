"""Cross-check the offline source outcomes independently and seal their archive boundary."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from fractions import Fraction
from hashlib import sha256
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def digest(name):
    return sha256((ROOT / name).read_bytes()).hexdigest()


def utc_ms(value):
    return datetime.fromtimestamp(value / 1000, timezone.utc).isoformat(timespec="milliseconds")


def raw_side(data, side):
    return [(Fraction(price), int(amount)) for price, amount in zip(data[side][::2], data[side][1::2])]


def rank_grid(levels, factors, price_step):
    price = levels[0][0]
    for (displayed_price, displayed_size), weight in zip(levels, factors):
        while (displayed_price - price) * price_step >= 0:
            yield price, displayed_size if displayed_price == price else 0, weight
            price += price_step


archive = read("fmex-archive-fixture.json")
runtime = read("fmex-archive-runtime.json")
responses = archive["venue_responses"]
depth = responses["depth"]["data"]
ticker = responses["ticker"]["data"]
index_row = responses["indexes"]
indexes = index_row["data"]
asks, bids = (raw_side(depth, side) for side in ("asks", "bids"))
instrument = responses["symbols"]["data"][0]
half_tick = Fraction(1, 2)
old_weights = [Fraction(1, 4)] + [Fraction(1, 40)] * 10

# The legacy optimizer selects the larger proportional share and prefers the farther level on ties.
for side, levels, signed_step in (("sell", asks, half_tick), ("buy", bids, -half_tick)):
    choices = list(rank_grid(levels, old_weights, signed_step))
    old_best = max(enumerate(choices), key=lambda item: (item[1][2] * 10 / (item[1][1] + 10), item[0]))[1]
    actual = next(row for row in runtime["359-legacy"]["orders"] if row["side"] == side)
    assert (actual["price"], actual["quantity"]) == (old_best[0], 10)

# An independent rational arithmetic calculation checks the diagnostic allocation and unit estimate.
weights = [Fraction(1, 4)] + [Fraction(1, 40)] * 4 + [Fraction(1, 50)] * 5 + [Fraction(1, 100)] * 5
grid = [("sell", *row) for row in rank_grid(asks, weights, half_tick)]
grid += [("buy", *row) for row in rank_grid(bids, weights, -half_tick)]
assert len(grid) == 31
candidates = grid[:30]
allocations = [int(amount == 0) for _, _, amount, _ in candidates]
for _ in range(100):
    best = max(
        (index for index, row in enumerate(candidates) if row[2]),
        key=lambda index: candidates[index][3] * candidates[index][2] / (allocations[index] + 1 + candidates[index][2]) ** 2,
    )
    allocations[best] += 1
computed_orders = [
    (side, price, quantity)
    for (side, price, amount, _), quantity in zip(candidates, allocations)
    if quantity > Fraction(21, 10) or amount == 0
]
estimate = 1_000_000 * sum(
    weight * Fraction(quantity, quantity + amount) / 576
    for (_, _, amount, weight), quantity in zip(candidates, allocations) if quantity
)
diag = runtime["359-pinned-amount-100-control"]
assert [(o["side"], o["price"], o["quantity"]) for o in diag["orders"]] == computed_orders
assert sum(allocations) == diag["allocation"]["scheduled_size"] == 101
assert math.isclose(float(estimate), diag["allocation"]["estimated_cycle_share_ppm"], rel_tol=1e-14)
assert runtime["359-pinned"]["allocation"]["candidate_grid_size"] == len(grid)
assert runtime["359-pinned"]["allocation"]["step"] == 0
assert runtime["358-pinned"]["completion"]["reference"] == "calcDepth"
assert ticker["ticker"][0] == 7750
assert all(variant["orders"] == [] for id_ in ("10", "11") for variant in runtime[id_].values())
assert parsedate_to_datetime(index_row["http_date"]) < datetime.fromtimestamp(indexes[".btcusdfr8h"][0] / 1000, timezone.utc)
assert math.isclose(indexes[".btcusdfr8h"][1] * 100, -0.0055)
assert math.isclose(indexes[".btcusdfr"][1] * 100, 0.0059)
assert all(row["source_sha256"] == archive["strategy_sources"]["358-pinned"]["source_sha256"] for row in read("checked_fmz_forks.json").values())

artifacts = ["stage_fmex_archive.py", "verify_fmex_archive_runtime.cjs", "seal_fmex_archive.py",
             "fmex-archive-fixture.json", "fmex-archive-runtime.json", "check_fmz_forks.py", "checked_fmz_forks.json"]
report = {
    "round": 106,
    "status": "pending",
    "strategy_ids": [10, 11, 358, 359],
    "coverage": [
        [10, "Pending · native ticker verifies published minimum-price pause",
         "The November 2019 issuer ticker is 7,750 versus the published 9,000 minimum. Exact code pauses and places no new order in one offline pass, including the documented-size directional fixture. Need date-matched ticker updates, manual basis, orders, fills, fees, funding and creditor credit."],
        [11, "Pending · native ticker verifies published minimum-price pause",
         "The November 2019 issuer ticker is 7,750 versus the published 9,000 minimum. Exact code pauses and places no new order in one offline pass, including the documented-size directional fixture. Need date-matched ticker updates, manual basis, orders, fills, fees, funding and creditor credit."],
        [358, "Pending · legacy source requests orders on new native ticker; pinned helper still unavailable",
         "The legacy version requests 10 at 7,750 bid and 10 at 7,750.5 ask in a one-poll offline diagnostic. The pinned source still stops at missing calcDepth, and two separate public forks preserve the same source body. Need compatible original runtime inputs and linked fills, fees, funding and mining allocation or credit."],
        [359, "Pending · genuine L150 depth yields legacy intents and confirms current default stalls",
         "The legacy version requests 10 at 7,750 bid and 10 at 7,751 ask. Current default 10 has zero allocation step and places no order on the native book. The explicit 100-unit diagnostic requests 101 contracts. Need sequence-contiguous depth, issuer fills, funding and attributed mining or creditor credits."],
    ],
    "results": [],
    "metrics": {
        "verified_closes": None,
        "win_rate": None,
        "gross_pnl": None,
        "net_pnl": None,
        "fees": None,
        "funding_cashflow": None,
        "drawdown": None,
        "credited_mining_or_debt_unlock": None,
    },
    "archive": {
        "publisher": "CoinGecko cryptoexchange integration test cassettes of original FMEX HTTP responses",
        "source_pull_request": "https://github.com/coingecko/cryptoexchange/pull/1903",
        "source_commit": "24ebe3d290b6083da481911282f3cfb11b78d5de",
        "source_tree": "https://github.com/coingecko/cryptoexchange/tree/24ebe3d290b6083da481911282f3cfb11b78d5de/spec/cassettes/vcr_cassettes/Fmex",
        "cassette_receipts": archive["archive_receipts"],
        "records": {label: {k: v for k, v in entry.items() if k != "data"} for label, entry in responses.items()},
        "depth": {
            "timestamp_utc": utc_ms(depth["ts"]),
            "sequence": depth["seq"],
            "levels_each_side": len(asks),
            "bid_price_quantity": [float(bids[0][0]), bids[0][1]],
            "ask_price_quantity": [float(asks[0][0]), asks[0][1]],
        },
        "ticker": {
            "sequence": ticker["seq"],
            "exchange_event_timestamp": None,
            "last_price": ticker["ticker"][0],
            "bid_price_quantity": ticker["ticker"][2:4],
            "ask_price_quantity": ticker["ticker"][4:6],
        },
        "instrument": {
            "symbol": instrument["name"],
            "type": instrument["type"],
            "inverse": instrument["inverse"],
            "usd_face_multiplier": instrument["multiplier"],
            "tick_usd": instrument["minimum_price_increment"],
            "instrument_settlement_fee_rate": instrument["settlement_fee_rate"],
        },
        "funding_and_index": {
            "estimated_funding_timestamp_utc": utc_ms(indexes[".btcusdfr"][0]),
            "estimated_funding_percent": 0.0059,
            "indexed_8h_funding_timestamp_utc": utc_ms(indexes[".btcusdfr8h"][0]),
            "indexed_8h_funding_percent": -0.0055,
            "index_capture_http_date": index_row["http_date"],
            "spot_index": indexes[".btcusd_spot"][1],
            "mark_index": indexes[".btcusdfair"][1],
            "open_interest_contracts": responses["open_interest"]["data"]["BTCUSD_P"],
            "adapter_reference": "https://github.com/coingecko/cryptoexchange/blob/24ebe3d290b6083da481911282f3cfb11b78d5de/lib/cryptoexchange/exchanges/fmex/services/contract_stat.rb",
            "issuer_schema": "https://web.archive.org/web/20200311155348id_/https://developer.fmex.com/zh.html",
            "settlement_scope": "The 8-hour index is stamped after the public capture. The two published rates and symbol settlement-fee parameter do not evidence a clearing payment, applicable trade commission, or an attributed balance change.",
        },
        "bound": "This provenance covers one public ticker, one aggregated L150 snapshot, one index response, one contract-stat response and one instrument response. The independently queried ticker and depth print different bid sizes, 40 and 42. There is no contiguous order/trade sequence, owner-level queue, exchange order lifecycle, commission ledger, settled funding record, paid mining reward or credited debt release in these cassettes.",
    },
    "source_provenance": archive["strategy_sources"],
    "additional_helper_boundary": {
        "forks": read("checked_fmz_forks.json"),
        "interpretation": "The two fork scripts are byte-identical to the pinned #358 body. Both lack an original calcDepth implementation returning ask price, first metric, bid price and second metric. A legacy #359 function accepting depth selects the same prices in the independent calculation and returns only two slots.",
    },
    "offline_diagnostics": {
        "entitlement": "The November 2019 market data predates the 2020 creditor programme. Later source variants are tested retrospectively with the public responses and their published defaults. The testnet URL settings are intercepted, and production market inputs drive mock order requests.",
        "account_and_clock": "One poll against public responses with fixed archive wall-clock input, flat stub holdings and a stub 1 BTC account where required. For #10/#11 the 100-contract directional fixture is a second independent run. No exchange fill, cashflow or reward is inferred.",
        "execution": runtime,
        "independent_allocation_check": {
            "first_30_candidates_size": len(candidates),
            "total_grid_size": len(grid),
            "amount_100_total_scheduled": sum(allocations),
            "amount_100_estimated_cycle_share_ppm": float(estimate),
        },
    },
    "artifact_hashes": {name: digest(name) for name in artifacts},
}
name = "fmz-native-round106-10-11-358-359-fmex-coingecko-cassettes.json"
(ROOT / name).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
print(digest(name), name)

