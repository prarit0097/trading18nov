from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'archive'
LIMIT = Decimal('0.015')


def clock(text):
    parsed = datetime.fromisoformat(text.replace('Z', '+00:00'))
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    diff = parsed - epoch
    return ((diff.days * 86400 + diff.seconds) * 1_000_000 + diff.microseconds)


def ticker_stream(venue):
    receipt = json.loads((ROOT/'targeted642.json').read_bytes())
    market = {}
    for minute in (1364, 1365, 1366):
        key = f'apr01-{venue}-{minute}'
        block = (DATA/(key + '.body')).read_bytes()
        assert sha256(block).hexdigest() == receipt[key]['sha256']
        assert receipt[key]['http_status'] == 200
        for raw in block.decode('utf8').splitlines():
            if not raw.strip():
                continue
            local, payload = raw.split(' ', 1)
            packet = json.loads(payload)
            if packet.get('table', '').endswith('/ticker'):
                for row in packet['data']:
                    sym = row['instrument_id']
                    q = {
                        'received_utc': local, 'event_utc': row['timestamp'], 'last': row['last'],
                        'bid': row['best_bid'], 'ask': row['best_ask'],
                        'bid_size': row['best_bid_size'], 'ask_size': row['best_ask_size']
                    }
                    assert Decimal(q['bid']) > 0 and Decimal(q['ask']) >= Decimal(q['bid'])
                    market.setdefault(sym, []).append(q)
    for key, q in market.items():
        assert all(x['received_utc'] < y['received_utc'] for x,y in zip(q,q[1:])), key
    return market


def selected(rows, at):
    legal = [r for r in rows if clock(r['received_utc']) <= at and clock(r['event_utc']) <= at]
    return legal[-1]


def economics(future, spot, ratio):
    return (future - spot * ratio) / (spot * ratio)


if __name__ == '__main__':
    cash, fut = ticker_stream('okex'), ticker_stream('okex-futures')
    cases = [o for o in json.loads((ROOT/'market642.json').read_bytes()) if o['legacy_cmc_retired_for_day']]
    out = []
    for case in cases:
        p = case['profiles']['3s']['first_guaranteed']
        at = clock(p['local_receive_utc'])
        spot, future = selected(cash[case['spot']], at), selected(fut[case['futures']], at)
        age = max(at - clock(spot['event_utc']), at - clock(future['event_utc']))
        low, high = Decimal(str(p['cmc_low'])), Decimal(str(p['cmc_high']))
        last_basis = [economics(Decimal(future['last']), Decimal(spot['last']), x) for x in (high, low)]
        crossed_basis = [economics(Decimal(future['bid']), Decimal(spot['ask']), x) for x in (high, low)]
        unconverted = economics(Decimal(future['bid']), Decimal(spot['ask']), Decimal(1))
        assert age <= 5_000_000 and unconverted < LIMIT < min(last_basis)
        out.append({
            'spot_symbol': case['spot'], 'future_symbol': case['futures'], 'sample_utc': p['local_receive_utc'],
            'ticker_max_event_age_us': age, 'observed_spot_ticker': spot, 'observed_future_ticker': future,
            'retrospective_provider_fx_range': [str(low), str(high)],
            'fee_excluded_last_basis_fraction_bounds': list(map(str, last_basis)),
            'fee_excluded_taking_best_quotes_fraction_bounds': list(map(str, crossed_basis)),
            'fee_excluded_taking_best_quotes_fraction_at_fx_one': str(unconverted)
        })
    print(json.dumps(out, indent=2))
    (ROOT/'bbo642.json').write_text(json.dumps(out, indent=2)+'\n', encoding='utf8', newline='\n')

