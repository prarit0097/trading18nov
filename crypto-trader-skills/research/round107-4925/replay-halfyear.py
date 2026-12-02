"""Replay a registered July–November session with the venue's dated fee rates."""
from pathlib import Path
import sys

DAYS = tuple(f"2022-{month:02d}-01" for month in range(7, 12))

def checked_replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Prior adapter does not contain one expected match: {old!r}")
    return text.replace(old, new)

def main():
    day = sys.argv.pop(1)
    if day not in DAYS:
        raise ValueError(f"Outside the registered sessions: {day}")
    parent = Path(sys.argv.pop(1)).resolve()
    btc_rate = "0.001" if day == DAYS[0] else "0"
    source = parent.read_text(encoding="utf-8")
    changes = {
        'DATE = "2022-12-01"': f'DATE = "{day}"',
        '/quotes/2022/12/01/': '/quotes/' + day.replace('-', '/') + '/',
        'with_name("preregistration.md")': 'with_name("protocol.md")',
        '    exec(compile(parser_source,str(original),"exec"),module.__dict__)': '''    fees = {
        'fee = (amount if buying else value) * FEE': 'fee = (amount if buying else value) * FEE_BY_COIN[coin]',
        'fee_usdt=str(value * FEE))': 'fee_usdt=str(value * FEE_BY_COIN[coin]))',
    }
    for from_fee, to_fee in fees.items():
        if parser_source.count(from_fee) != 1:
            raise ValueError(f"Prior host fee hook changed: {from_fee!r}")
        parser_source = parser_source.replace(from_fee, to_fee)
    exec(compile(parser_source,str(original),"exec"),module.__dict__)''' + f'\n    module.FEE_BY_COIN = {{"BTC": D("{btc_rate}"), "ETH": D("0.001")}}',
        '        "published_argument_changes":ARGS,"initial_marked_wallet_usdt":SEED,': '        "published_argument_changes":ARGS,"initial_marked_wallet_usdt":SEED,\n        "modeled_fee_rates":module.FEE_BY_COIN,',
        'The only complete untested staged 2022 month-start pair was fixed by receipt metadata. Pinned strategy and the prior 0.25 percentage point replay settings carry forward.': 'The selected date is one of five fixed month starts. The source and prior 0.25 percentage-point replay settings carry forward.',
        'Matching June exchangeInfo and the five-minute PERCENT_PRICE guard are not proved here.': 'Exact session exchangeInfo and the historical five-minute PERCENT_PRICE guard are not proved here.',
        'The model charges spot trade fees in the asset received.': 'The model uses the date- and coin-specific spot fee schedule and charges fees in the asset received.',
    }
    for old, new in changes.items():
        source = checked_replace(source, old, new)
    exec(compile(source, str(parent), "exec"), {"__name__": "__main__", "__file__": __file__})

if __name__ == "__main__":
    main()
