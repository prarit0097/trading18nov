from bisect import bisect_right
from csv import DictReader
from datetime import datetime, timezone
from decimal import Decimal
from gzip import open as gzopen
from hashlib import sha256
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
import json

ROOT = Path(__file__).resolve().parent
DAY = 1654041600000
MINUTES = (876, 878, 879)
BASIS = Decimal('83.46')
THRESHOLD = BASIS * Decimal('0.97')
QUOTE_SHA = '499571772babfa10e63b7cf979fa03f31bea2e02dbad547000f8933a304854fc'
ISSUER_SHA = '6827f6057e39ffda8761a1b00fe055960296a5eb9e72d10ae31b65159234b973'


def verified(path, expected, size=None):
    data = path.read_bytes()
    assert sha256(data).hexdigest() == expected
    assert size is None or len(data) == size
    return data


def stamp(receive):
    seconds, fraction = divmod(receive, 10_000_000)
    return datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S') + f'.{fraction:07d}Z'


def receive_clock(raw):
    assert raw[:11] == b'2022-06-01T' and raw[-1:] == b'Z'
    hour, minute, second = map(int, raw[11:19].split(b':'))
    return DAY * 10_000 + (hour * 3600 + minute * 60 + second) * 10_000_000 + int(raw[20:-1].ljust(7, b'0'))


def as_of(rows, target, native_receive, is_trade):
    candidates = [(at, body) for at, body in rows
                  if body['T'] <= target and (not native_receive or at <= target * 10_000)]
    if not candidates:
        return None
    at, body = max(candidates, key=lambda item: item[1]['t' if is_trade else 'u'])
    keys = ('p', 'q', 'T', 't') if is_trade else ('a', 'A', 'b', 'B', 'T', 'u')
    return dict(received=stamp(at), **{key: body[key] for key in keys})


issuer_path = ROOT.parents[1] / 'round116' / 'ghost-issuer' / 'KSMUSDT' / 'trades-file.body'
issuer_checksum = issuer_path.with_name('trades-checksum.body').read_text().split()[0]
assert issuer_checksum == ISSUER_SHA
verified(issuer_path, issuer_checksum, 3074784)
with ZipFile(issuer_path) as archive:
    with archive.open('KSMUSDT-aggTrades-2022-06-01.csv') as handle:
        issuer_rows = [(int(row['transact_time']), int(row['last_trade_id']), row['price'])
                       for row in DictReader(TextIOWrapper(handle, encoding='utf-8'), fieldnames=('aggregate_id','price','quantity','first_trade_id','last_trade_id','transact_time','buyer_maker'))
                       if DAY + 870 * 60_000 <= int(row['transact_time']) < DAY + 901 * 60_000]
issuer_rows.sort()
assert {((at - DAY) // 60_000) for at, _, price in issuer_rows if Decimal(price) <= THRESHOLD and at < DAY + 900 * 60_000} == set(MINUTES)
issuer_keys = [row[0] for row in issuer_rows]
receipts = json.loads(verified(ROOT / 'ksm-quote-manifest.json', QUOTE_SHA))
assert {receipt['offset_min'] for receipt in receipts} == {810, 825, 840, 876, 878, 879, 900}
observations = {}
raw_files = []
for receipt in receipts:
    file = ROOT / receipt['file']
    verified(file, receipt['compressed_sha256'], receipt['compressed_bytes'])
    minute = receipt['offset_min']
    if minute not in MINUTES:
        continue
    raw_files.append({key: receipt[key] for key in ('file','offset_min','compressed_bytes','compressed_sha256')})
    base = DAY + minute * 60_000
    previous = base * 10_000
    rows = {'trade': [], 'bookTicker': []}
    with gzopen(file, 'rb') as stream:
        for line in stream:
            clock, packet_bytes = line.rstrip(b'\n').split(b' ', 1)
            at = receive_clock(clock)
            packet = json.loads(packet_bytes)
            symbol, channel = packet['stream'].split('@', 1)
            body = packet['data']
            assert symbol == 'ksmusdt' and body['s'] == 'KSMUSDT' and body['e'] == channel
            assert previous <= at < (base + 60_000) * 10_000 and body['T'] * 10_000 <= at
            previous = at
            rows[channel].append((at, body))
    observations[minute] = rows


def threshold(trade):
    return None if trade is None else Decimal(trade['p']) <= THRESHOLD


polls = []
for minute in MINUTES:
    base = DAY + minute * 60_000
    sources = [m for m in (minute-1, minute) if m in observations]
    by_stream = {channel: [row for m in sources for row in observations[m][channel]] for channel in ('trade','bookTicker')}
    for second in range(0, 60, 3):
        target = base + second * 1000
        receive_trade = as_of(by_stream['trade'], target, True, True)
        venue_trade = as_of(by_stream['trade'], target, False, True)
        at, trade_number, price = issuer_rows[bisect_right(issuer_keys, target)-1]
        cut = {'poll_utc': stamp(target * 10_000), 'poll_ms': target,
               'receive_trade': receive_trade, 'venue_trade': venue_trade,
               'issuer_trade': {'T': at, 'last_trade_id': trade_number, 'p': price},
               'receive_threshold_hit': threshold(receive_trade), 'venue_threshold_hit': threshold(venue_trade),
               'issuer_threshold_hit': Decimal(price) <= THRESHOLD,
               'receive_BBO': as_of(by_stream['bookTicker'], target, True, False),
               'venue_BBO': as_of(by_stream['bookTicker'], target, False, False)}
        if cut['receive_threshold_hit'] or cut['venue_threshold_hit'] or cut['issuer_threshold_hit']:
            cut['BBO_at_route_offsets'] = {str(delay): {
                'receive': as_of(by_stream['bookTicker'], target+delay, True, False),
                'venue': as_of(by_stream['bookTicker'], target+delay, False, False)} for delay in (40, 80)}
        polls.append(cut)

first_hits = {f'{clock}_clock_first_hit': next((row['poll_utc'] for row in polls if row[f'{clock}_threshold_hit']), None)
              for clock in ('receive','venue','issuer')}
report = {'strategy_id': 4547, 'symbol': 'KSMUSDT',
          'conditional_short_entry': str(BASIS), 'conditional_profit_threshold': str(THRESHOLD),
          'poll_phase_utc': '2022-06-01T14:30:15.000Z+N*3000ms',
          'only_signed_print_candidate_minutes_after_phase_reset': MINUTES,
          'native_quote_manifest_sha256': QUOTE_SHA, 'issuer_aggressor_trade_archive_checksum_sha256': ISSUER_SHA,
          'first_crossing_observed_events': {str(minute): next(
              ({'receive_utc': stamp(at), 'T': body['T'], 'p': body['p'], 't': body['t']}
               for at,body in observations[minute]['trade'] if Decimal(body['p']) <= THRESHOLD), None)
              for minute in MINUTES},
          'raw_files': raw_files, 'first_hits': first_hits, 'native_and_signed_polls': polls, 'results': []}
encoded = (json.dumps(report, indent=2) + '\n').encode('utf-8')
(ROOT / 'ksm-conditional-stop-lattice.json').write_bytes(encoded)
print(sha256(encoded).hexdigest(), first_hits)
for row in polls:
    if row['receive_threshold_hit'] or row['venue_threshold_hit'] or row['issuer_threshold_hit']:
        print(row['poll_utc'], [r['p'] if r else None for r in (row['receive_trade'],row['venue_trade'],row['issuer_trade'])])