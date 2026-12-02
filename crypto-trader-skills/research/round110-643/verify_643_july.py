from bisect import bisect_right
from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path

root = Path(__file__).resolve().parent
day = datetime(2020, 7, 1, tzinfo=timezone.utc)
start = int(day.timestamp()) * 1_000_000
hour = 3_600_000_000
end = start + 24 * hour
quotes_end = start + 5 * 60 * 1_000_000
expiries = {'this_week':'200703', 'next_week':'200710', 'quarter':'200925'}
assets = ('BTC','ETH','BSV')
receipts = json.loads((root/'receipts-643-july.json').read_text(encoding='utf-8'))
assert len(receipts) == 19
def utc(us):
    return (day + timedelta(microseconds=us - start)).isoformat()

content = {}
for item in receipts:
    kind, symbol = item['kind'], item['symbol']
    path = root/(f'{symbol}-{kind}.csv' if kind == 'quotes' else f'{symbol}-{kind}.bin')
    payload = path.read_bytes()
    assert item['status'] == 200 and sha256(payload).hexdigest() == item['sha256'], (kind, symbol)
    content[kind, symbol] = payload

catalog = json.loads(content['catalog', 'catalog'])
catalogued = {x['id']:x for x in catalog['datasets']['symbols']}
report = {'strategy_id':643, 'day_utc': '2020-07-01', 'markets':{}}
series = defaultdict(dict)
for asset in assets:
    for role, expiry in expiries.items():
        symbol = f'{asset}-USD-{expiry}'
        listed = catalogued[symbol]
        assert listed['type'] == 'future' and {'trades','quotes'} <= set(listed['dataTypes'])
        assert datetime.fromisoformat(listed['availableSince']) <= day < datetime.fromisoformat(listed['availableTo'])
        occupied, n_trades = set(), 0
        last_received = 0
        with gzip.open(io.BytesIO(content['trades',symbol]), mode='rt', encoding='utf-8') as stream:
            for row in csv.DictReader(stream):
                assert row['exchange'] == 'okex-futures' and row['symbol'] == symbol
                exchange_us, receive = int(row['timestamp']), int(row['local_timestamp'])
                assert receive >= last_received, symbol
                if n_trades == 0:
                    first_trade = receive
                last_received = receive
                n_trades += 1
                if start <= exchange_us < end and start <= receive < end:
                    occupied.add((exchange_us-start)//hour)
        quote_records = []
        previous = 0
        for row in csv.DictReader(io.StringIO(content['quotes',symbol].decode('utf-8'))):
            assert row['exchange'] == 'okex-futures' and row['symbol'] == symbol
            exchange_us, receive = int(row['timestamp']), int(row['local_timestamp'])
            assert start <= receive < quotes_end and receive >= previous, symbol
            previous = receive
            if all(row[k] for k in ('ask_amount','ask_price','bid_price','bid_amount')):
                bid, ask = Decimal(row['bid_price']), Decimal(row['ask_price'])
                if bid > 0 and ask >= bid and Decimal(row['ask_amount']) > 0 and Decimal(row['bid_amount']) > 0:
                    quote_records.append((max(exchange_us, receive), receive, exchange_us, row['bid_price'], row['bid_amount'], row['ask_price'], row['ask_amount']))
        assert occupied == set(range(24)) and quote_records, symbol
        quote_records.sort()
        series[asset][role] = ([row[0] for row in quote_records], quote_records)
        report['markets'][symbol] = {
            'role':role,
            'archive_available_from':listed['availableSince'],
            'archive_available_until':listed['availableTo'],
            'trade_rows':n_trades,
            'trade_first_receive_utc':utc(first_trade),
            'trade_last_receive_utc':utc(last_received),
            'occupied_trade_hours':len(occupied),
            'usable_quotes_first_five_minutes':len(quote_records),
            'quote_first_usable_utc':utc(quote_records[0][0]),
            'quote_last_usable_utc':utc(quote_records[-1][0]),
        }

polls = range(start, quotes_end, 3_000_000)
report['simultaneous_role_checks']={}
all_assets = None
for asset in assets:
    observations = {}
    max_age_ms = 0
    for clock in polls:
        latest = {}
        for role, (times, quotes) in series[asset].items():
            where = bisect_right(times,clock)-1
            if where >= 0:
                _, receive, exchange_us, bid, bid_amount, ask, ask_amount = quotes[where]
                assert receive <= clock and exchange_us <= clock
                latest[role]={'exchange_utc':utc(exchange_us),'received_utc':utc(receive),
                    'quote_age_since_receipt_ms':(clock-receive)/1000,
                    'bid':[bid,bid_amount],'ask':[ask,ask_amount]}
        if len(latest) == 3:
            max_age_ms = max(max_age_ms, max(entry['quote_age_since_receipt_ms'] for entry in latest.values()))
            observations[clock] = latest
    assert observations, asset
    common = set(observations)
    all_assets = common if all_assets is None else common & all_assets
    first = min(common)
    report['simultaneous_role_checks'][asset]={'available_3_second_polls':len(observations),
        'first_poll_utc':utc(first),'last_poll_utc':utc(max(common)),
        'max_age_since_receipt_ms':max_age_ms,'first_poll_quotes':observations[first]}
assert all_assets
report.update(all_nine_roles_poll_count=len(all_assets), all_nine_roles_first_common_utc=utc(min(all_assets)),
    warmup='Each of nine dated contracts has 24 public UTC trade hours for the block. The strategy requires at least 51 hourly bars per leg. At least 27 additional hourly bars per leg and the original Botvstools helper remain unresolved.',
    role_basis='Expiry labels track Friday current and next week, and last Friday of the current calendar quarter. Catalogued availability and actual exchange/receive timestamps bind the date-specific native instrument IDs.',
    receipts=receipts, results=[])
(root/'round110-643-july-market.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print({k:v['trade_rows'] for k,v in report['markets'].items()})
print({k:(v['available_3_second_polls'],v['first_poll_utc'],v['max_age_since_receipt_ms']) for k,v in report['simultaneous_role_checks'].items()})
print('all nine',len(all_assets),utc(min(all_assets)))
