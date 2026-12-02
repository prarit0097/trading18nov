"""Verify the published OKX fixed-coupon text and scope of its illustrations."""
from argparse import ArgumentParser
from decimal import Decimal as D, localcontext
from hashlib import sha256
import json
from pathlib import Path
def independent_arithmetic():
    with localcontext() as ctx:
        ctx.prec=35
        principal_a, strike_a, observation_a = map(D,("100000","95000","80000"))
        principal_b, strike_b, observation_b = map(D,("1","105000","112000"))
        units_a = principal_a/strike_a
        cash_b = principal_b*strike_b
        # Cross-check synthetic principal marks via an algebraically independent loss expression.
        mark_a = units_a*observation_a
        assert units_a.quantize(D("0.000001")) == D("1.052632")
        assert (principal_a-mark_a).quantize(D(".01")) == (
            principal_a*(strike_a-observation_a)/strike_a).quantize(D(".01"))
        assert principal_b*observation_b-cash_b == D(7000)
        coupon_day = principal_a*D("0.10")/D(365)
        return {"australia_worked_examples_only":{
                    "bullish_principal_btc":str(units_a),"illustrative_expiry_mark_usdt":str(mark_a),
                    "bullish_principal_value_change_before_coupon_usdt":str(mark_a-principal_a),
                    "bearish_principal_usdt":str(cash_b),"bearish_principal_mark_vs_holding_change_usdt":str(
                        cash_b-principal_b*observation_b),
                    "coupon_fee_and_rounding_excluded_by_issuer":True},
                "campaign_day_count_sensitivity":{"illustrative_principal_usdt":str(principal_a),
                    "illustrative_annual_rate":"0.10","one_day_gross_coupon_usdt":str(coupon_day),
                    "extra_day_accrual_after_ko":False,
                    "claim":"This is a one-day model sensitivity, not a paid amount. The actual confirmation determines the count."}}


def main():
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    args=p.parse_args()
    receipt_path=args.root/"issuer-clause-checks.json"
    receipts=json.loads(receipt_path.read_bytes())
    assert len(receipts)==11 and all(x["matched"] for r in receipts for x in r["matches"])
    assert all(r["url"].startswith("https://www.okx.com/") for r in receipts)
    citations={"retrieval":"Rendered public issuer pages; direct raw HTML downloads timed out.",
               "source_clause_checks_sha256":sha256(receipt_path.read_bytes()).hexdigest(),
               "checks":receipts}
    result={"id":6166,"results":[],
            "coverage":[[6166,"Pending · dated issuer clauses expose bearish conversion wording gap",
                         "Global Scenario G models above-strike bearish conversion without knock-in, while the expiry clause omits that branch. The August Australia terms state the branch and require a dated confirmation for coupon periods, fees and settlement. Public example arithmetic reproduces. No accepted ticket or credited payments found."]],
            "sources":citations,
            "comparison":{
                "global_scenario_G3":{"display":"June-updated public terms illustrate a KO-only bearish note with above-strike conversion at expiry.","condition":"No KO, no KI barrier, expiry above strike.","illustrative_principal":"1 BTC converted at 99,000 strike","coupon":"Four weekly BTC coupons, rate unspecified."},
                "global_section_4_4_f":{"documentary_gap":"The operative bearish expiry subclause requires a KI event for above-strike conversion and omits express no-KI wording. The bullish counterpart includes express no-KI wording.","explanation":"No-KI above-strike bearish settlement is stated in the illustration and omitted from the operative list. This is a public wording gap, not a finding about any accepted ticket."},
                "australia_2026_08_13_sections_4_5_7_13":{"treatment":"Express above-strike bearish conversion where no KI barrier applies.","preconditions":"Accepted confirmation supplies accrual start, coupon periods/payment dates, any fee, alternate observation method/precision, settlement override, and governing document version.","day_count":"Actual number of coupon-period days divided by 365. The coupon ends on the KO date inclusive even if credit is processed later.","payment_record_needed":True},
                "version_boundary":"Separate geographic documents published on different dates. The Australia terms do not amend a global note, and later regional terms cannot be assigned to an earlier note without the confirmation.",
                "public_discovery":"Subscription master terms, updated OTC FAQ and June launch expansion provide procedural evidence only. The later expansion covers different products."
            },
            "arithmetic":independent_arithmetic(),
            "remaining":["Dated accepted note/written confirmation with jurisdiction and governing text version.",
                         "Accepted coupon rate, prior coupons, accrual date, observation/fixing, settlement date, rounding and fees.",
                         "Credited coupon and principal amounts and their assets/timestamps."],
            "scope":"Only public issuer documents and illustrative principal/coupon arithmetic. No historical proxy pricing, account records, or valued actual P&L."
           }
    path=args.root/"nonpine-round113-okx-6166-acceptance-terms.json"
    path.write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    print(path.name, sha256(path.read_bytes()).hexdigest())


if __name__=="__main__":
    main()

