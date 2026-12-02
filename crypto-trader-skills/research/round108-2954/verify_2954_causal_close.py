from datetime import UTC, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parent
H = 3600000
D = 24 * H
W = 7 * D
TICK = 1

def stamp(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=UTC).timestamp() * 1000)

def time(value):
    return datetime.fromtimestamp(value / 1000, UTC).isoformat()

def price(value):
    return str(Decimal(value) / 10)

def digest(value):
    return sha256(value).hexdigest()

def candle(row):
    return {'open_utc': time(row[0]), 'ohlc': [price(item) for item in row[1:5]]}

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()

def agg(rows):
    return [rows[0][1], max(row[2] for row in rows), min(row[3] for row in rows), rows[-1][4]]

def pivot_trace(weeks):
    direction = 0
    for prev, cur in zip(weeks, weeks[1:]):
        turn_down = prev[4] >= prev[1] and cur[4] <= cur[1]
        turn_up = prev[4] <= prev[1] and cur[4] >= cur[1]
        # Preserve both independent operands and the first conditional's precedence.
        nxt = -1 if turn_down else 1 if turn_up else direction
        if turn_down and direction != -1:
            yield cur[0], 'high', max(prev[2], cur[2])
        elif turn_up and direction != 1:
            yield cur[0], 'low', min(prev[3], cur[3])
        direction = nxt

def audit(registry):
    record = json.loads(registry.read_bytes())
    assert digest((ROOT / 'pinned2954.md').read_bytes()) == record['source_archive_sha256']
    prereg_hash = digest((ROOT / 'preregistration.md').read_bytes())
    assert prereg_hash == '73fdfb22cae5eaa7aaa57bd0095db1ee1054ea5f095f6b66c3c45388ad26f55b'
    receipts = {e['label']: e for e in record['sources']}
    def feed(label):
        entry = receipts[label]
        obj = json.loads((ROOT / entry['file']).read_bytes())
        content = {key: obj[key] for key in ('detail', 'schema', 'data')}
        assert digest(canonical(content)) == entry['stable_detail_schema_data_sha256']
        return obj['data']

    start = stamp('2022-10-22T16:00:00')
    end = stamp('2023-04-13T16:00:00')
    deadline = stamp('2023-04-11T23:59:00')
    hours = {row[0]: row for row in feed('fmz-btc-1h')}
    first = min(hours)
    assert sorted(hours) == list(range(first, end + H, H))
    daily = [row for row in feed('fmz-btc-1d') if row[0] + D <= end]
    weekly = [row for row in feed('fmz-btc-1w') if row[0] >= first and row[0] + W <= end]
    assert all(datetime.fromtimestamp(row[0] / 1000, UTC).weekday() == 3 and row[0] % D == 0 for row in weekly)
    assert [row[0] for row in weekly] == list(range(weekly[0][0], weekly[-1][0] + W, W))
    for bars, period in ((daily, D), (weekly, W)):
        assert all(row[1:5] == agg([hours[t] for t in range(row[0], row[0] + period, H)]) for row in bars)
    cutoff_bar = next(row for row in daily if row[0] > deadline)
    scheduled_close = cutoff_bar[0] + D
    assert scheduled_close == end // D * D == stamp('2023-04-13T00:00:00')
    assert all(row[0] <= cutoff_bar[0] for row in daily)

    def trace(use_warmup):
        week_avail = {opening + W: (opening, side, value)
                      for opening, side, value in pivot_trace(weekly if use_warmup else [row for row in weekly if row[0] >= start])}
        state = {'dot': None, 'upper': None, 'lower': None}
        result = {'weekly': [], 'entry_candidate': None, 'opposite_zero_candidate': None}
        long_held = False
        for row in daily:
            if not use_warmup and row[0] < start:
                continue
            at = row[0]
            close = at + D
            pivot = week_avail.get(at)
            if pivot:
                opening, side, value = pivot
                prev = state['dot']
                if prev is not None and value > prev:
                    state['upper'] = value
                if prev is not None and value < prev:
                    state['lower'] = value
                state['dot'] = value
                result['weekly'].append({
                    'side': side, 'weekly_open_utc': time(opening), 'earliest_known_utc': time(at),
                    'first_gate_daily_open_utc': time(at), 'first_gate_daily_close_utc': time(close),
                    'price': price(value), 'upper': price(state['upper']) if state['upper'] is not None else None,
                    'lower': price(state['lower']) if state['lower'] is not None else None,
                    'premature_availability_if_open_time_merge_utc': time(opening),
                })
            if row[0] < start or close >= scheduled_close or state['upper'] is None or state['lower'] is None:
                continue
            upper, lower = state['upper'] + TICK, state['lower'] - TICK
            for tick in range(close, min(close + D, scheduled_close), H):
                cur = hours[tick]
                if not long_held and cur[2] > upper:
                    result['entry_candidate'] = {
                        'signal_daily_open_utc': time(at), 'active_at_utc': time(close),
                        'long_stop': price(upper), 'qty_argument': 'na',
                        'first_hour_with_strict_cross': candle(cur), 'fill_price': None, 'fill_qty': None,
                    }
                    long_held = True
                    # A zero stop in this same bar has no provable chronology relative to the long.
                    if cur[3] < lower:
                        result['simultaneous_hour_ambiguity'] = candle(cur)
                    continue
                if long_held and result['opposite_zero_candidate'] is None and cur[3] < lower:
                    result['opposite_zero_candidate'] = {
                        'active_at_utc': time(close), 'short_stop': price(lower), 'qty_argument': 0,
                        'first_hour_with_strict_cross': candle(cur), 'position_effect': None,
                    }
        return result

    warm, cold = trace(True), trace(False)
    fmz_funding = feed('fmz-btc-funding')
    funding_blob = (ROOT / 'binance-funding.json').read_bytes()
    funding = json.loads(funding_blob)
    official = {row['fundingTime']: row for row in funding}
    records = {row[0]: Decimal(row[1]) / 100000000 for row in fmz_funding}
    assert set(official) == set(records)
    exact_rate = sum(Decimal(row['fundingRate']) == records[at] for at, row in official.items())
    nearest = min(official, key=lambda at: abs(at - scheduled_close))
    output = {
        'id': 2954,
        'results': [],
        'metrics': [],
        'coverage': [[2954, 'Pending - native public-default close semantics and fill ledger unverified',
            'Closed-week inputs establish candidate causal levels. A date input override fixed by the publisher window enables a diagnostic long-only close. The original version-2 merge, zero-short handling, quantity and native ledger remain unresolved.']],
        'preregistration_sha256': prereg_hash,
        'checks': {'native_complete_daily_rows_reconciled_to_1h': len(daily), 'native_complete_weekly_rows_reconciled_to_1h': len(weekly),
                   'data_window_start_utc': time(start), 'data_window_end_exclusive_utc': time(end)},
        'default_date': '2100-12-31',
        'date_override': {'To Year': 2023, 'To Month': 4, 'To day': 11, 'timestamp_utc': time(deadline),
            'close_signal_bar': candle(cutoff_bar), 'next_bar_open': candle(hours[scheduled_close]),
            'close_call_at_utc': time(scheduled_close), 'observed_exit_fill': None},
        'confirmed_week_diagnostic_warm_history': warm,
        'confirmed_week_diagnostic_first_complete_publisher_week': cold,
        'funding': {'binance_response_sha256': digest(funding_blob), 'matching_timestamps': len(funding),
                    'exact_fmz_rate_matches': exact_rate, 'missing_official_settlement_mark_prices': sum(not row['markPrice'] for row in funding),
                    'nearest_cutoff_funding_event': official[nearest], 'offset_from_cutoff_ms': nearest - scheduled_close,
                    'settlement_position_verified': False},
        'limitations': [
            'Exact v2 request.security default cannot be established from the publisher or modern FMZ documentation. Confirmed merge is an explicit diagnostic assumption.',
            'Completed UTC days and weeks use the provider market data phase. This does not verify the original chart time, runtime settings or initial order state.',
            'The branch parameter Short=false submits an explicit zero short stop; its actual behavior determines whether and when the long closes.',
            'The source omits balance, fee, execution template and slippage settings. No actual opening quantity or fill sequence is inferred.',
            'The public historical Binance funding API returns rates and times but lacks settlement marks on the observed rows with empty markPrice. FMZ settlement price basis and first/last event ordering need a native receipt.',
        ],
        'sources': {
            'FMZ Pine manual': 'https://www.fmz.com/doc/9293',
            'TradingView legacy lookahead semantics': 'https://www.tradingview.com/pine-script-docs/v3/essential/context-switching-the-security-function/',
            'FMZ publication': 'https://www.fmz.com/strategy/430572',
            'FMZ native fees and configuration': 'https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving',
            'FMZ local engine language support': 'https://www.fmz.com/user-guide/backtesting-system/local-backtesting-engine',
            'FMZ authenticated Pine backtest path': 'https://www.fmz.com/user-guide/extended-api-interface/ai-integration',
            'Binance earlier regular-account fee schedule': 'https://www.binance.com/en/support/announcement/detail/360037673592',
            'Binance funding history': 'https://fapi.binance.com/fapi/v1/fundingRate?symbol=BTCUSDT&startTime=1666454400000&endTime=1681401600000&limit=1000',
        },
    }
    encoded = (json.dumps(output, indent=2) + '\n').encode()
    (ROOT / 'round108-2954-causal-close.json').write_bytes(encoded)
    print(digest(encoded), 'round108-2954-causal-close.json')
    for k, v in output.items():
        if k.startswith('confirmed_week'):
            print(k, 'pivots', len(v['weekly']), 'entry', v['entry_candidate'], 'zero', v['opposite_zero_candidate'])
        if k in ('date_override','checks','funding'):
            print(k, v)

if __name__ == '__main__':
    audit(Path(sys.argv[1]))
