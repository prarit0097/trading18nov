from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json
import time

import requests

root = Path(__file__).resolve().parent
base = "nonpine-round68-okx-fixed-coupon-6165-6166"
source = root / (base + ".json")
report = json.loads(source.read_bytes())
companion = json.loads((root / (base + "-workbook.json")).read_bytes())
assert report["results"] == companion["results"] == []
assert companion["source_report"]["sha256"] == sha256(source.read_bytes()).hexdigest()
assert [row[0] for row in companion["coverage"]] == [6165, 6166]
assert all(row[1].startswith("Pending") for row in companion["coverage"])

def request(uri):
    response = requests.get(uri, timeout=12)
    response.raise_for_status()
    return response

def refresh_window(item):
    response = request(item["source"])
    day = item["utc_date"]
    old = (root / "archive" / f"btc-usdt-{day}.json").read_bytes()
    assert sha256(old).hexdigest() == item["response_sha256"]
    new_payload = response.json()
    assert new_payload == json.loads(old)
    bar_list = new_payload["data"]
    boundary = int(datetime.fromisoformat(f"{day}T08:00:00+00:00").timestamp() * 1_000)
    assert [int(v[0]) for v in bar_list] == [boundary - 60_000 * i for i in range(31)]
    assert all(v[5] == "1" for v in bar_list)
    lo = min(F(bar_list[0][1]), min(F(x[3]) for x in bar_list[1:]))
    hi = max(F(bar_list[0][1]), max(F(x[2]) for x in bar_list[1:]))
    assert (lo, hi) == tuple(map(F, item["range"]))
    return day, lo, hi

def image_bytes(key, expected_time):
    obs = report["sources"][key]
    response = request(obs["url"])
    assert sha256(response.content).hexdigest() == obs["sha256"]
    assert response.headers["Last-Modified"] == expected_time

items = report["index_context"]
live = {}
with ThreadPoolExecutor(5) as pool:
    for offset in range(0, len(items), 5):
        for day, low, high in pool.map(refresh_window, items[offset:offset + 5]):
            live[day] = low, high
        time.sleep(1)
    jobs = [
        pool.submit(image_bytes, "campaign_fcn_illustration_official_asset", "Mon, 18 May 2026 08:27:00 GMT"),
        pool.submit(image_bytes, "campaign_comparison_assumptions_asset", "Tue, 12 May 2026 03:37:57 GMT"),
    ]
    for task in jobs:
        task.result()

first, final = date(2026, 5, 19), date(2026, 6, 16)
assert list(live) == [str(first + timedelta(days=i)) for i in range(29)]
assert live[str(final)] == (F("66304.1"), F("66427.9"))
days = [str(first + timedelta(days=i)) for i in (7, 14, 21, 28)]
assert all(live[x][1] < F(99000) for x in days)
assert all(live[x][1] < live[str(first)][0] * F(110, 100) for x in days)
issues = report["illustrative_payoff_only"]
k = issues["6165"]
assert next(day for day, (lo, hi) in live.items() if lo <= F(63000)) == k["absolute_published_barriers"]["first_possible_observation_date"]
assert next(day for day, (lo, hi) in live.items() if hi <= F(63000)) == k["absolute_published_barriers"]["first_certain_observation_date"]
assert min(lo for lo, hi in live.values()) > live[str(first)][1] * F(70,100)
assert k["normalized_to_observed_reference_bounds"]["terminal_settlement_currency"] == "USDT"
p = F(100000)
coupon = p * F(1,10) * F(28,365)
terminal_lower, terminal_upper = live[str(final)]
target_range = {
    "absolute_campaign_specification": (p * terminal_lower / F(85500) + coupon - p, p * terminal_upper / F(85500) + coupon - p),
    "normalized_campaign_ratio_sensitivity": (p * terminal_lower / (live[str(first)][1] * F(95,100)) + coupon - p, p * terminal_upper / (live[str(first)][0] * F(95,100)) + coupon - p),
}
for name, interval in target_range.items():
    stored = issues["6166"][name]
    assert all(abs(x - F(y)) < F(1, 10**20) for x, y in zip(interval, stored["gross_usdt_marked_terminal_profit_interval"], strict=True))
    assert abs(coupon - F(stored["usdt_coupons"])) < F(1, 10**20)
    assert stored["fee_and_net_result"] is None
daily = (root / "daily-BTC-USDT.json").read_bytes()
daily_report = report["diagnostic_scope"]["global_daily_index_from_2026_05_19_through_2026_11_29"]
assert sha256(daily).hexdigest() == daily_report["source_response_sha256"]
prices = json.loads(daily)["data"]
day_list = [str(first + timedelta(days=i)) for i in range(195)]
assert [datetime.fromtimestamp(int(v[0]) / 1000, tz=__import__('datetime').timezone.utc).date().isoformat() for v in prices[::-1]] == day_list
assert max(F(v[2]) for v in prices) == F(daily_report["highest_BTC_USDT_index_high"]) < F(90000)
print("Re-fetched and matched both original issuer assets and all 29 official 31-row BTC/USDT observation windows.")
print("Independently confirmed the complete 195-day index coverage and all payoff bounds with rational arithmetic.")
print("Workbook has two Pending rows and no scored settlements, fees, win rate or drawdown.")
