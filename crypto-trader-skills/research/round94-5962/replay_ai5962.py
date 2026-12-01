from argparse import ArgumentParser
import asyncio
from collections import Counter
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pandas as pd

base = Path(__file__).resolve().parent
old_path = base.parents[1] / 'round72/ai5962'
sys.path.insert(0, str(old_path))
import verify_ai5962 as prior
sys.path.pop(0)

TRAIN = tuple(prior.TRAIN_DAYS)
SESSIONS = {
    '2025-03-04': '2025-03-03',
    '2025-03-06': '2025-03-05',
    '2025-03-07': '2025-03-06',
}
TEST_EVERY_S = 900
MONOTONE_PAD = 1e-12  # More than the worst 500-term IEEE 754 arithmetic uncertainty.


def archive(day):
    path = base / f'BTCUSDT-1s-{day}.zip'
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.with_suffix('.zip.CHECKSUM').read_text().split() == [digest, path.name]
    with ZipFile(path) as z:
        with z.open(z.namelist()[0]) as member:
            frame = pd.read_csv(member, names=prior.COLS)
    start_us = int(pd.Timestamp(day, tz='UTC').timestamp()) * 1_000_000
    assert np.array_equal(frame.timestamp.to_numpy(), np.arange(start_us, start_us + 86_400_000_000, 1_000_000))
    assert np.array_equal(frame.close_time_us.to_numpy(), frame.timestamp.to_numpy() + 999_999)
    assert len(frame) == 86_400
    frame.timestamp /= 1_000_000
    return frame.drop(columns=['close_time_us', 'ignore']).astype(float), digest


def rebuild(train=None, train_metadata=None):
    same_as_prior = train is None
    if same_as_prior:
        train = pd.concat([prior.load_day(day)[0] for day in TRAIN], ignore_index=True)
    features = {'df_with_tbm': prior.label(train), 'warnings': __import__('warnings')}
    exec(compile(prior.cell('1_feature_engineering.ipynb', 9), 'published_feature_cell', 'exec'), features)
    source = prior.cell('2_modelling.ipynb', 1)
    fit = source[source.index('# Prepare features and target'):source.index('# Save the model and scaler')]
    model_ns = vars(prior).copy()
    model_ns['df_with_features'] = features['df_processed']
    exec(compile(fit, 'published_random_forest_cell', 'exec'), model_ns)
    model, scaler = model_ns['model'], features['scaler']
    assert list(model.classes_) == [-1, 0, 1] and model.n_estimators == 500 and model.max_depth == 3
    assert list(scaler.feature_names_in_) == list(model.feature_names_in_)
    if same_as_prior:
        assert len(model_ns['X_train']) == 126244
    return model, scaler, {
        ('input_training_sessions' if same_as_prior else 'input_training_scope'): TRAIN if same_as_prior else train_metadata,
        'feature_rows': len(features['df_processed']),
        'fit_rows': len(model_ns['X_train']),
        'training_split_seed': 42,
        'trained_depth': model.max_depth,
        'trees': len(model.estimators_),
    }


def tree_bound(model):
    minima = []
    maxima = []
    for estimator in model.estimators_:
        tree = estimator.tree_
        assert tree.max_depth == 3
        leaves = tree.value[tree.children_left < 0, 0, :]
        assert leaves.ndim == 2 and leaves.shape[1] == 3
        normalized = leaves / leaves.sum(axis=1, keepdims=True)
        minima.append(np.min(normalized, axis=0))
        maxima.append(np.max(normalized, axis=0))
    lower = np.mean(minima, axis=0) - MONOTONE_PAD
    upper = np.mean(maxima, axis=0) + MONOTONE_PAD
    return {
        'bound_description': 'Every tree contributes one normalized leaf class probability. Sum independent per-tree leaf minima/maxima, divided by 500, with outward arithmetic padding. Independent leaf maxima can be jointly unattainable.',
        'lower': lower.tolist(), 'upper': upper.tolist(),
        'strict_direction_structurally_impossible': [bool(upper[j] < .5) for j in (0, 2)],
    }


class LastRowModel:
    def __init__(self, model):
        self.model = model
        self.calls = []

    def predict_proba(self, features):
        self.calls.append((len(features), int(features.index[-1])))
        return self.model.predict_proba(features.iloc[[-1]])


class RecordAll:
    def __init__(self, model):
        self.model = model
        self.events = []

    def predict_proba(self, features):
        predictions = self.model.predict_proba(features)
        self.events.append((features.index.to_numpy(), predictions))
        return predictions


def exact(model, scaler, service, handler, data, index, full_check=False):
    window = data.iloc[index-999:index+1].copy()
    assert len(window) == 1000
    assert np.all(np.diff(window.timestamp.to_numpy()) == 1)
    capture = LastRowModel(model)
    out, target = prior.run_service(capture, scaler, window, service)
    visible = int(window.timestamp.iloc[-1]) + 1
    if full_check:
        unchanged, expected_target = prior.run_service(model, scaler, window, service)
        np.testing.assert_allclose(out, unchanged, rtol=0, atol=1e-14)
        assert target == expected_target
    available_count, last_feature_position = capture.calls[0]
    feature_origin = int(window.loc[last_feature_position, 'timestamp'])
    assert feature_origin < visible and available_count > 0
    ev = {'probabilities': out, 'target_pct': target, 'timestamp': visible}
    controller = SimpleNamespace(config=SimpleNamespace(short_threshold=.5, long_threshold=.5), processed_data={})
    handler(controller, ev, 'hbot/predictions/btc_usdt/ML_SIGNALS')
    signal = controller.processed_data['signal']
    assert signal == (-1 if out[0] > .5 else 1 if out[2] > .5 else 0)
    return {'observed_epoch': visible, 'last_feature_candle_open_epoch': feature_origin,
            'last_raw_candle_volume_quote': float(window.quote_asset_volume.iloc[-1]),
            'probabilities': [round(value, 12) for value in out],
            'target_pct': round(target, 15), 'signal': signal, 'direct_all_rows_prediction_check': full_check}


def evaluate(model, scaler, service, handler, live, previous):
    current, digest = archive(live)
    prep, prev_digest = archive(previous)
    data = pd.concat([prep.iloc[-4_000:], current], ignore_index=True)
    assert data.timestamp.iloc[3999] + 1 == data.timestamp.iloc[4000]
    sample_index = 4000 + np.arange(0, 86400, TEST_EVERY_S)
    old_jobs = model.n_jobs
    model.n_jobs = 1
    samples = [exact(model, scaler, service, handler, data, int(index), full_check=sample_num in (0, 48, 95))
               for sample_num, index in enumerate(sample_index)]
    print(f'{live} exact sample complete', Counter(x['signal'] for x in samples), flush=True)
    model.n_jobs = old_jobs
    capture = RecordAll(model)
    prior.run_service(capture, scaler, data, service)
    indices, predictions = capture.events[0]
    keep = indices >= 4000
    candidates = indices[keep & ((predictions[:, 0] > .5) | (predictions[:, 2] > .5))]
    first = candidates[np.r_[True, np.diff(candidates) > 1]] if len(candidates) else candidates
    model.n_jobs = 1
    cross_checks = [exact(model, scaler, service, handler, data, int(idx), full_check=True) for idx in first[:24]]
    model.n_jobs = old_jobs
    session = {'session': live, 'prior_context_session': previous, 'daily_sha256': digest, 'context_sha256': prev_digest,
               'source_clock': 'close of one-second BTCUSDT candle; full published 1,000-bar producer then pinned controller handler',
               'exact_grid_seconds': TEST_EVERY_S, 'exact_grid_count': len(samples),
               'exact_signal_counts': dict(sorted(Counter(x['signal'] for x in samples).items())),
               'exact_grid_max_probabilities': np.max([x['probabilities'] for x in samples], axis=0).tolist(),
               'exact_grid': samples,
               'expanding_window_is_diagnostic': True,
               'expanding_non_null_rows': int(keep.sum()),
               'expanding_max_probabilities': np.round(predictions[keep].max(axis=0), 12).tolist(),
               'expanding_threshold_candidates': int(len(candidates)),
               'expanding_threshold_candidate_runs': int(len(first)),
               'first_exact_checks_from_expanding': cross_checks}
    print(live, f'rolling screen {len(candidates)}', session['expanding_max_probabilities'], flush=True)
    return session


def main():
    parser = ArgumentParser()
    parser.add_argument('--output', type=Path, default=base/'ai5962-march-2025-replay.json')
    args = parser.parse_args()
    model, scaler, training = rebuild()
    bound = tree_bound(model)
    print('Conservative probability bounds', bound, flush=True)
    service = prior.source_method('prediction_service.py', 'PredictionService', 'prediction_loop',
                                  {'asyncio': asyncio, 'time': __import__('time')})
    handler = prior.source_method('ai_livestream.py', 'AILivestreamController', '_handle_ml_signal', {})
    sessions = [evaluate(model, scaler, service, handler, live, previous) for live, previous in SESSIONS.items()]
    result = {'tested_pair': 'Binance BTCUSDT spot inputs', 'model': training,
              'class_order': ('short', 'neutral', 'long'),
              'training_data_end_inclusive': '2025-02-28T23:59:59+00:00',
              'controller_thresholds': {'short': .5, 'long': .5, 'predicate': 'strict greater-than'},
              'training_reconstruction_probability_bound': bound,
              'dependencies': {p: version(p) for p in ('numpy', 'pandas', 'pandas-ta', 'scikit-learn')},
              'sessions': sessions}
    args.output.write_bytes((json.dumps(result, indent=2) + '\n').encode())
    print(args.output.name, hashlib.sha256(args.output.read_bytes()).hexdigest(), flush=True)


if __name__ == '__main__':
    main()
