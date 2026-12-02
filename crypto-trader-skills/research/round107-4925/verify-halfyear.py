"""Reuse the independent spring audit with the fixed July–November dates and dated fees."""
from pathlib import Path
import sys

script = Path(sys.argv.pop(1)).resolve()
original = script.read_text(encoding="utf-8")
changes = {
    'DAYS = ("2022-03-01", "2022-04-01", "2022-05-01")': 'DAYS = tuple(f"2022-{month:02d}-01" for month in range(7, 12))',
    '    orders = run["original_order_calls"]': '''    rates = {"ETH": D("0.001"), "BTC": D("0.001") if day < "2022-07-08" else D(0)}
    assert {coin: D(rate) for coin, rate in report["modeled_fee_rates"].items()} == rates
    orders = run["original_order_calls"]''',
    '        gross_value = amount * price': '        gross_value = amount * price\n        fee_rate = rates[coin]',
    'fee = FEE * (amount if buy else gross_value)': 'fee = fee_rate * (amount if buy else gross_value)',
    'D(event["fee_usdt"]) == gross_value * FEE': 'D(event["fee_usdt"]) == gross_value * fee_rate',
    'total_fees += gross_value * FEE': 'total_fees += gross_value * fee_rate',
    'allocation = gross_value * FEE / units': 'allocation = gross_value * fee_rate / units',
    '"Offline top-of-book replay under the prior static-filter and spot fee assumptions."': '"Offline top-of-book replay under the prior static filters and Binance\'s dated BTCUSDT promotion. ETHUSDT uses 10 bp."',
}
for old, new in changes.items():
    if original.count(old) != 1:
        raise ValueError(f"Expected one verifier hook: {old!r}")
    original = original.replace(old, new)
exec(compile(original, str(script), "exec"), {"__name__": "__main__", "__file__": str(script)})
