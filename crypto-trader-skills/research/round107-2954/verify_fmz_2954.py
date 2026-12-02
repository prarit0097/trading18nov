from collections import Counter
from csv import reader
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
PRIOR = ROOT.parent.parent / 'round92' / 'zigzag2954' / 'public'
HOUR = 3_600_000
DAY = 24 * HOUR
WEEK = 7 * DAY

def epoch(s):
    return int(datetime.fromisoformat(s).replace(tzinfo=UTC).timestamp() * 1000)

def utc(t):
    return datetime.fromtimestamp(t / 1000, UTC).isoformat()

def digest(b):
    return sha256(b).hexdigest()

def sources():
    receipts = {}
    for path in (ROOT / 'feed-receipts.json', ROOT / 'targeted-receipts.json'):
        for item in json.loads(path.read_bytes()):
            if item.get('detail', {}).get('symbol') == 'BTC_USDT.swap' and item['label'] == 'fmz-btc-funding':
                continue
            receipts[item['label']] = item
    values = {}
    for label, item in receipts.items():
        raw = (ROOT / item['file']).read_bytes()
        assert digest(raw) == item['sha256']
        if item['status'] == 200:
            obj = json.loads(raw)
            payload = {k: obj[k] for k in ('detail', 'schema', 'data')}
            item['stable_detail_schema_data_sha256'] = digest(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode())
            values[label] = obj['data']
    return receipts, values

def archive_rows(pattern):
    receipts, rows = {}, {}
    for path in sorted(PRIOR.glob(pattern)):
        checksum = path.with_suffix('.zip.CHECKSUM').read_text(encoding='utf-8').split()[0]
        assert digest(path.read_bytes()) == checksum
        receipts[path.name] = checksum
        with ZipFile(path) as z:
            for row in reader(z.read(z.namelist()[0]).decode('ascii').splitlines()):
                if row[0].isdigit():
                    key = int(row[0])
                    assert key not in rows
                    rows[key] = row
    assert rows
    return rows, receipts

def terminal_result(rows):
    prices = [rows[0][1], max(r[2] for r in rows), min(r[3] for r in rows), rows[-1][4]]
    return [str(D(p) / 10) for p in prices] + [str(D(sum(r[5] for r in rows)) / 1000)]

def weekly_pivots(rows):
    direction = 0
    output = []
    for previous, now in zip(rows, rows[1:]):
        opening, high, low, closing = now[1:5]
        prev_open, prev_high, prev_low, prev_close = previous[1:5]
        if prev_close >= prev_open and closing <= opening:
            next_direction, price = -1, max(prev_high, high)
        elif prev_close <= prev_open and closing >= opening:
            next_direction, price = 1, min(prev_low, low)
        else:
            continue
        if direction != next_direction:
            output.append({'week_open_utc': utc(now[0]), 'known_at_utc': utc(now[0] + WEEK),
                           'type': 'high' if next_direction == -1 else 'low', 'usdt': str(D(price) / 10)})
        direction = next_direction
    return output

def publisher():
    path = ROOT / 'publisher.html'
    source = path.read_text(encoding='utf-8')
    start = re.search(r'\[\[(\\+")v_input_1', source)
    stop = source.index(']]', start.start()) + 2
    settings = json.loads(source[start.start():stop].replace(start[1], '"'))
    defaults = {row[1]: row[3] for row in settings}
    assert (defaults['Long'], defaults['Short'], defaults['Capital, %'], defaults['Timeframe for ZigZag']) == (True, False, 100, 'W')
    assert 'end: 2023-04-14 00:00:00' in source
    assert '/login?redirect=%2Fm%2Fcopy-strategy%2F430572' in source
    assert '/upload/asset/195b667574c43be95b7.png' in source
    return defaults, digest(path.read_bytes())

def main():
    receipts, values = sources()
    defaults, publisher_hash = publisher()
    bars, daily, weekly = (values['fmz-btc-' + x] for x in ('1h', '1d', '1w'))
    assert (len(bars), len(daily), len(weekly)) == (8345, 348, 51)
    assert [r[0] for r in bars] == list(range(bars[0][0], bars[-1][0] + HOUR, HOUR))
    assert [r[0] for r in weekly] == list(range(weekly[0][0], weekly[-1][0] + WEEK, WEEK))
    assert all(datetime.fromtimestamp(r[0] / 1000, UTC).weekday() == 3 and r[0] % DAY == 0 for r in weekly)
    assert weekly == values['fmz-btc-1w-fill']
    assert values['fmz-btc-1d-terminal-minus1sec'] == values['fmz-btc-1w-terminal-minus1sec'] == daily[-1:]
    window_start = epoch('2022-10-22T16:00:00')
    terminal_start = epoch('2023-04-13T00:00:00')
    end = epoch('2023-04-13T16:00:00')
    minutes = values['fmz-btc-1m-terminal']
    assert [r[0] for r in minutes] == list(range(terminal_start, end + 60_000, 60_000))
    assert len(values['fmz-btc-1h-utc8-window']) == 4153
    assert values['fmz-btc-1h-utc8-window'] == [r for r in bars if window_start <= r[0] <= end]
    terminal = {grain: terminal_result([r for r in seq if terminal_start <= r[0] < end])
                for grain, seq in [('hourly', bars), ('minute', minutes)]}
    assert terminal['hourly'] == ['29874.9', '30648.9', '29836.7', '30422.5', '320672.549']
    assert terminal['minute'][:4] == terminal['hourly'][:4]
    terminal['publisher'] = terminal['hourly'][:4] + ['320672.46']
    venue_trades, venue_trade_receipts = archive_rows('BTCUSDT-1h-*.zip')
    same = Counter()
    for bar in bars:
        direct = venue_trades[bar[0]]
        scaled = [int(D(v) * 10) for v in direct[1:5]] + [int(D(direct[5]) * 1000)]
        for column, (lhs, rhs) in zip(('open','high','low','close','volume'), zip(bar[1:6], scaled, strict=True), strict=True):
            same[column] += lhs == rhs
    native_funding = values['fmz-btc-funding']
    venue_funding, venue_funding_receipts = archive_rows('BTCUSDT-fundingRate-*.zip')
    normalized = {round(t / (8 * HOUR)) * (8 * HOUR): (t, r) for t, r in venue_funding.items()}
    funding_mismatches = []
    for row in native_funding:
        at = round(row[0] / (8 * HOUR)) * (8 * HOUR)
        venue_at, venue = normalized[at]
        funding = D(row[1]) / 100_000_000
        if funding != D(venue[2]):
            funding_mismatches.append({'utc': utc(at), 'binance': venue[2], 'fmz': str(funding)})
        assert abs(row[0] - venue_at) < 2000
    outcome = {
        'id': 2954, 'results': [], 'metrics': [],
        'coverage': [[2954, 'Pending - native FMZ weekly, hourly and funding feeds recovered',
            'Public FMZ BTC and ETH feeds supply hourly bars and UTC Thursday weeks. BTC terminal OHLC matches the publisher, with a 0.089 BTC hourly volume discrepancy. The public form defaults to Short=false while the historical chart shows short fills. Original weekly pivot availability, zero-quantity order treatment, saved overrides and sequenced fills remain unresolved.']],
        'publisher_url': 'https://www.fmz.com/strategy/430572',
        'publisher_html_sha256': publisher_hash, 'publisher_public_defaults': defaults,
        'source_archive_sha256': digest((PRIOR/'pinned2954.md').read_bytes()),
        'publisher_chart_sha256': digest((PRIOR/'chart2954.png').read_bytes()),
        'periods': {'utc8_window_first_hour': utc(window_start), 'exclusive_end': utc(end),
                    'warmup_first_hour': utc(bars[0][0]), 'utc8_window_hours': 4152,
                    'weekly_open_count': len(weekly), 'weekly_phase': 'Thursday 00:00 UTC',
                    'boundary': 'The API includes a row for the requested hourly end and returns full daily or weekly bars even when the end falls inside the final bin. Its first weekly row begins before the requested start and is partial.'},
        'terminal': {'open_utc': utc(terminal_start), 'causal_prefix_end_utc_exclusive': utc(end), 'ohlcv': terminal,
                     'volume_delta_btc': {grain: str(D(terminal[grain][4]) - D(terminal['publisher'][4])) for grain in ('hourly','minute')}},
        'binance_hourly_crosscheck': {'overlap': len(bars), 'equal_fields': same, 'verified_archive_sha256': venue_trade_receipts},
        'binance_funding_crosscheck': {'rows': len(native_funding), 'rate_mismatches': funding_mismatches,
                                      'verified_archive_sha256': venue_funding_receipts},
        'candidate_closed_week_pivots': weekly_pivots([r for r in weekly if r[0] >= bars[0][0] and r[0] + WEEK <= end]),
        'scope': 'Public native bars establish the market history and Thursday boundaries. Candidate pivots use the pinned formula on complete weeks and record when the final inputs become knowable. The saved runtime merge policy, strategy-specific fee model and order settings remain unavailable.',
        'sources': list(receipts.values()),
    }
    path = ROOT / 'fmz-native-round107-2954-publisher-feed.json'
    path.write_bytes((json.dumps(outcome, indent=2) + '\n').encode())
    print(path.name, digest(path.read_bytes()))
    print('terminal', outcome['terminal'])
    print('Binance hourly', len(bars), dict(same))
    print('Binance funding', len(native_funding), funding_mismatches[:5], 'mismatches', len(funding_mismatches))
    print('public defaults', defaults)

if __name__ == '__main__':
    main()
