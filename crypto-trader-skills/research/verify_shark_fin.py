from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
import requests

root = Path(__file__).resolve().parent
base = "nonpine-round67-okx-shark-fin-6167-6168"
filename = root / (base + ".json")
report = json.loads(filename.read_bytes())
companion = json.loads((root / (base + "-workbook.json")).read_bytes())
assert companion["source_report"]["sha256"] == sha256(filename.read_bytes()).hexdigest()
assert companion["coverage"] == report["coverage"]

expected = {
    ("BTC", "Bullish"): (600, 1380, 40046027397),
    ("ETH", "Bullish"): (600, 1490, 40046027397),
    ("BTC", "Bearish"): (731, 1380, 40056097253),
    ("ETH", "Bearish"): (1449, 1500, 40111184256),
}
def fraction8(value):
    return Fraction(value, 100_000_000)

def nearest_integer(n):
    return (n * 2 + 1) // 2

sums = {6167: 0, 6168: 0}
observed = set()
for trade, row in zip(report["transactions"], companion["results"], strict=True):
    key = (trade["asset"], trade["direction"])
    assert key not in observed
    observed.add(key)
    shown, cap, settlement = expected[key]
    principal = 40_000_000_000
    profit = settlement - principal
    actual_annual_bips = Fraction(profit * 365 * 10_000, principal * 7)
    assert nearest_integer(actual_annual_bips) == shown
    assert Fraction(600) - Fraction(1, 1000) <= actual_annual_bips <= cap
    assert Fraction(trade["total_confirmed_settlement_usdt"]) == fraction8(settlement)
    assert Fraction(trade["gross_and_net_profit_usdt"]) == fraction8(profit)
    assert trade["product_id"] == f"{key[1]}-USDT-{key[0]}-231110-231117"
    assert Fraction(trade["offer_apr_ceiling_pct"]) * 100 == cap
    assert Fraction(trade["confirmed_apr_display_pct"]) * 100 == shown
    assert row["market"].endswith(f"{key[0]}/USDT")
    assert row["id"] == (6167 if key[1] == "Bullish" else 6168)
    assert row["trades"] == row["gross_wins"] == row["fee_wins"] == row["net_wins"] == 1
    assert Fraction(str(row["gross"])) == Fraction(str(row["after_fees"])) == Fraction(str(row["net"])) == fraction8(profit)
    assert row["net_dd_pct"] == row["net_dd"] == 0
    sums[row["id"]] += profit
assert observed == set(expected)
assert sums == {6167: 92_054_794, 6168: 167_281_509}
assert sum(sums.values()) == 259_336_303
assert report["portfolio_totals"]["pre_expiry_drawdown"] is None
assert report["portfolio_totals"]["estimated_win_probability"] is None

def get(url):
    res = requests.get(url, timeout=14)
    res.raise_for_status()
    return res

def refetch_image(item):
    listing, group, item_id, expected_stamp, expected_digest = item
    page = BeautifulSoup(get(listing).content, "html.parser")
    post = page.select_one(f'[data-post="enjoymyhobby/{group}"]')
    assert post.time["datetime"] == expected_stamp
    photo = next(tag for tag in post.select(".tgme_widget_message_photo_wrap") if urlsplit(tag["href"]).path.endswith(f"/{item_id}"))
    image_url = re.search(r"url\('([^']+)'\)", photo["style"]).group(1)
    payload = get(image_url).content
    assert sha256(payload).hexdigest() == expected_digest
    return f"Re-fetched original posted screen {item_id} with identical SHA256"

def check_index(item):
    path = root / f"index-{item['date']}-{item['index']}.json"
    payload = path.read_bytes()
    assert sha256(payload).hexdigest() == item["input_sha256"]
    original = json.loads(payload)["data"]
    refreshed = get(item["source"]).json()["data"]
    assert refreshed == original
    starts_at = f"{item['date']}T07:30:00+00:00"
    midnight = datetime.fromisoformat(starts_at)
    expected_times = [int(midnight.timestamp() * 1000) + minute * 60_000 for minute in range(31)]
    assert [int(row[0]) for row in refreshed[::-1]] == expected_times
    assert refreshed[0][1] == item["end_boundary_open"]
    latest_open = Fraction(refreshed[0][1])
    assert min(Fraction(r[3]) for r in refreshed[1:] + [[0, 0, 0, latest_open]]) == Fraction(item["absolute_index_observation_low"])
    assert max(Fraction(r[2]) for r in refreshed[1:] + [[0, 0, latest_open]]) == Fraction(item["absolute_index_observation_high"])
    return f"Re-fetched {item['date']} {item['index']} with identical complete 31-chart-row body"

with ThreadPoolExecutor(max_workers=6) as pool:
    checks = [
        pool.submit(refetch_image, ("https://t.me/s/enjoymyhobby?after=67725", 67732, 67732, "2023-11-09T12:07:52+00:00", report["sources"]["historical_offer"]["image_sha256"])),
        pool.submit(refetch_image, ("https://t.me/s/enjoymyhobby?after=68007", 68028, 68029, "2023-11-17T11:53:37+00:00", report["sources"]["historical_receipt"]["image_sha256"])),
        *[pool.submit(check_index, item) for item in report["index_market_context"]],
    ]
    for check in checks:
        result = check.result()
        print(result, flush=True)

print("Independent rational cashflow check verified 4 exact settlements, 2 directions, 1 maturity cohort. No pre-expiry DD inferred.")
