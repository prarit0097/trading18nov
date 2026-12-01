from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
INPUTS = BASE / 'archive'
WINDOW = 900_000_000
MINUTE = 60_000_000
OUTPUT = BASE / 'market642.json'


def clock(value):
    return pd.Timestamp(value).value // 1000


def independently_join(day, symbol, time):
    frame = pd.read_csv(INPUTS / f'{day}-{symbol}-trades.csv.gz', usecols=['timestamp', 'local_timestamp', 'price'])
    # Cumulative maxima remove exchange-event timestamp regressions while preserving receive order.
    latest = frame.loc[frame.timestamp == frame.timestamp.cummax()].drop_duplicates('local_timestamp', keep='last')
    local = latest.local_timestamp.to_numpy()
    lookup = np.searchsorted(local, time, side='right') - 1
    lookup_valid = lookup >= 0
    lookup = np.maximum(lookup, 0)
    event = latest.timestamp.to_numpy()[lookup]
    age = np.maximum(time - local[lookup], time - event)
    return latest.price.to_numpy()[lookup], lookup_valid, age, frame.local_timestamp.unique()


def verify():
    reports = json.loads(OUTPUT.read_bytes())
    assert len(reports) == 10
    result = []
    for row in reports:
        day = row['start'][:10]
        b, e = clock(row['start']), clock(row['stop_exclusive'])
        px = pd.read_csv(INPUTS / f"{day}-{row['spot']}-trades.csv.gz", usecols=['local_timestamp'])
        fx = pd.read_csv(INPUTS / f"{day}-{row['futures']}-trades.csv.gz", usecols=['local_timestamp'])
        time = np.union1d(px.local_timestamp.values, fx.local_timestamp.values)
        time = time[(time >= b) & (time < e)]
        spot, svalid, sage, _ = independently_join(day, row['spot'], time)
        fut, fvalid, fage, _ = independently_join(day, row['futures'], time)
        candles = json.loads((INPUTS / f'{day}-cmc15m.json').read_bytes())['data']['quotes']
        by_open = {clock(c['timeOpen']): c['quote'] for c in candles}
        minute_ids = time // WINDOW
        low = np.array([by_open[k*WINDOW]['low'] for k in range(minute_ids.min(), minute_ids.max()+1)])[minute_ids - minute_ids.min()]
        high = np.array([by_open[k*WINDOW]['high'] for k in range(minute_ids.min(), minute_ids.max()+1)])[minute_ids - minute_ids.min()]
        prev = np.array([by_open[(k-1)*WINDOW]['close'] for k in range(minute_ids.min(), minute_ids.max()+1)])[minute_ids - minute_ids.min()]
        bound_lo = (fut - spot*high) / (spot*high)
        bound_hi = (fut - spot*low) / (spot*low)
        prior = np.abs(fut - spot*prev) / (spot*prev)
        strength = np.maximum(np.abs(bound_lo), np.abs(bound_hi))
        for window, p in row['profiles'].items():
            select = svalid & fvalid & (sage <= int(window[:-1])*1_000_000) & (fage <= int(window[:-1])*1_000_000)
            assert np.count_nonzero(select) == p['joint_fresh_receive_times']
            assert len(np.unique(time[select] // MINUTE)) == p['observed_1m_buckets']
            some = select & ((bound_lo < -.015) | (bound_hi > .015))
            all_in = select & ((bound_hi < -.015) | (bound_lo > .015))
            prior_gate = select & (prior > .015)
            close_opportunity = select & (bound_lo <= .001) & (bound_hi >= -.001)
            checks = {
                'possible_within_retrospective_bar': some,
                'guaranteed_within_retrospective_bar': all_in,
                'entry_at_previous_interval_close_assuming_availability': prior_gate,
                'close_possible_within_retrospective_bar': close_opportunity
            }
            for key, condition in checks.items():
                assert int(condition.sum()) == p[key], (day, row['spot'], window, key, condition.sum(), p[key])
            for key, condition in zip(('first_possible', 'first_guaranteed', 'first_previous_close'), (some, all_in, prior_gate)):
                assert (p[key] is None) == (not condition.any())
                if p[key]:
                    assert clock(p[key]['local_receive_utc']) == time[condition][0]
            assert abs(strength[select].max() - p['largest_possible_abs']['abs_basis']) < 1e-14
            max_row = time == clock(p['largest_possible_abs']['local_receive_utc'])
            assert max_row.sum() == 1 and select[max_row].item()
            assert abs(strength[max_row].item() - strength[select].max()) < 1e-14
            result.append({'date': day, 'future': row['futures'], 'staleness': window,
                           'observations': p['joint_fresh_receive_times'], 'possible_envelope_gates': p['possible_within_retrospective_bar']})
    result = {'verified_market_sha256': sha256(OUTPUT.read_bytes()).hexdigest(), 'independent_vector_checks': len(result), 'profiles': result}
    (BASE / 'independent642.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf8', newline='\n')
    print(f"{result['independent_vector_checks']} independent vector checks passed", result['verified_market_sha256'])


if __name__ == '__main__':
    verify()

