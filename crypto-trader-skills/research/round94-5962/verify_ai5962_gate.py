import ast
import asyncio
import csv
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import file_digest
from io import TextIOWrapper
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile


D = Decimal
HERE = Path(__file__).resolve().parent
OLD = HERE.parents[1] / 'round72/ai5962'
PINNED = 'https://raw.githubusercontent.com/hummingbot/hummingbot/3351adad0a09f6a57a202219d3e52fe794672421/'
BINANCE_ARCHIVE = 'https://data.binance.vision/data/futures/um/daily/'
REPORT_2023 = 'https://www.binance.com/en/support/announcement/detail/e4384cba297a4bd2a154be644d5d76f9'
REPORT_2026 = 'https://www.binance.com/en/support/announcement/detail/10999fd17dc045de801c0c78ab29e6fc'
EXPECTED = {
    'controller_base.py': '1ea9e474c8495373bba65ca8e1918e506a512548c6fd58ca5a2d3081e69b7ee2',
    'position_executor.py': '09aef3092e616822568272e2b75181267913240398779f4cf57791cddae60c09',
    'exchange_py_base.py': 'f566952170cce7dd3305d7e5f218d32c512bba4adba52b7c2b82e021d59501e9',
    'perpetual_derivative_py_base.py': '330ce8b40deb1f6d7e08b5515a37ec737ea247650b870406ed4d4e0b98e5fa2e',
    'binance_perpetual_derivative.py': '38aa4dd903f184c1cfeeb2c43114964494975d45cd77b383a7bab9b391876edd',
}
SECTIONS = {'controller_base.py': 'hummingbot/strategy_v2/controllers/',
            'position_executor.py': 'hummingbot/strategy_v2/executors/position_executor/',
            'exchange_py_base.py': 'hummingbot/connector/', 'perpetual_derivative_py_base.py': 'hummingbot/connector/',
            'binance_perpetual_derivative.py': 'hummingbot/connector/derivative/binance_perpetual/'}


def digest(path):
    with path.open('rb') as fp:
        return file_digest(fp, 'sha256').hexdigest()


def raw_rows(path):
    with ZipFile(path) as z, z.open(z.namelist()[0]) as f:
        yield from csv.DictReader(TextIOWrapper(f, encoding='utf-8'))


def body(path, cls):
    code = ast.parse(path.read_bytes())
    return next(node.body for node in code.body if isinstance(node, ast.ClassDef) and node.name == cls)


def method(path, cls, name, namespace):
    node = next(n for n in body(path, cls) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name)
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), 'exec', flags=__import__('__future__').annotations.compiler_flag), namespace)
    return namespace[name]


def default(path, cls, field, namespace):
    node = next(n for n in body(path, cls) if isinstance(n, ast.AnnAssign) and n.target.id == field)
    value = next((keyword.value for keyword in node.value.keywords if keyword.arg == 'default'), None) if isinstance(node.value, ast.Call) else node.value
    assert value is not None
    return eval(compile(ast.Expression(value), str(path), 'eval'), namespace)


def source_receipts():
    output = {}
    for file, checksum in EXPECTED.items():
        assert digest(HERE/file) == checksum
        output[file] = {'sha256': checksum, 'url': PINNED+SECTIONS[file]+file}
    controller = OLD/'directional_trading_controller_base.py'
    ai = OLD/'ai_livestream.py'
    manifest = json.loads((OLD/'input-manifest.json').read_bytes())
    assert digest(controller) == manifest[controller.name]['sha256']
    assert digest(ai) == manifest[ai.name]['sha256']
    assert not any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == '_create_order'
                   for n in body(HERE/'binance_perpetual_derivative.py', 'BinancePerpetualDerivative'))
    assert 'await super()._create_order(' in (HERE/'perpetual_derivative_py_base.py').read_text(encoding='utf-8')
    assert 'filt_dict.get("MIN_NOTIONAL").get("notional")' in (HERE/'binance_perpetual_derivative.py').read_text(encoding='utf-8')
    return output


def signed_witnesses(times):
    day = '2025-03-07'
    keys = ('aggTrades', 'bookDepth')
    files = {part: HERE/f'BTCUSDT-{part}-{day}.zip' for part in keys}
    receipts = {}
    for part, path in files.items():
        url = f'{BINANCE_ARCHIVE}{part}/BTCUSDT/{path.name}'
        sha = digest(path)
        assert path.with_suffix('.zip.CHECKSUM').read_text().split() == [sha, path.name]
        receipts[part] = {'sha256': sha, 'url': url, 'checksum_url': url+'.CHECKSUM', 'bytes': path.stat().st_size}
    candidates = dict.fromkeys(times)
    witness_zero = dict.fromkeys(times)
    day_low, day_high = D('Infinity'), D('0')
    for row in raw_rows(files['aggTrades']):
        price, seen = D(row['price']), int(row['transact_time'])
        day_low, day_high = min(day_low, price), max(day_high, price)
        for t in times:
            if seen > 1000*t and row['is_buyer_maker'] == 'true':
                if witness_zero[t] is None:
                    witness_zero[t] = row
                if candidates[t] is None and D(row['quantity']) >= D('.002'):
                    candidates[t] = row
    assert all(candidates.values()) and all(witness_zero.values())
    depth_cols = tuple(next(raw_rows(files['bookDepth'])))
    assert depth_cols == ('timestamp', 'percentage', 'depth', 'notional')
    return receipts, witness_zero, candidates, day_low, day_high, depth_cols


def evaluate_allocation(messages, witness, larger_positive_control=D('125')):
    config_path = OLD/'directional_trading_controller_base.py'
    config_cls = 'DirectionalTradingControllerConfigBase'
    controller = 'DirectionalTradingControllerBase'
    ai = OLD/'ai_livestream.py'
    source = 'AILivestreamController'
    base_quote = default(HERE/'controller_base.py', 'ControllerConfigBase', 'total_amount_quote', {'Decimal': D})
    max_slots = default(config_path, config_cls, 'max_executors_per_side', {})
    cooldown = default(config_path, config_cls, 'cooldown_time', {})
    connector = default(config_path, config_cls, 'connector_name', {})
    default_pair = default(config_path, config_cls, 'trading_pair', {})
    assert (base_quote, max_slots, cooldown, connector, default_pair) == (D(100), 2, 300, 'binance_perpetual', 'WLD-USDT')
    order_type = SimpleNamespace(MARKET='MARKET', LIMIT='LIMIT', LIMIT_MAKER='LIMIT_MAKER')
    directions = SimpleNamespace(BUY='BUY', SELL='SELL')
    selector = method(ai, source, '_handle_ml_signal', {})
    simulate = method(config_path, controller, 'create_actions_proposal', dict(PriceType=SimpleNamespace(MidPrice='MidPrice'),
                      Decimal=D, TradeType=directions, CreateExecutorAction=SimpleNamespace))
    can_create = method(config_path, controller, 'can_create_executor', dict(TradeType=directions))
    place = method(HERE/'exchange_py_base.py', 'ExchangePyBase', '_create_order',
                   {'OrderType': order_type,'s_decimal_0':D(0)})
    def outcome(quote, units, t):
        attempted = []
        errors = []
        async def capture(order, **kwargs): attempted.append(order)
        fake = SimpleNamespace(_trading_rules={'BTC-USDT': SimpleNamespace(min_order_size=D(0), min_notional_size=D(100))},
                   quantize_order_amount=lambda trading_pair, amount: amount,
                   start_tracking_order=lambda **kwargs: None,
                   _order_tracker=SimpleNamespace(active_orders={'historical-control': 'captured-order-object'}),
                   get_price=lambda pair, side: quote,
                   supported_order_types=lambda:[order_type.MARKET],
                   _update_order_after_failure=lambda **kwargs:errors.append(str(kwargs['exception'])),
                   _place_order_and_process_update=capture)
        asyncio.run(place(fake, directions.SELL, 'historical-control', 'BTC-USDT', units, order_type.MARKET))
        assert not (attempted and errors)
        return {'local_would_reach_placement': bool(attempted), 'local_failure_messages': errors}

    output=[]
    for message in messages:
        t=message['observed_epoch']
        observed_market=witness[t]
        price=D(observed_market['price'])
        cfg = SimpleNamespace(short_threshold=.5, long_threshold=.5,
                    trading_pair='BTC-USDT', connector_name=connector, total_amount_quote=base_quote,
                    max_executors_per_side=max_slots,cooldown_time=cooldown,id='offline-historical-check')
        provider=SimpleNamespace(get_price_by_type=lambda *args:price,time=lambda:t)
        stub = SimpleNamespace(config=cfg, processed_data={}, market_data_provider=provider, executors_info=[],
                    filter_executors=lambda executors,filter_func: list(filter(filter_func,executors)),
                    get_executor_config=lambda side,pr,amount:SimpleNamespace(side=side,price=pr,amount=amount))
        stub.can_create_executor=lambda sig: can_create(stub,sig)
        selector(stub, {'probabilities': message['probabilities'],'target_pct': message['target_pct']}, 'hbot/predictions/btc_usdt/ML_SIGNALS')
        executor, = simulate(stub)
        signal = stub.processed_data['signal']
        assert signal == -1 and executor.executor_config.side == 'SELL'
        amount = executor.executor_config.amount
        assert abs(amount * price - D(50)) < D('1e-23')
        fail=outcome(price, amount, t)
        passed=outcome(price,larger_positive_control/price,t)
        assert len(fail['local_failure_messages'])==1 and 'lower than minimum notional' in fail['local_failure_messages'][0]
        assert not fail['local_would_reach_placement'] and passed['local_would_reach_placement']
        output.append({'closed_candle_observed_utc': datetime.fromtimestamp(t,timezone.utc).isoformat(),
            'spot_ml_short_probability': message['probabilities'][0], 'spot_ml_volatility_factor': message['target_pct'],
            'signed_perpetual_price_used_as_control': str(price), 'raw_controller_quantity_btc': str(amount),
            'default_slot_notional_usdt': str(D(50)), 'isolated_native_admission_outcome': fail,
            'larger_artificial_connector_positive_control': passed})
    return output


def summary(session):
    return {key: value for key,value in session.items() if key != 'exact_grid'}


def main():
    mar_path=HERE/'ai5962-march-2025-replay.json'
    sep_path=HERE/'ai5962-publisher-date-replay.json'
    march=json.loads(mar_path.read_bytes()); september=json.loads(sep_path.read_bytes())
    assert sum(day['exact_grid_count'] for day in march['sessions']) == 288
    assert all(day['exact_signal_counts']== {'0':96} for day in march['sessions'])
    shorts=[m for session in march['sessions'] for m in session['first_exact_checks_from_expanding'] if m['signal']==-1]
    assert len(shorts)==2 and all(x['direct_all_rows_prediction_check'] for x in shorts)
    assert september['captured_notebook_clock']['archived_counterfactual_closed_candles']==259200
    assert september['unseen_session']['exact_signal_counts']=={'0':96}
    sources=source_receipts()
    times=[m['observed_epoch'] for m in shorts]
    receipts, first_sell, capacity, low, high, depth_cols=signed_witnesses(times)
    admitted=evaluate_allocation(shorts,first_sell)
    add_cap=[]
    for t in times:
        p=capacity[t]
        add_cap.append({'closed_candle_observed_utc':datetime.fromtimestamp(t,timezone.utc).isoformat(),
                      'first_following_observed_signed_sell':first_sell[t],
                      'first_following_external_sell_with_0_002_btc_capacity': p,
                      'signed_capacity_witness_delay_ms':int(p['transact_time'])-1000*t})
    assert (D(50)*high/low)<D(100)
    out = {'schema_version':1,
      'coverage':[[5962, 'Pending · Two exact historical short callbacks verified, inherited BTC order size below exchange minimum',
            'Recovered the September failed publisher data-request clock and 259,200 completed archived input candles. Separate March holdout produced two strictly over-threshold native short callbacks. Their default BTC-bound controller sends only 50 USDT per side slot versus the historically applicable 100 USDT USD-M minimum. Signed tape is available, contemporaneous BBO and original trained weights or funded configuration remain unresolved.']],
      'results':[], 'metrics':{'new_valid_directional_callbacks':2, 'qualifying_closed_trade_rows':0,'reconciled_open_positions':0},
      'pinned_source_receipts':sources,
      'march_inference_receipt':{'file':mar_path.name,'sha256':digest(mar_path),'model':march['model'],
                    'sample_sessions':[summary(s) for s in march['sessions']],
                    'training_reconstruction_probability_bound':march['training_reconstruction_probability_bound']},
      'september_inference_receipt':{'file':sep_path.name,'sha256':digest(sep_path),'captured_notebook_clock':september['captured_notebook_clock'],
                    'model':september['model'],'unseen_session':summary(september['unseen_session']),
                    'rebuilt_probability_bound':september['rebuilt_probability_bound']},
      'btc_config_admission':{'explicit_override':'BTC-USDT message topic and execution pair only; inherited total amount, slot count, thresholds and connector retained.',
        'source_model_input':'Binance BTC-USDT spot 1s. The only authored producer topic is BTC; ETH would require a separate model/producer adaptation.',
        'source_consumer_default_pair':'WLD-USDT', 'quote_notional_each_usdt':'50',
        'historical_min_notional_usdt':'100','historical_min_notional_sources':[REPORT_2023,REPORT_2026],
        'historical_min_notional_basis':'November 2023 applies 100 USDT; April 2026 confirms 100 USDT pre-change and lowers it to 50 USDT only then.',
        'connector_test_method':'The exact pinned create order routine is executed locally. Network placement is a recording stub. Identity quantity rounding and zero min quantity isolate the most generous amount before the explicit 100-USDT notional gate.',
        'admission_replays':admitted,
        'maximum_possible_candidate_notional_using_same_day_print_extrema':str(D(50)*high/low)},
       'signed_perpetual_market_witnesses':{'source_files':receipts,'daily_low':str(low),'daily_high':str(high),'actual_tape_activity':add_cap,
          'book_depth_csv_columns':depth_cols,
          'binance_book_ticker_availability':{'url':BINANCE_ARCHIVE+'bookTicker/BTCUSDT/BTCUSDT-bookTicker-2025-03-07.zip','observed_http_status':404},
          'limitation':'The dated post-signal external trades and percentage-band snapshots establish market observations. They do not establish the hypothetical strategy market fill or exact executable quote.'},
       'remaining_requirement':'A public original saved model/message stream or an explicitly published BTC-sized configuration above venue minimum, plus synchronized best-quote and actual executor/fee evidence for a complete historical position.',
       'references':['https://github.com/hummingbot/quants-lab/tree/3ea4e095d6cff3f006e2bbf3688eb3d220e86df1/research_notebooks/eda_strategies/ai_livestream',
          'https://github.com/binance/binance-public-data','https://docs.tardis.dev/historical-data-details/binance-futures',REPORT_2023,REPORT_2026]}
    path=HERE/'nonpine-round95-hummingbot-ai-livestream-5962.json'
    path.write_bytes((json.dumps(out,ensure_ascii=False,indent=2)+'\n').encode())
    print(path.name,digest(path))
    print('Two connector local failures, two isolated positive controls, no venue orders or fills.')
    print(add_cap)


if __name__=='__main__':
    main()
