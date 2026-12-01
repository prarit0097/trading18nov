"""Recompute the R84 evidence for Luxor's unsettled attribution question."""
import argparse
import hashlib
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

REPORT = "luxor-6175-r84-attribution-evidence.json"
COMPANION = "nonpine-round84-luxor-6175-attribution.json"
D = Decimal
ROOT = "https://docs.luxor.tech"
S3 = "https://kgc0418-tdw-data-0.s3.amazonaws.com"
ARCHIVE = "CFTC_CUMULATIVE_COMMODITIES_2024_08_09.zip"
FILING_DATE = date(2024, 8, 9)

LOCAL_CAPTURES = {
    "dated_initial_margin": ("dated-margin.html", "https://hashrateindex.com/blog/luxor-derivatives-lowers-margin-requirements-for-forwards/"),
    "deliverable_launch": ("delivery-launch.html", "https://luxor.tech/news/corporate-news/article/luxor-offers-hashrate-forward-with-upfront-fixed-payment"),
    "issuer_legal_page": ("legal.html", "https://luxor.tech/mining/derivatives/disclosure"),
    "issuer_linked_generic_disclosure": ("disclosure-isda.pdf", "https://storage.googleapis.com/luxcorp-assets/images/corp-site-premium/pdf/ISDA_Updated_General_Disclosure_Statement_July_2021.pdf"),
    "corporate_telegram_preview": ("telegram-public.html", "https://t.me/s/luxormining"),
    "archive_user_guide": ("dtcc-guide.pdf", f"{S3}/gtr/static/gtr/docs/RT_PPD_quick_ref_guide.pdf"),
}
SCHEMA_CAPTURES = {
    "private_payment_schema": ("api-payments.md", f"{ROOT}/platform/api/derivatives/get-payments.md"),
    "private_contract_schema": ("api-contract-details.md", f"{ROOT}/platform/api/derivatives/get-contract-details.md"),
    "confirmed_orders": ("book.md", f"{ROOT}/platform/derivatives/getting-started/order-book.md"),
    "issuer_changelog": ("changelog.md", f"{ROOT}/platform/changelog.md"),
}
PRIOR_REPORT = "luxor-settled-contract-6175-round79-evidence.json"
PRIOR_SHA = "658d91b7d0aac36545605fe2cd8e2d7536927d4d116514a1e8dd68f385fbd8a9"
DAY_FILE = "btc-phs-5y-1D.json"
DAY_URL = "https://data.hashrateindex.com/hi-api/hashrateindex/hashprice?span=5Y&currency=BTC&hashunit=PHS&bucket=1D"
DAY_ONE, DAY_LAST = date(2024, 9, 1), date(2024, 12, 31)
# Independent transcription of the aggregate late-December screenshot in sats.
SHOWN_SHORT = [350592, 349280, 340224, 349760, 355424, 356704, 361664, 365984, 379200, 384096]
SHOWN_LONG = [-54780, -54575, -53160, -54650, -55535, -55735, -56510, -57185, -59250, -60015]


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def source(folder, spec, capture_set):
    name, url = spec
    return {"capture_set": capture_set, "file": name, "url": url, "sha256": digest(folder / name)}


def settlements(previous):
    rates = {}
    data = json.loads((previous / DAY_FILE).read_text(encoding="utf-8"), parse_float=D)["data"]
    for row in data:
        when = date.fromisoformat(row["timestamp"][:10])
        if DAY_ONE <= when <= DAY_LAST:
            assert row["timestamp"] == f"{when}T00:00:00Z"
            amount = row["price"] * 100_000_000
            assert when not in rates and int(amount) == amount
            rates[when] = int(amount)
    dates = [DAY_ONE + timedelta(days=i) for i in range((DAY_LAST - DAY_ONE).days + 1)]
    assert sorted(rates) == dates and len(dates) == 122
    fixed_rate_sats = 70_000
    fixed_per_leg = 16 * fixed_rate_sats * len(dates)
    market_per_leg = 16 * sum(rates.values())
    short_diff = fixed_per_leg - market_per_leg
    running, peak, drawdown = 0, 0, 0
    for when in dates:
        running += 16 * (fixed_rate_sats - rates[when])
        peak = max(peak, running)
        drawdown = max(drawdown, peak - running)
    assert (fixed_per_leg, market_per_leg, short_diff, drawdown) == (136_640_000, 130_277_632, 6_362_368, 1_142_208)
    assert running == short_diff

    differences = [fixed_rate_sats - rates[when] for when in dates[-10:]]
    assert [32 * diff for diff in differences] == SHOWN_SHORT
    assert [-5 * diff for diff in differences] == SHOWN_LONG
    single, combined = 16 * sum(differences), sum(SHOWN_SHORT) + sum(SHOWN_LONG)
    assert combined == 27 * sum(differences) and combined != single
    policy_margin = D("0.18") * fixed_per_leg
    assert policy_margin == 24_595_200
    return {
        "unit": "BTC satoshi",
        "scope": "Published historical cash-difference leg. Candidate physical comparison is an index equivalence exercise.",
        "days": len(dates),
        "fixed_notional_sats": fixed_per_leg,
        "equal_hashrate_index_equivalent_sats": market_per_leg,
        "displayed_full_leg_cash_difference_sats": short_diff,
        "cumulative_daily_difference_drawdown_sats": drawdown,
        "flat_18_percent_conditional_initial_margin_sats": int(policy_margin),
        "actual_initial_margin_receipt_sats": None,
        "actual_trading_cost_sats": None,
        "attributed_net_settlement_sats": None,
        "aggregate_overlap": {
            "first_bucket_utc": str(dates[-10]),
            "last_bucket_utc": str(dates[-1]),
            "displayed_daily_fixings": 10,
            "single_16_ph_seller_sats": single,
            "displayed_32_ph_short_sats": sum(SHOWN_SHORT),
            "displayed_5_ph_long_sats": sum(SHOWN_LONG),
            "net_27_ph_short_sats": combined,
            "last_single_16_ph_seller_sats": 16 * differences[-1],
            "last_net_27_ph_short_sats": 27 * differences[-1],
        },
    }


def evidence(scratch, previous, prior):
    assert digest(prior) == PRIOR_SHA
    report = json.loads(prior.read_text(encoding="utf-8"))
    assert report["one_settled_case"]["published_type"] == "STANDARD"
    assert report["one_settled_case"]["published_trade_date"] == str(FILING_DATE)
    assert report["sources"]["issuer_daily_btc_rates"]["sha256"] == digest(previous / DAY_FILE)
    captures = {key: source(scratch, spec, "R84 scratch") for key, spec in LOCAL_CAPTURES.items()}
    captures.update({key: source(previous, spec, "R79 scratch") for key, spec in SCHEMA_CAPTURES.items()})
    archive_error = (scratch / "dtcc-2024-08-09-s3.tmp").read_text(encoding="utf8")
    error = re.search(r"<Code>(.*?)</Code>", archive_error).group(1)
    storage = re.search(r"<StorageClass>(.*?)</StorageClass>", archive_error).group(1)
    assert (error, storage) == ("InvalidObjectState", "DEEP_ARCHIVE")
    payment_text = (previous / "api-payments.md").read_text(encoding="utf8")
    payment_fields = re.findall(
        r"^    - \*\*([a-z_]+)\*\*",
        payment_text[payment_text.index("- **payments**"):payment_text.index("- **pagination**")],
        flags=re.MULTILINE,
    )
    assert payment_fields == ["date_time", "type", "amount"]
    book_text = (previous / "book.md").read_text(encoding="utf8").lower()
    assert "standard pricing is available for both deliverable and non-deliverable" in book_text
    assert "telegram" in book_text and "is the counterparty" in book_text
    assert "small discrepancies in daily expected payout vs actual payout" in " ".join((previous / "changelog.md").read_text(encoding="utf8").split())
    assert "a flat 18% for BTC-denominated contracts" in (scratch / "dated-margin.html").read_text(encoding="utf8")
    return {
        "strategy_id": 6175,
        "classification": "Pending · actual OTC delivery class, settlement transfer and net charges unproved",
        "predecessor": {"file": PRIOR_REPORT, "sha256": PRIOR_SHA},
        "captures": captures,
        "historical_fixings": source(previous, (DAY_FILE, DAY_URL), "R79 scratch"),
        "qualified_closed_net_results": 0,
        "recomputed": settlements(previous),
        "attribution": {
            "confirmation_date": str(FILING_DATE),
            "observed_product_flag": "STANDARD",
            "confirmed_delivery_class": None,
            "eligibility": {
                "source": f"{ROOT}/platform/derivatives/resources",
                "evidence": "Luxor requires Eligible Contract Participant status for its market. Its public examples include asset tests or commercial-risk hedging qualifications. No eligibility verification is attached to the pictured contract.",
            },
            "execution": {
                "evidence": "Luxor confirms both OTC sides and lists a one-way Telegram group for executed trade notices. The order book documentation supplies no trade-tape link and the corporate footer link resolves to a general group preview.",
                "quote_endpoint": f"{ROOT}/hashrateindex/api/derivatives/get-derivatives-live-hashrate-forward",
                "quote_semantics": "Authenticated highest bid / lowest ask average. No execution, settlement, or fee rows.",
            },
            "payments": {
                "public_schema_payment_row_fields": payment_fields,
                "publication_scope": "No contract identifier or transaction hash in the row schema. The public screenshot used for this case displays expired gain under the contract details. The unrelated balances illustration cannot tie the showcased contract to a remittance.",
                "attributed_transfer_reference": None,
                "dated_display_caution": "The issuer's 2026-02-03 changelog explicitly references an expected-vs-actual daily payout display correction. It neither dates the example screenshot nor evidences an error on this contract.",
            },
            "net_costs": "The dated margin policy is a collateral amount assuming ordinary BTC initial margin. It is not a fee or funding estimate. The linked generic ISDA disclosure permits terms that may reflect costs. It gives no actual fee, funding, delivery or withdrawal charge for this position.",
            "equivalence_witness": "The fixed amount and equal-hashrate index benchmark differ by precisely the published cash-difference amount. A cash-only NDF and a physical delivery valued at its contemporaneous index can share that economic difference even though their cash and delivery obligations differ.",
        },
        "bulk_archive_probe": {
            "dtcc_dashboard": "https://pddata.dtcc.com/ppd/search",
            "dashboard_download_candidate": f"https://pddata.dtcc.com/ppd/api/report/cumulative/cftc/{ARCHIVE}",
            "dashboard_candidate_http_status": 404,
            "documented_s3_layout_candidate": f"{S3}/cftc/eod/{ARCHIVE}",
            "s3_candidate_http_status": 403,
            "s3_response_code": error,
            "s3_response_storage_class": storage,
            "archive_rows_read": 0,
            "interpretation": "This scoped bulk file path was unavailable. It does not establish whether the trade was reported, in this repository or elsewhere, and even an anonymized print would require a separate link to remittance and fees.",
        },
    }


def write_json(path, data, check):
    expected = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if check:
        assert path.read_bytes() == expected, path
    else:
        path.write_bytes(expected)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scratch", type=Path)
    parser.add_argument("round79_captures", type=Path)
    parser.add_argument("published_round79_report", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = args.scratch / REPORT
    write_json(report, evidence(args.scratch, args.round79_captures, args.published_round79_report), args.check)
    modern = {
        "classification": "Pending · exact historical 16 PH/s price-difference leg reconciled with unresolved OTC cash attribution",
        "coverage": [[6175, "Pending · OTC contract-to-payment and net costs unresolved",
                      "Luxor's 122 Sep–Dec 2024 BTC fixings match the settled 16 PH/s sell display at +0.06362368 BTC. A 10-day overlapping dashboard combines 32 PH/s shorts and 5 PH/s longs. Luxor's public payment row schema lacks a contract key, STANDARD applies to both delivery classes, and neither actual fees nor account-level cash transfer is attributable."]],
        "results": [],
        "source_report": REPORT,
        "source_report_sha256": digest(report),
        "verifier": Path(__file__).name,
    }
    write_json(args.scratch / COMPANION, modern, args.check)
    print("R84 #6175 reproduced 122 daily fixings, 10 aggregate screenshot rows and Pending coverage.")
    for name in (REPORT, COMPANION, Path(__file__).name):
        print(digest(args.scratch / name), name)


if __name__ == "__main__":
    main()
