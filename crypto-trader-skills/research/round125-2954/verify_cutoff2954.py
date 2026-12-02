import csv
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal as D, ROUND_DOWN
from hashlib import file_digest, sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile


here = Path(__file__).resolve().parent
root = here.parents[1]
tick = D('0.10')
daily = {}
source = root / 'round92/zigzag2954/public/pinned2954.md'
source_code = source.read_text(encoding='utf-8')
for expression in ('default_qty_type = strategy.percent_of_equity, default_qty_value = 100, pyramiding = 0',
                   'lot = strategy.position_size != strategy.position_size[1] ? strategy.equity / close * capital / 100 : lot[1]',
                   'needshort == false ? 0 : lot, stop = dnlevel - syminfo.mintick',
                   'if time > timestamp(toyear, tomonth, today, 23, 59)\n    strategy.close_all()'):
    assert expression in source_code
assert all(source_code.count(name) == 1 for name in ('fromyear', 'frommonth', 'fromday'))
assert all(flag not in source_code for flag in ('process_orders_on_close', 'calc_on_every_tick', 'calc_on_order_fills', 'margin_long', 'initial_capital'))


def file_sha(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def verified(path):
    digest = file_sha(path)
    assert digest == path.with_suffix('.zip.CHECKSUM').read_text().split()[0]
    return digest


def records(path):
    with ZipFile(path) as archive, archive.open(archive.namelist()[0]) as f:
        yield from csv.reader(io.TextIOWrapper(f, encoding='ascii'))


archives = {}
for year in range(2020, 2024):
    for month in range(1, 12 if year == 2023 else 13):
        path = root / 'round122/zigzag2954' / f'BTCUSDT-1d-{year}-{month:02}.zip'
        archives[path.name] = verified(path)
        for row in records(path):
            if row[0].isdigit():
                day = datetime.fromtimestamp(int(row[0]) // 1000, UTC).date()
                assert day not in daily
                daily[day] = tuple(map(D, row[1:5]))
assert all((b - a).days == 1 for a, b in zip(daily, list(daily)[1:]))


def shelf(weekday, lag):
    week = []
    for day in daily:
        if day.weekday() == weekday and day + timedelta(days=6) in daily:
            bar = [daily[day + timedelta(days=i)] for i in range(7)]
            week.append((day, bar[0][0], max(x[1] for x in bar), min(x[2] for x in bar), bar[-1][3]))
    pivots = {}
    direction = 0
    last = top = bottom = None
    for a, b in zip(week, week[1:]):
        if a[4] >= a[1] and b[4] <= b[1]:
            flip, point = -1, max(a[2], b[2])
        elif a[4] <= a[1] and b[4] >= b[1]:
            flip, point = 1, min(a[3], b[3])
        else:
            continue
        if flip != direction:
            if last is not None and point > last:
                top = point
            if last is not None and point < last:
                bottom = point
            last = point
        direction = flip
        pivots[b[0] + timedelta(days=lag)] = top, bottom
    today = (None, None)
    by_day = {}
    for day in daily:
        today = pivots.get(day, today)
        by_day[day] = today
    return by_day


def first_print(path, threshold):
    digest = verified(path)
    prior = (-1, -1)
    for n, row in enumerate(records(path)):
        if row[0].isdigit():
            key = int(row[5]), int(row[0])
            assert key > prior
            prior = key
            if D(row[1]) >= threshold:
                return dict(price=row[1], time_ms=key[0], aggregate_id=key[1], earlier_rows=n-1, sha256=digest)
    raise AssertionError('No qualifying aggregate trade found')


def midnight_quote(path, close_ms):
    digest = verified(path)
    latest = None
    for row in records(path):
        if row[0].isdigit():
            id_, bp, bq, ap, aq, transaction, event = row
            if int(transaction) <= close_ms + 40 and int(event) <= close_ms + 40:
                if latest is None or int(id_) > int(latest['id']):
                    latest = dict(id=id_, bid=bp, bid_btc=bq, ask=ap, ask_btc=aq, transaction_ms=int(transaction), event_ms=int(event))
            if latest and int(event) > close_ms + 1000:
                break
    assert latest is not None and D(latest['bid']) < D(latest['ask'])
    return dict(**latest, sha256=digest, modeled_arrival_ms=close_ms + 40)


variants = {(weekday, lag): shelf(weekday, lag) for weekday in (0, 3) for lag in (8, 1)}
cases = []
for entry, configured, threshold, path in (
    (date(2023, 6, 21), date(2023, 6, 29), D('28442.10'), root/'round123/zigzag2954/BTCUSDT-bookTicker-2023-07-01.zip'),
    (date(2023, 10, 1), date(2023, 10, 30), D('27480.10'), root/'round122/zigzag2954/BTCUSDT-bookTicker-2023-11-01.zip'),
):
    cutoff = datetime.combine(configured, time(23, 59), UTC)
    close_signal = next(day for day in daily if datetime.combine(day, time(), UTC) > cutoff)
    next_bar = datetime.combine(close_signal + timedelta(days=1), time(), UTC)
    assert daily[entry][0] < threshold <= daily[entry][1]
    clocks = {}
    for (weekday, lag), levels in variants.items():
        entry_stop = levels[entry][0] + tick
        previous_entry_stop = levels[entry-timedelta(days=1)][0] + tick
        distances = {}
        for day in daily:
            if entry <= day <= close_signal:
                latest_stop = levels[day][1]-tick
                prior_stop = levels[day-timedelta(days=1)][1]-tick
                distances[day.isoformat()] = daily[day][2] - max(latest_stop, prior_stop)
        assert min(distances.values()) > 0
        clocks[f'{date(2023,5,1+weekday).strftime("%A")} {"closed" if lag == 8 else "legacy"}'] = dict(same_day_buy_stop=entry_stop, previous_evaluation_buy_stop=previous_entry_stop, min_distance_to_any_active_sell_stop=min(distances.values()), closest_day=min(distances, key=distances.get))
    assert clocks['Thursday closed']['same_day_buy_stop'] == threshold == clocks['Thursday closed']['previous_evaluation_buy_stop']
    assert clocks['Thursday legacy']['same_day_buy_stop'] == threshold == clocks['Thursday legacy']['previous_evaluation_buy_stop']
    quote = midnight_quote(path, int(next_bar.timestamp() * 1000))
    reference_qty = (D('50000')/threshold).quantize(D('.001'), rounding=ROUND_DOWN)
    assert D(quote['bid_btc']) >= reference_qty
    trade_file = root/'round94/macd5211/public/BTCUSDT-aggTrades-2023-10-01.zip'
    cases.append(dict(entry_day=entry, daily_entry_ohlc=daily[entry], source_to_timestamp=cutoff,
                      bar_first_true=close_signal, evaluated_at=next_bar,
                      next_open_market_arrival_reference=next_bar, buy_threshold=threshold,
                      weekly_variants=clocks, entry_aggregate_print=first_print(trade_file, threshold) if entry.month == 10 else None,
                      modeled_close_quote_40ms=quote, reference_default_size_at_stop_price=reference_qty))

report = {
    'strategy_id': 2954,
    'coverage': [[2954, 'Conditional source date-close branch verified', 'The published close_all branch can generate an order at the June 30 and October 31 daily close under the declared UTC/default historical Pine model. Each Thursday clock agrees on the entry trigger and no earlier inclusive adverse stop. Cached candidate close bid sizes exceed the default-size benchmark. June entry tick and actual FMZ host ledger remain unverified.']],
    'results': [],
    'pinned_source_sha256': file_sha(source),
    'author_settings_scope': 'Long true, Short false, pyramiding 0 and 100% percent_of_equity default originate in source. Flat lot remains na until position_size changes; From inputs are unused. Begin replay flat with passive indicator warmup and prior daily evaluation seeding the active buy stop. UTC chart/feed evaluation and each To Date are explicit replay settings. The source provides neither 50,000 USDT nor margin/leverage, and the historical template 10x evidence is separate. Closing order clock uses historical Pine default. This is conditional on FMZ supporting equivalent semantics. Entries remain called after cutoff and a flat state at the first close is not a promise of no future orders.',
    'sizing_scope': 'Reference size is floor of assumed 50,000 USDT divided by the trigger price at 0.001 BTC. Final venue quantity needs the actual supported sizing/fill-price model, fees and margin configuration. Both date exits fall at a funding boundary; model booking order and exact settlement mark independently.',
    'cases': cases,
    'daily_archive_sha256': archives,
    'sources': {'publisher': 'https://www.fmz.com/strategy/430572', 'fmz_close_all': 'https://www.fmz.com/doc/9293', 'pine_historical_strategy': 'https://www.tradingview.com/pine-script-docs/v4/essential/strategies/', 'pine_exchange_calendar': 'https://www.tradingview.com/pine-script-docs/concepts/time/'},
}
payload = (json.dumps(report, default=str, indent=2, ensure_ascii=False) + '\n').encode()
(here/'round125-2954-source-cutoff-review.json').write_bytes(payload)
print(sha256(payload).hexdigest(), json.dumps(cases, default=str))
