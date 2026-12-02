from argparse import ArgumentParser
import ast
from datetime import datetime, timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import json

parser = ArgumentParser()
parser.add_argument("captures", type=Path)
parser.add_argument("round61", type=Path)
parser.add_argument("round112_eth", type=Path)
args = parser.parse_args()
root = args.captures
commit = "0bf0eb6dc3b25ca8dde90fb9f7705a619a940aa0"
commit_link = "https://github.com/bybit-exchange/advanced-skills/commit/" + commit
source_url = "https://raw.githubusercontent.com/bybit-exchange/advanced-skills/" + commit
source_url += "/dual-asset-buy-low/scripts/buy_low.py"
MINUTE = 60_000
START = 1796196540000
END = 1796198400000
ROUND61 = "3c24de41bfad5bb6b09376c067f68663cb5f706f3c026a23d43507056e0b5aa8"
ETH112 = "4060ce61f6cd29b0eb56250648fb6b9d8e771a467787e5ebe6b5fbc68691e6b5"
TERMS = "2fc8cb63eb8277a4b6b3d3a07c0bf3fdb7fd7859d799bb64d9429792cf690ecf"


def checked(path, expected):
    data = path.read_bytes()
    assert sha256(data).hexdigest() == expected, path
    return data


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).isoformat()


source_sha = "feadc70c8c3fe0b00fb3956b748b84be32afac8346dd963fbd852bb0698f8dcf"
source = checked(root / "issuer-buy-low.py", source_sha)
doc_sha = "e6f2eb5699395fb854d873c0d9b145e2029ccd26a63fc9dc35bca0b9ab969655"
doc = checked(root / "issuer-buy-low-spec.md", doc_sha)
assert b"--target-coin BTC --target-price 60000" in doc
assert b"| 500 |" in doc and b"| 0.10 |" in doc and b"| shortest |" in doc
checked(root / "issuer-terms-20260722.pdf", TERMS)
commit_sha = "a0f82bb35894f4e225c04ca03e9d8db790ef53f0cbc2ec5bd30ff5319bdbf2b7"
commit_receipt, = json.loads(checked(root / "bybit-buy-low-source-commit.json", commit_sha))
assert commit_receipt["sha"] == commit and commit_receipt["commit"]["author"]["date"] == "2026-07-02T06:54:06Z"

report61 = json.loads(checked(args.round61, ROUND61))
eth_control = json.loads(checked(args.round112_eth, ETH112))
btc = report61["mainnet_public_rest"]["BTC"]
catalog = btc["product_info"]["server_result"]["result"]["list"]
eligible = [p for p in catalog if (p["baseCoin"], p["quoteCoin"], p["status"], p["isVipProduct"])
            == ("BTC", "USDT", "Available", False)]
assert len(eligible) == 8
candidate, = [p for p in eligible if p["duration"] == "1d"]
assert candidate["productId"] == "164308"
assert not [p for p in eligible if p["duration"].endswith("h")]
assert all(int(p["duration"][:-1]) >= 1 for p in eligible)
batch, = [r for r in btc["quote_batches"] if r["product"]["productId"] == candidate["productId"]]
assert batch["product"] == candidate
envelope = batch["quotes"]["server_result"]
snapshot_clock = envelope["time"]
assert int(candidate["subscribeStartAt"]) <= snapshot_clock < int(candidate["subscribeEndAt"])
assert int(candidate["settlementTime"]) == END - 1000
quotes, = envelope["result"]["list"]
assert quotes["productId"] == candidate["productId"]

# Run only the two pure functions from the pinned issuer source. Supply no client.
def frozen_quotes(client, pid, logger=None):
    assert client is None and pid == candidate["productId"]
    return quotes


namespace = {"time": SimpleNamespace(time=lambda: snapshot_clock / 1000),
             "get_product_quotes": frozen_quotes}
wanted = {"find_best_quote", "check_conditions"}
nodes = [node for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name in wanted]
assert {node.name for node in nodes} == wanted
exec(compile(ast.Module(body=nodes, type_ignores=[]), "pinned_issuer_pure_functions.py", "exec"), namespace)
initial = namespace["find_best_quote"]([candidate], None, 60000, 0.10, "shortest")
same_snapshot = namespace["check_conditions"](None, "164308", 60000, 0.10)
assert (initial["strike"], initial["apyE8"]) == (57000, 23320154)
assert (same_snapshot["strike"], same_snapshot["apyE8"]) == (60000, 261865646)


def window_rows(manifest_name, manifest_sha, category, mode):
    receipts = json.loads(checked(root / manifest_name, manifest_sha))
    same_rows = []
    for receipt in receipts:
        payload = json.loads(checked(root / receipt["file"], receipt["sha256"]))
        assert payload["retCode"] == 0 and payload["time"] > END
        assert payload["result"]["symbol"] == "BTCUSDT"
        assert payload["result"]["category"] == category
        rows = sorted(payload["result"]["list"], key=lambda r: int(r[0]))
        assert [int(row[0]) for row in rows] == list(range(START, END, MINUTE))
        assert all(len(row) == (7 if mode == "spot" else 5) for row in rows)
        same_rows.append(rows)
    assert len(same_rows) == 2 and same_rows[0] == same_rows[1]
    return same_rows[0], receipts


spot, spot_receipts = window_rows("dec2-btc-fixing-receipts.json",
    "d3d9b4bd60bc356742c47ae50300994da76324705d55e1d096676f0c490dced7", "spot", "spot")
index, index_receipts = window_rows("dec2-btc-index-receipts.json",
    "9e805bb5118e52bf041d927996582f5606bfb43fcac8a7f64b1427756d5fc894", "linear", "index")


def stats(rows, weights, spot):
    lo, hi, end = [[D(row[n]) for row in rows] for n in (3, 2, 4)]
    output = {"low": min(lo), "high": max(hi),
              "equal_minute_close_mean_diagnostic": sum(end) / len(rows)}
    if weights is not None:
        output["time_weighted_extrema_bounds_if_uniform_time_sampling"] = [
            sum(x * w for x, w in zip(values, weights)) / sum(weights) for values in (lo, hi)]
    if spot:
        output["all_trades_vwap_diagnostic"] = sum(D(row[6]) for row in rows) / sum(D(row[5]) for row in rows)
    return output


weights = [1, *([60]*29), 59]
stats_by_source = {
    mode: {"nominal_30m": stats(rows[1:], [60]*30, mode == "spot"),
           "enclosing_31m": stats(rows, None, mode == "spot"),
           "exact_product_clock_time_weighted_extrema_if_uniform":
               stats(rows, weights, False)["time_weighted_extrema_bounds_if_uniform_time_sampling"]}
    for mode, rows in (("spot", spot), ("linear_index", index))
}
assert all(group["enclosing_31m"]["low"] > 57000 for group in stats_by_source.values())
assert spot and stats_by_source["spot"]["nominal_30m"]["equal_minute_close_mean_diagnostic"] < 60000
assert stats_by_source["spot"]["nominal_30m"]["all_trades_vwap_diagnostic"] > 60000
assert all(g["exact_product_clock_time_weighted_extrema_if_uniform"][0] < 60000 <
           g["exact_product_clock_time_weighted_extrema_if_uniform"][1] for g in stats_by_source.values())

def terms(selection):
    k = D(str(selection["strike"]))
    apy_i = selection["apyE8"]
    q, = [q for q in quotes["buyLowPrice"] if D(q["selectPrice"]) == k and int(q["apyE8"]) == apy_i]
    assert snapshot_clock < int(q["expiredAt"])
    assert D(candidate["minPurchaseQuoteAmount"]) <= 500 <= D(q["maxInvestmentAmount"])
    dollars = D(500) * (1 + D(apy_i) / D(10**8) / D(365))
    return {"quote": q, "strike_usdt": k, "annual_rate_fraction": D(apy_i) / (10**8),
            "illustrative_principal_usdt": "500", "usdt_branch_payout_before_rounding": dollars,
            "btc_branch_payout_before_rounding": dollars/k}


report = {
    "schema_version": 1, "round": 119,
    "coverage": [
        [6162, "Pending - issuer source replay chooses two different strikes",
         "The precise frozen December BTC catalog and issuer logic produce a 57,000 first selection and a 60,000 first eligible same-snapshot recheck. The former model retains USDT. The latter lies between different spot price estimators, and the actual refresh, precise product fixing and credit are unavailable."],
        [6163, "Pending - prior December ETH maturity verified but accepted amount unavailable",
         "The independently bounds-checked ETH public quote still lacks an order confirmation, product-specific charges and an attributable terminal credit."]
    ], "results": [],
    "issuer_source": {"commit": commit_link, "author_date_utc": "2026-07-02T06:54:06Z",
                      "commit_receipt_sha256": commit_sha, "script_url": source_url,
                      "script_sha256": source_sha, "description_sha256": doc_sha,
                      "scope": "Run the two pure issuer functions with the saved public quote and simulated read time. No client, order placement, private API or historical refresh executed."},
    "frozen_inputs": {"round61_ref": args.round61.name, "round61_sha256": ROUND61,
                      "catalog_clock_utc": utc(btc["product_info"]["server_result"]["time"]),
                      "quote_clock_utc": utc(snapshot_clock), "quote_endpoint": batch["quotes"]["url"],
                      "ordinary_unique_shortest_product": candidate,
                      "scope": "Ordinary BTC/USDT cohort. The saved catalog has eight ordinary available matching products and one ordinary 1d minimum-duration product, plus a separate VIP 1d product. This study uses the issuer's 60,000 cap, 10% minimum annual rate and illustrative 500 USDT."},
    "initial_selector": terms(initial) | {"branch_if_priced_at_initial_terms": "USDT"},
    "same_snapshot_recheck": terms(same_snapshot) | {
        "branch": None, "historical_refresh_receipt": None,
        "scope": "The original submission path refreshes and replaces strike and rate using the first eligible result. Reapplying that rule to the old response returns a different quote. The frozen check cannot recover any live refresh, approval or booking."
    },
    "native_market": {"spot_receipts": spot_receipts, "linear_index_receipts": index_receipts,
                      "modeled_fixing_window_utc": [utc(START + MINUTE), utc(END)],
                      "enclosing_window_utc": [utc(START), utc(END)],
                      "counterpart_product_clock": [utc(END-1000-30*MINUTE), utc(END-1000)],
                      "bounds_and_diagnostic_estimates": stats_by_source,
                      "scope": "Official terms identify an average spot price determined by Bybit. There is no published weighting rule in the checked terms. The separate linear index is a diagnostic. A 31-minute arithmetic mean is a different window and cannot identify the exact fixing."},
    "fees": {"terms_url": "https://www.bybit.com/common-static/compliance/legal/BYBIT/bf25b3dc46f6202a02c4f14b54682151.pdf",
             "terms_sha256": TERMS, "effective_date": "2026-07-22", "fee_clause": "7",
             "scope": "No separate subscription or redemption fee in the standard published policy. The policy permits exceptions disclosed before subscription. Model amounts use zero separate fees as a standard-policy case and one-day simple ACT/365. The product-specific disclosure, applied charge and credit for an accepted order are unobserved."},
    "eth_control": {"round112_ref": args.round112_eth.name, "sha256": ETH112,
                    "quote_product": eth_control["product_id"],
                    "conditional_eth_payout": eth_control["payout_at_frozen_offer_before_rounding"],
                    "scope": "Prior verified spot range supports the ETH branch for an 8-hour Sell High quote. This research supplied no new ETH acceptance or terminal credit."},
    "actual_settlements_verified": 0
}
out = root / "round119-bybit-6162-6163-authored-selector.json"
out.write_bytes((json.dumps(report, default=str, indent=2) + "\n").encode("utf-8"))
print(out.name, sha256(out.read_bytes()).hexdigest())
