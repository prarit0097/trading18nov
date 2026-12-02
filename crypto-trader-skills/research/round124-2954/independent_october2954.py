import csv
from datetime import UTC, date, datetime, timedelta
from hashlib import file_digest, sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile


here = Path(__file__).resolve().parent
daily_dir = here.parents[1] / 'round122' / 'zigzag2954'
start, exit_day = date(2025, 10, 1), date(2025, 10, 10)
buy, sell = 11787530, 10856590
tick = 10


def cents(value):
    whole, _, fraction = value.partition('.')
    assert not fraction[2:].strip('0')
    return int(whole) * 100 + int((fraction + '00')[:2])


def rows(path):
    with path.open('rb') as handle:
        digest = file_digest(handle, 'sha256').hexdigest()
    assert digest == path.with_suffix('.zip.CHECKSUM').read_text().split()[0]
    with ZipFile(path) as archive, archive.open(archive.namelist()[0]) as member:
        for row in csv.reader(io.TextIOWrapper(member, encoding='ascii')):
            if row[0].isdigit():
                yield row


daily = {}
for year in range(2020, 2026):
    for month in range(1, 11 if year == 2025 else 13):
        for row in rows(daily_dir / f'BTCUSDT-1d-{year}-{month:02}.zip'):
            day = datetime.fromtimestamp(int(row[0]) // 1000, UTC).date()
            daily[day] = tuple(map(cents, row[1:5]))
assert all((b-a).days == 1 for a, b in zip(daily, list(daily)[1:]))


def weekly_levels(weekday, lag):
    weekly = []
    for day in daily:
        if day.weekday() != weekday or day + timedelta(days=6) not in daily:
            continue
        week = [daily[day + timedelta(days=i)] for i in range(7)]
        weekly.append((day, week[0][0], max(row[1] for row in week), min(row[2] for row in week), week[-1][3]))
    previous_pivot = top = bottom = None
    last_flip = 0
    clock = []
    for before, after in zip(weekly, weekly[1:]):
        if before[4] >= before[1] and after[4] <= after[1]:
            side, extreme = -1, max(before[2], after[2])
        elif before[4] <= before[1] and after[4] >= after[1]:
            side, extreme = 1, min(before[3], after[3])
        else:
            continue
        if last_flip != side:
            if previous_pivot is not None and extreme > previous_pivot:
                top = extreme
            if previous_pivot is not None and extreme < previous_pivot:
                bottom = extreme
            previous_pivot = extreme
        last_flip = side
        clock.append((after[0] + timedelta(days=lag), top, bottom))
    return {day: next((point[1:] for point in reversed(clock) if point[0] <= day))
            for day in daily if start <= day <= exit_day}


screen = {}
for weekday, name in ((0, 'Monday'), (3, 'Thursday')):
    for lag, mode in ((8, 'closed'), (1, 'legacy')):
        levels = weekly_levels(weekday, lag)
        assert levels[start][0] + tick == buy
        assert levels[exit_day][1] - tick == sell
        gaps = {day.isoformat(): daily[day][2] - (stop - tick) for day, (_, stop) in levels.items() if day < exit_day}
        assert min(gaps.values()) > 0
        screen[f'{name} {mode}'] = {'entry_threshold': buy / 100, 'exit_threshold': sell / 100,
                                   'earlier_daily_minimum_minus_stop': {day: gap/100 for day, gap in gaps.items()}}


def first_trade(day, threshold, entry):
    previous = (-1, -1)
    for i, row in enumerate(rows(here / f'BTCUSDT-aggTrades-{day}.zip')):
        ident, price, _, _, _, ms, _ = row
        key = int(ms), int(ident)
        assert previous < key
        previous = key
        if (cents(price) >= threshold if entry else cents(price) <= threshold):
            return {'trade_ms': key[0], 'trade_id': key[1], 'actual_price': price, 'earlier_rows_checked': i}
    raise AssertionError('Expected qualifying trade missing')


report = {'strategy_id': 2954, 'weekly_variants': screen,
          'first_entry_trade': first_trade(start, buy, True),
          'first_exit_trade': first_trade(exit_day, sell, False),
          'scope': 'Weekly clocks independently rebuilt from verified cached Binance daily candles. Before exit day, daily low strictly exceeds that clock’s inclusive stop even before the entry, bounding all prints. Exact first qualifying aggregate prints are confirmed on entry and exit UTC days. These establish trigger chronology, with executable depth and strategy fills outside scope.'}
encoded = (json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode()
out = here / 'round124-2954-october-independent-review.json'
out.write_bytes(encoded)
print(sha256(encoded).hexdigest(), json.dumps(report))
