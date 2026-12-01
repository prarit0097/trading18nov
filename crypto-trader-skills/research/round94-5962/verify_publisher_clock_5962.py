from argparse import ArgumentParser
import ast
import asyncio
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from replay_ai5962 import archive, base, evaluate, prior, rebuild, tree_bound


UTC = timezone.utc
CLOB = 'https://raw.githubusercontent.com/hummingbot/quants-lab/3ea4e095d6cff3f006e2bbf3688eb3d220e86df1/core/data_sources/clob.py'
CLOB_SHA256 = 'ca7b4471ecaca95214fdf3a0ffca2096f90c62b4895197881288fed053d9c8e7'
DAY = 86400
SESSIONS = ('2025-09-06', '2025-09-07', '2025-09-08', '2025-09-09')


def training_window():
    document = json.loads((prior.ROOT/'0_download_candles.ipynb').read_bytes())
    cell = document['cells'][3]
    assert 'await clob.get_candles_last_days(CONNECTOR_NAME, TRADING_PAIR, INTERVAL, DAYS)' in ''.join(cell['source'])
    constants = ast.parse(''.join(document['cells'][1]['source']))
    settings = {node.targets[0].id: ast.literal_eval(node.value) for node in constants.body if isinstance(node, ast.Assign)}
    assert settings == {'CONNECTOR_NAME': 'binance', 'INTERVAL': '1s', 'TRADING_PAIR': 'BTC-USDT', 'DAYS': 3}
    cell_at = datetime.fromisoformat(cell['metadata']['ExecuteTime']['start_time'])
    notebook_local_error_time = datetime.strptime(cell['outputs'][0]['text'][0].split(' - ')[0], '%Y-%m-%d %H:%M:%S,%f')
    end_at = datetime.fromisoformat(cell['metadata']['ExecuteTime']['end_time'])
    delta = (cell_at.replace(tzinfo=None) - notebook_local_error_time).total_seconds()
    nearest_hour_offset = round(delta/3600)
    error_at = notebook_local_error_time.replace(tzinfo=UTC) + timedelta(hours=nearest_hour_offset)
    assert cell_at <= error_at <= end_at and cell['outputs'][1]['ename'] == 'ClientConnectorError'
    assert int(error_at.timestamp()) == int(cell_at.timestamp())
    assert 'Cannot connect' in cell['outputs'][1]['evalue']
    code = (base/'clob.py').read_bytes()
    assert sha256(code).hexdigest() == CLOB_SHA256
    f = prior.source_method('prediction_service.py','PredictionService','prediction_loop',{'asyncio': asyncio, 'time': __import__('time')})
    assert f.__name__ == 'prediction_loop'
    tree = ast.parse(code)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'CLOBDataSource')
    method = next(node for node in cls.body if isinstance(node, ast.AsyncFunctionDef) and node.name == 'get_candles_last_days')
    calls = []
    method_ns = {'Candles': object, 'time': SimpleNamespace(time=lambda: cell_at.timestamp())}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(base/'clob.py'), 'exec'), method_ns)

    async def receive(*args):
        calls.append(args)

    asyncio.run(method_ns['get_candles_last_days'](SimpleNamespace(get_candles=receive),
                                                    settings['CONNECTOR_NAME'], settings['TRADING_PAIR'],
                                                    settings['INTERVAL'], settings['DAYS']))
    assert len(calls) == 1
    connector, market, interval, start, end, from_trades = calls[0]
    assert (connector, market, interval) == ('binance', 'BTC-USDT', '1s') and not from_trades
    assert end - start == 3 * DAY and end == int(cell_at.timestamp())
    data = [archive(day) for day in SESSIONS]
    raw = pd.concat([frame for frame, _ in data], ignore_index=True)
    complete = raw[(raw.timestamp >= start)&(raw.timestamp < end)].reset_index(drop=True)
    assert len(complete) == 3 * DAY
    np.testing.assert_array_equal(complete.timestamp.to_numpy(), np.arange(start, end))
    clock = {'source_notebook_cell_started_utc': cell_at.isoformat(),
             'source_network_error_reconciled_utc': error_at.isoformat(), 'source_cell_end_utc': end_at.isoformat(),
             'source_error': cell['outputs'][1]['ename'],
             'requested_start_utc': datetime.fromtimestamp(start, UTC).isoformat(),
             'requested_end_utc_inclusive_filter': datetime.fromtimestamp(end, UTC).isoformat(),
             'last_completed_candle_open_utc': datetime.fromtimestamp(end-1, UTC).isoformat(),
             'archived_counterfactual_closed_candles': len(complete),
             'candle_at_request_second_included': False, 'published_original_download_succeeded': False,
             'source_clob_url': CLOB, 'source_clob_sha256': CLOB_SHA256,
             'data_checksums': dict(zip(SESSIONS, (digest for _, digest in data), strict=True))}
    return complete, clock


def main():
    parser = ArgumentParser()
    parser.add_argument('--output', type=Path, default=base/'ai5962-publisher-date-replay.json')
    args = parser.parse_args()
    train, clock = training_window()
    print('Pinned failed publisher request clock', clock, flush=True)
    model, scaler, model_scope = rebuild(train, 'Counterfactual from 259200 complete official archive candles on captured publisher request interval')
    bound = tree_bound(model)
    print('Publisher-date trained model bounds', bound, flush=True)
    service = prior.source_method('prediction_service.py', 'PredictionService', 'prediction_loop',
                                  {'asyncio': asyncio, 'time': __import__('time')})
    handler = prior.source_method('ai_livestream.py', 'AILivestreamController', '_handle_ml_signal', {})
    out = evaluate(model, scaler, service, handler, '2025-09-10', '2025-09-09')
    result = {'captured_notebook_clock': clock, 'model': model_scope, 'class_order': ['short', 'neutral', 'long'],
              'rebuilt_probability_bound': bound, 'unseen_session': out,
              'scope': 'Counterfactual model rebuilt from the completed public archives at the failed publisher request. No original saved model, author message stream or exchange fills recovered.'}
    args.output.write_bytes((json.dumps(result, indent=2) + '\n').encode())
    print(args.output.name, sha256(args.output.read_bytes()).hexdigest(), flush=True)


if __name__ == '__main__':
    main()
