from decimal import Decimal, localcontext
from hashlib import sha256
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "archive"
D = Decimal

def read_json(name):
    return json.loads((ROOT / name).read_bytes())

def economic_article():
    source = (ARCHIVE / "fmz-debt-formula.html").read_text(encoding="utf-8")
    for marker in ("20000", "13142", "79.2", "34721"):
        assert marker in source
    images = {
        "objective": "1fd76b8fac5a922987d",
        "threshold": "258c1184c17491be08d",
        "derivative": "20facdf6ef97366d259",
        "optimizer": "243ca96088de1f72b6f",
    }
    assert all(asset in source for asset in images.values())
    formula = []
    with localcontext() as context:
        context.prec = 45
        max_budget = D("100")
        for market_volume, market_cost, example_qty, example_net in (
            ("1000", ".0005", "13142", "79.2"),
            ("1000", ".001", "9000", "77"),
            ("10000", ".0005", "34721", "28"),
        ):
            v, c = D(market_volume), D(market_cost)
            amount = (max_budget * v / c).sqrt() - v
            model_profit = max_budget * amount / (amount + v) - amount * c
            quoted_amount = D(example_qty)
            net_at_quoted_size = max_budget * quoted_amount / (quoted_amount + v) - quoted_amount * c
            assert abs(amount - quoted_amount) < 2
            assert abs(model_profit - D(example_net)) > 3
            formula.append({
                "author_example_volume_usd": market_volume,
                "author_example_cost_ratio": market_cost,
                "author_published_order_usd": example_qty,
                "author_stated_objective_value_usd": example_net,
                "computed_optimum_size_usd": str(amount.quantize(D("0.000001"))),
                "computed_objective_optimum_usd": str(model_profit.quantize(D("0.000001"))),
                "computed_objective_at_published_size_usd": str(net_at_quoted_size.quantize(D("0.000001"))),
            })
        derived_threshold = max_budget / D(".0005")
        assert derived_threshold == 200000
    return {
        "source": "https://www.fmz.com/digest-topic/5834",
        "scope": "Arithmetic check of the publisher's illustrative minute-only debt-release objective. The inputs are illustrative and establish neither FMEX historic trade volume nor a payment.",
        "source_formula": "G = (a * B * p) / (a + V) - a * c",
        "source_optimizer": "a = sqrt(B * p * V / c) - V",
        "source_parameters": "Minute credit pool B in BTC, BTC/USD p, other venue market volume V, added size a, total assumed trading cost rate c. The volume-day return is separate.",
        "source_published_threshold_example_usd": "20000",
        "upper_limit_for_positive_objective_by_source_formula_usd": str(derived_threshold.quantize(D("1"))),
        "finite_size_condition": "For positive order size a and positive c, strictly positive G requires V < B*p/c-a.",
        "example_recalculation": formula,
        "source_equation_image_ids": images,
    }

def source_snapshot():
    guide = (ARCHIVE / "fmz-2019-guide.html").read_text(encoding="utf-8")
    assets = {
        "settings": "16611230536d262d4e93",
        "running_status": "168ecfe45e5a6bcf9d03",
    }
    assert all(asset in guide for asset in assets.values())
    return {
        "source": "https://www.fmz.com/digest-topic/4586",
        "settings_image": "https://www.fmz.com/upload/asset/" + assets["settings"] + ".png?width=1300",
        "status_image": "https://www.fmz.com/upload/asset/" + assets["running_status"] + ".png?width=1300",
        "settings_visible": {
            "venue_id": "Futures_FMex", "fmz_pair": "BTC_USD", "base_url": "https://api.testnet.fmex.com",
            "sleep_seconds": 2, "request_contracts": 10, "cached_side_limit": 100,
            "cover_amount_parameter": 2, "position_refresh_seconds": 60, "profit_report_seconds": 60,
            "platform_candle_selector": "30m",
        },
        "running_page_label_last_start": "2019-11-07 16:49:48",
        "running_page_label_strategy_update": "2019-11-07 15:16:58",
        "running_page_visible_object": {
            "buyId": 0, "buyPrice": 9261.5, "buyAmount": 10,
            "sellId": 0, "sellPrice": 9263, "sellAmount": 10, "pos": 0,
        },
        "clock_boundary": "Date/time are displayed FMZ start and strategy labels. The actual quote receipt time/time-zone and order-event transition sequence are unshown.",
        "scope": "The publisher's documented test environment and displayed status. The two displayed side quantities are the strategy's stored order intents. Both stored identifiers and its cached position are zero. No matched lifecycle, execution or reward credit can be derived. The local control independently shows a rejection scenario can produce the exact snapshot; the actual cause remains unknown.",
    }

def cli():
    archive_index = read_json("downloads358.json")
    witnesses = read_json("runtime358.json")
    for name, row in archive_index.items():
        if "sha256" in row:
            actual = sha256((ARCHIVE / name).read_bytes()).hexdigest()
            assert actual == row["sha256"]
    snap = source_snapshot()
    snap_runtime = witnesses["earlier_cases"][2]
    assert snap["running_page_visible_object"] == snap_runtime["decisions"][0]["raw_status"]
    old = witnesses["earlier_cases"][0]
    early_cap_fill = next(event for event in old["events"] if event["kind"] == "fixture delayed fill")
    assert early_cap_fill["resulting_position"] == 110
    assert archive_index["removed.md"]["status"] == 404
    assert archive_index["wayback-cdx-exact.json"]["matching_records"] == 0
    assert all(row.get("matching_snapshot") == {} for k, row in archive_index.items()
               if re.fullmatch(r"wayback-rule-\d+.json", k))
    adapter_reference = (ARCHIVE / "legacy-adapter.go").read_text(encoding="utf-8")
    for method in witnesses["public_goex_adapter_unsupported_queries"]:
        assert method in adapter_reference
    report = {
        "id": 358,
        "title": "FMEX简单交易挖矿机器人",
        "coverage": [[358, "Pending · published FMEX test status and reward programme boundaries verified",
                      "The 2019 FMZ guide records 10-contract bid/ask intent with zero IDs and zero position. Source checks reproduce cap overshoot, a stale empty-position cache, and a rejected replacement that cancels the live quote. Both later releases stop on undefined calcDepth. 2019 FMEX-token mining differs from 2020 BTC debt release. Fill, fee, funding and credited reward records are missing. Win rate, P&L and drawdown are unmeasured."]],
        "results": [],
        "metrics": [],
        "source_scope": {
            "publisher_strategy": "https://www.fmz.com/strategy/171560",
            "legacy_runtime_guide": "https://www.fmz.com/bbs-topic/4476",
            "contract": "FMZ Futures_FMex/BTC_USD swap corresponds to historical FMex inverse-style BTCUSD_P. The 2019 FMZ bridge guide documents cross margin via 0 and a one-contract minimum. The built-in adapter noted in the 2019 guide differs from the publicly archived GoEx bridge.",
            "original_ordering": "Early source computes bid/ask from direct ticker reads. Default 10-contract orders and cross mode. Requests a replacement before canceling prior bid/ask and does not actively constrain maker-only executions. Its position gate reads a cached signed amount and permits equality. The CoverAmount parameter is not referenced by the early script.",
            "later_error": "The 2020 reintroduced and 2023 archive scripts are byte-identical; both first poll 60-second records and stop on unresolved calcDepth. MaxAmount/Fee/PeriodTradeBack/CoverCost are published defaults with no executable reference.",
            "legacy_publisher_confirmed_scope": "The original author explicitly documents production URL as a URL parameter change. Opening the guide at the published default yields a testnet setup. Prior live ticker observations were from production (R70), with no equivalence proved to this testnet's engine or credit programme.",
            "prior_evidence": "fmz-native-round70-358-359-fmex-vintage-evidence.json",
        },
        "publisher_test_status": snap,
        "source_executed_controls": witnesses,
        "mining_and_debt_economics": {
            "contract_settlement_and_launch": {
                "issuer": "https://medium.com/@FCoinOfficial/zhang-jians-comprehensive-interpretation-about-the-first-appearance-of-fmex-contract-exchange-by-9cd633d760b4",
                "facts": "The issuer described daily contract settlement separately from mining, makers earning fees and takers paying, and a one-year lock of sustainable mining FMEX rewards. This verifies a published policy, without a specific dated fill, funding rate, wallet credit or unlock/withdrawal.",
            },
            "maker_terms": {
                "issuer": "https://medium.com/@FCoinOfficial/shopkeeper-investigation-agency-dividends-mining-and-the-community-autonomy-the-troika-of-the-43ba18749dd2",
                "published_cohort_rate_ratio": "-0.00025",
                "scope": "2019-10-22 issuer post offered a real-time 0.025% maker rebate to its first direct recruitment cohort. Default bot eligibility, general customer fee rates and subsequent accrual remain unknown. The 2020 source's Fee=.05 percent is never read.",
            },
            "2019_trade_mining": {
                "unit": "FMEX token",
                "evidence": "Exact authored 2019 document mirrors a 50% daily turnover-share plus per-minute allocations, each 1/2880 of daily pair issuance, with combined release on the following day. The first-party issuer's sustainable-mining statement describes a one-year lock. Necessary realized reward evidence would include financial eligibility, actual reward record and later transfer/liquidity or valuation.",
                "official_original_rule_http_boundary": "Original linked Zendesk request returned 403, six Wayback availability probes gave no snapshot and exact prefix CDX returned no records. The archived strategy reproduces the algorithm and links the now-unavailable original.",
            },
            "2020_debt_release": {
                "unit": "BTC equivalent of eligible creditor debt released",
                "scope": "Same author's July 2020 guide describes a reorganization debt-release incentive, paired day share plus minute shares, and next-day return. An eligible frozen balance, pair/time quotas, transaction basis, sign/fees, creditor caps and payout record are needed before recognizing realized BTC.",
                "quantitative_article_check": economic_article(),
            },
        },
        "archive_manifest": archive_index,
        "remaining_dependency": "Historical FMex BTCUSD_P received BBO and matching trade/depth with observed sequence, actual per-order acceptance, maker/taker identity and paid fees, funding and/or settlement as applicable, both completed position legs, and same-account eligible credited and realizable reward under the correct venue and program vintage. The current pinned host program would additionally need an exact publisher-supported missing helper and declarations to run.",
    }
    file = ROOT / "fmz-native-round83-358-fmex-fee-reward-lifecycle.json"
    file.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(file)
    print("Canonical SHA-256", sha256(file.read_bytes()).hexdigest())
    for samples in report["mining_and_debt_economics"]["2020_debt_release"]["quantitative_article_check"]["example_recalculation"]:
        print(samples["author_stated_objective_value_usd"], samples["computed_objective_optimum_usd"])

if __name__ == "__main__":
    cli()
