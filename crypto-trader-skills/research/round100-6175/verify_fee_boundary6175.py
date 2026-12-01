"""Recompute the fixed 2024 Luxor cash leg and verify its fee-identification boundary."""
import argparse
from datetime import date,timedelta
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import Request,urlopen

from bs4 import BeautifulSoup
from pypdf import PdfReader

LOOKBACK = "https://hashrateindex.com/blog/hashrate-derivatives-monthly-lookback-august-2024-2/"
MARGIN = "https://hashrateindex.com/blog/luxor-derivatives-lowers-margin-requirements-for-forwards/"
LEGAL = "https://luxor.tech/mining/derivatives/disclosure"
ISDA = "https://storage.googleapis.com/luxcorp-assets/images/corp-site-premium/pdf/ISDA_Updated_General_Disclosure_Statement_July_2021.pdf"
NDF = "https://docs.luxor.tech/platform/derivatives/luxor-contract-and-market-details/luxors-nondeliverable-bitcoin-hashrate-forward"
BOOK = "https://docs.luxor.tech/platform/derivatives/getting-started/order-book"
CONTRACT = "https://docs.luxor.tech/platform/api/derivatives/get-contract-details"
DISPLAY = "https://docs.luxor.tech/images/specific-contract.png"
FIXINGS = "https://data.hashrateindex.com/hi-api/hashrateindex/hashprice?span=5Y&currency=BTC&hashunit=PHS&bucket=1D"
REPORT = "https://hashrateindex.com/blog/content/files/2024/07/HashrateIndexQ2-2024Report-1.pdf#page=9"

def checked(path, digest):
    raw=path.read_bytes()
    assert sha256(raw).hexdigest()==digest, path
    return raw

def flatten(html):
    return " ".join(BeautifulSoup(html,"html.parser").get_text(" ",strip=True).split())

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fixings-dir",type=Path,required=True)
    ap.add_argument("--terms-dir",type=Path,required=True)
    ap.add_argument("--output",type=Path,required=True)
    args=ap.parse_args()
    f,t=args.fixings_dir,args.terms_dir
    data_hash="f89781e5f0054e9ba6c5504b5616fd6fc8cb004c5e6d1e836275bdad8c8f5349"
    source_fix=json.loads(checked(f/"btc-phs-5y-1D.json",data_hash),parse_float=D)
    index={row["timestamp"][:10]:row["price"] for row in source_fix["data"]}
    start,finish=date(2024,9,1),date(2024,12,31)
    days=[(start+timedelta(days=i)).isoformat() for i in range((finish-start).days+1)]
    size,strike=D(16),D("0.0007")
    notional=size*strike*len(days)
    fixed=[size*(strike-index[day]) for day in days]
    net=sum(fixed,D(0))
    assert len(days)==122 and notional==D("1.3664") and net==D("0.06362368")
    peak=running=drawdown=D(0)
    for flow in fixed:
        running+=flow
        peak=max(peak,running)
        drawdown=max(drawdown,peak-running)
    assert drawdown==D("0.01142208")
    margin_hash="1b845c43a44fb34b191fd542dff461ecff4fec87fe17a0cd01afedad410d2485"
    margin=flatten(checked(t/"dated-margin.html",margin_hash))
    assert "flat 18% for BTC-denominated contracts" in margin and "Initial Margin" in margin
    legal_hash="5e59f34792c65760c1086f15d52512cfd74d035c87976380d178876a1b7404a0"
    assert ISDA.encode() in checked(t/"legal.html",legal_hash)
    isda_hash="3fe99165dc11c788bd7ddb94eea6498376bb98167cdf35e9b28a05cfeeceef28"
    pdf=t/"disclosure-isda.pdf"
    checked(pdf,isda_hash)
    reader=PdfReader(pdf)
    page={i:" ".join(reader.pages[i-1].extract_text().split()) for i in (9,46,47)}
    assert "terms may include or reflect an adjustment for fees or commissions" in page[9]
    assert "profits may derive from explicit fees and commissions, or may be implicit" in page[46]
    assert "structuring fee distinct from payments" in page[47]
    book=checked(f/"book.md","370290d5636bf57a0b8d55ca08f92728c7b2b577e59c09780cc231653ed5b80f").decode()
    assert "both deliverable and non-deliverable forwards" in book
    assert "contact the appropriate counterparties to confirm the trades" in book
    assert "Luxor is the counterparty to both" in book
    schema=checked(f/"api-contract-details.md","6f391568beccee59571d85462efa870cf0102458aaa022b23075a82ffda8fe30").decode()
    assert "expired_gain_loss" in schema and "**fee" not in schema.lower()
    checked(f/"specific-contract.png","7d882d6765bf5bdd0fe63c4d1b82269bcb507004c309535721785ddce4f04630")
    with urlopen(Request(LOOKBACK,headers={"User-Agent":"Mozilla/5.0"}),timeout=12) as response:
        look=flatten(response.read())
    assert "average monthly mid-market price" in look
    assert "discount of DF’s relative to NDF’s as the interest rate" in look
    assert "10-13% annualized range" in look
    assert "0.0797BTC per block per day" in look
    output={
        "strategy_id":6175,
        "coverage":[[6175,"Pending · issuer separates embedded pricing from explicit OTC charges",
                     "All 122 published BTC fixings reconcile the displayed +0.06362368 BTC cash difference. Luxor’s linked ISDA disclosure allows fees embedded in pricing and distinct charges. The dated 18% is margin and the 10–13% benchmark is a separate deliverable financing discount. No executed NDF fee terms or attributed debit/credit support a net result."]],
        "results":[],
        "cash_model":{
            "date_span":days[0]+"/"+days[-1],"daily_rate_count":len(days),"daily_ph":str(size),
            "fixed_btc_per_ph_day":str(strike),"fixed_notional_btc":str(notional),
            "gross_cash_difference_btc":str(net),"gross_cash_difference_drawdown_btc":str(drawdown),
            "ordinary_2024_initial_margin_rate":"0.18","ordinary_initial_collateral_btc":str(notional*D(".18")),
            "actual_charge_or_fee_btc":None,"net_cashflow_btc":None,
            "conditional_nonnegative_cost_formula":"Net BTC = 0.06362368 BTC - separately charged nonnegative costs, if the documented cash difference is received.",
            "cost_break_even":{"aggregate_btc":str(net),"flat_bps_of_fixed_notional":str(net/notional*10000),
                               "equal_btc_per_utc_settlement_day":str(net/len(days)),
                               "equal_btc_per_ph_day":str(net/len(days)/size)},
            "scope":"Day-by-day gross price differences are confirmed. Any pricing adjustment already contained in the published strike is already included. Separate fees, withdrawals, financing costs, actual account movements and an unambiguous no-delivery confirmation are unresolved.",
        },
        "fee_document_checks":{
            "linked_ISDA_pdf_sha256":isda_hash,"checked_ISDA_pdf_pages":[9,46,47],
            "funding_reference_class":"The September 2024 lookback identifies its 10–13% annualized figure as financing for a distinct upfront-deliverable structure relative to the NDF curve. Its network transaction fees enter mining economics and do not price the NDF transaction.",
            "midpoint_reference_class":"The issuer's July 2024 NDF benchmark is the midpoint of quoted bids and offers.",
            "confirmation_boundary":"Luxor separately confirms matches OTC as principal. Public standard pricing is shared by DF and NDF. The public contract-detail schema describes expired gain/loss but gives no separate fee field.",
        },
        "sources":{"ndf":NDF,"confirmed_order_book":BOOK,"contract_schema":CONTRACT,"settled_example":DISPLAY,
                   "funding_2024_lookback":LOOKBACK,"ndf_2024_midpoint_benchmark":REPORT,"margin_april_2024":MARGIN,
                   "margin_sha256":margin_hash,"issuer_disclosure":LEGAL,"issuer_disclosure_sha256":legal_hash,
                   "linked_isda":ISDA,"btc_index_daily":FIXINGS,"btc_index_daily_capture_sha256":data_hash}
    }
    payload=(json.dumps(output,indent=2,sort_keys=True,ensure_ascii=False)+"\n").encode()
    args.output.write_bytes(payload)
    print(sha256(payload).hexdigest(),str(net),str(notional),str(drawdown))

if __name__=="__main__":
    main()
