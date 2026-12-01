from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import json

from bs4 import BeautifulSoup
import requests

R = Path(__file__).resolve().parent
name = "nonpine-round68-luxor-hashprice-6175"
b = (R/(name+".json")).read_bytes()
j = json.loads(b)
w = json.loads((R/(name+"-workbook.json")).read_bytes())
assert w["source_report"]["sha256"] == sha256(b).hexdigest()
assert j["coverage"] == w["coverage"] and not j["results"] and not w["results"]
assert w["coverage"][0][0] == 6175 and w["coverage"][0][1].startswith("Pending")

def source(url):
    r = requests.get(url,timeout=15)
    r.raise_for_status()
    return r

def market_map(b):
    return {x["timestamp"]: Fraction(x["price"]) for x in json.loads(b, parse_float=Decimal)["data"]}

s = j["sources"]["public_chart_data"]
with ThreadPoolExecutor(max_workers=3) as pool:
    fresh1 = pool.submit(source, s["daily_url"])
    fresh6 = pool.submit(source, s["six_hour_url"])
    article = pool.submit(source,j["sources"]["venue_january_auction_and_original_monthly_terms"])
    daily = market_map(fresh1.result().content)
    hourly = market_map(fresh6.result().content)
    narrative = " ".join(BeautifulSoup(article.result().content, "html.parser").stripped_strings)
    assert "$62.00" in narrative and "$63.00" in narrative and "$70.69" in narrative
    assert "at contract expiration" in narrative and "settled in cash or stablecoin" in narrative
for key, label in (("daily", "1D"), ("six_hour", "6H")):
    local = (R/f"usd-phs-5y-{label}.json").read_bytes()
    assert sha256(local).hexdigest() == s[key+"_response_sha256"]

for item in j["daily_index_reconstruction"].values():
    dates, prices, diffs = zip(*item["daily_checks"], strict=True)
    start = date.fromisoformat(dates[0][:10])
    assert list(dates) == [f"{start+timedelta(days=k)}T00:00:00Z" for k in range(item["calendar_days"])]
    for label, px, diff in zip(dates, prices, diffs, strict=True):
        checks = [hourly[label[:10]+f"T{h:02d}:00:00Z"] for h in (0,6,12,18)]
        assert daily[label] == Fraction(px)
        assert abs(daily[label] - sum(checks)/4 - Fraction(diff)) < Fraction(1,10**20)
    avg = sum(daily[k] for k in dates) / item["calendar_days"]
    printed_cents = (avg*200+1)//2
    assert Fraction(printed_cents,100) == Fraction(item["issuer_display_price"])
    assert abs(avg - Fraction(item["calendar_mean_usd_per_ph_per_s_day"])) < Fraction(1,10**20)

for row in j["normalized_scopes"]:
    rate = Fraction(row["executed_unit_rate_usd_per_ph_per_s_day"])
    actual = [daily[data[0]]-rate for data in row["trail"]]
    assert all(Fraction(trail[2]) == p and Fraction(trail[4]) == -p
        for trail,p in zip(row["trail"],actual,strict=True))
    observed = sum(actual)
    assert observed == Fraction(row["buyer_chart_reconstructed_gross_normalized_usd"])
    assert -observed == Fraction(row["seller_chart_reconstructed_gross_normalized_usd"])
    low,hi = map(Fraction,row["gross_buyer_interval_from_fixing_rounding_only_usd"])
    assert low <= observed <= hi
    assert row["actual_credited_cashflow"] is None and row["actual_position_mark_drawdown"] is None
    assert row["actual_trade_size_ph_per_s"] is None and row["actual_collateral_margin_tax_or_fees"] is None

print("Independent check passed for 92 venue UTC 1D rows, their 368 constituent 6H chart bucket comparisons, and three per-unit payoff scopes.")
print("January auction prices and original single maturity payment description verified from fresh issuer article.")
print("Workbook still has one Pending row and zero scored results.")
