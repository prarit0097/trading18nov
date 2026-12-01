"""Decide which original FMZ grid results qualify using retained public evidence."""

import ast
import gzip
import hashlib
import json
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import parse_qsl

from stage4415 import source

ROOT = Path(__file__).resolve().parent
DETAILS = 'fmz-native-round62-4415-binance-btc-perp.json'
ARTIFACTS = 'fmz4415-round62/'
REPO = 'https://github.com/fmzquant/strategies/blob/'
FILENAME = '%E5%B8%81%E5%AE%89%E5%90%88%E7%BA%A6%E7%BD%91%E6%A0%BC-%E5%9F%BA%E7%A1%80%E7%89%88%E6%9C%AC-001.md'


def digest(file):
    return hashlib.sha256((ROOT / file).read_bytes()).hexdigest()


def read_json(file):
    return json.loads((ROOT / file).read_bytes())


def body(raw):
    return raw.decode().replace('\r\n', '\n').split('``` python\n', 1)[1].split('\n```', 1)[0].strip()


def document_4416():
    pin = source(4416)
    expected = {'value': 150, 'pct': .01, 'Show': True, 'Interval': 2, 'LogInterval': 600}
    assert pin['args'] == expected
    checked = []
    archives = [
        ('4416-202304-export.md', '1d48e31bb824f2c47186b1ecbca183a8ce2c1846', '2023-04-18T15:12:35Z'),
        ('4416-202307-export.md', 'c8182b234935139452bb0fc259bd4c19ffc7b580', '2023-07-14T10:39:48Z'),
    ]
    history = read_json('fmz-4416-github-history.json')
    match = {r['sha']: r['commit']['author']['date'] for r in history}
    for file, commit, stamp in archives:
        data = (ROOT / file).read_bytes()
        assert match[commit] == stamp and body(data) == pin['body']
        lines = [r.split('|')[1] for r in data.decode().splitlines() if r.startswith('|')]
        assert lines[2:] == ['value', 'pct', 'Show', 'Interval', 'LogInterval']
        checked.append({'source': REPO + commit + '/' + FILENAME, 'published_utc': stamp,
                        'document_sha256': digest(file), 'source_hash_matches_current': True})
    node = ast.parse(pin['body'])
    unknown = {'target', 'target_price'}
    reads = [n for n in ast.walk(node) if isinstance(n, ast.Name) and n.id in unknown]
    assert {r.id for r in reads} == unknown and all(isinstance(r.ctx, ast.Load) for r in reads)
    assert not any(isinstance(n, ast.arg) and n.arg in unknown for n in ast.walk(node))
    orders = [n for n in ast.walk(node) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
              and n.func.id == 'Trade']
    assert len(orders) == 2
    assert all(isinstance(r.args[2], ast.Call) and r.args[2].args[1].value == 0 for r in orders)
    return {'published_source': pin['publisher_url'], 'publisher_snapshot_sha256': pin['publisher_snapshot_sha256'],
            'published_source_sha256': pin['body_sha256'], 'args': expected, 'archive_exports': checked,
            'unbound_reads': [{'name': v.id, 'normalized_python_line': v.lineno} for v in reads],
            'whole_unit_grid_sizing': [ast.unparse(item) for item in orders],
            'flat_zero_size_condition': 'At the published defaults and flat, both quantities truncate to zero when the grid anchor exceeds 150/0.99 USDT. This is static arithmetic, independent of the unbound target.'}


def audit_transport():
    pin = source(4415)
    ast_body = ast.parse(pin['body'])
    float_parameter = [n for n in ast.walk(ast_body) if isinstance(n, ast.AugAssign)
                       and 'timestamp=' in ast.unparse(n.value)]
    assert len(float_parameter) == 1 and ast.unparse(float_parameter[0].value) == "'&timestamp=' + str(time.time() * 1000)"
    receipt = json.loads(gzip.decompress((ROOT / 'receipt4415.json.gz').read_bytes()))
    assert digest('receipt4415.json.gz') == digest('repeat4415.json.gz')
    raw = next(r for r in receipt['results'] if r['transport'] == 'literal_timestamp')
    requests = [dict(parse_qsl(args[0], strict_parsing=True)) for label, _, *args in raw['events'] if label == 'request']
    rejects = [x for x in raw['events'] if x[0] == 'reject']
    assert len(requests) == len(rejects) == 27679
    assert all(not p['timestamp'].isdigit() and '.' in p['timestamp'] for p in requests)
    assert all(x[5] == 'timestamp_not_integer' for x in rejects)
    assert not any(event[0] in {'order', 'fill'} for event in raw['events'])
    candidate_4416 = next(r for r in receipt['results'] if r['strategy_id'] == 4416)
    assert candidate_4416['termination'] == 'authored_target_name_error'
    assert [row[0] for row in candidate_4416['events']] == ['orders', 'public_fixture', 'account', 'position', 'ticker']
    assert D(candidate_4416['terminal']['realized_net']) == 0 and not candidate_4416['terminal']['pending']
    older = (ROOT / 'dated-fmz-261634.html').read_text(encoding='utf-8')
    assert '/fapi/v1/order' in older and 'str(int(round(time.time() * 1000)))' in older
    assert '2021-03-19' in older
    minimal = (ROOT / 'fmz-docker.Dockerfile').read_text(encoding='utf-8')
    assert 'FROM ubuntu:18.04' in minimal
    return {'strategy_body_sha256': pin['body_sha256'], 'original_timestamp_expression': ast.unparse(float_parameter[0].value),
            'strict_local_rows': len(rejects), 'strict_local_orders': 0, 'strict_local_fills': 0,
            'first_timestamp_shape_example': requests[0]['timestamp'],
            'repeat_journal_sha256': digest('repeat4415.json.gz'),
            'documentation': [
                {'url': 'https://www.fmz.com/syntax-guide/fun/io/exchange.ioapi-...',
                 'snapshot_sha256': digest('fmz-io-docs.html'),
                 'finding': 'Automatic signing is documented. Precedence for an expressly supplied decimal timestamp is unspecified.'},
                {'url': 'https://www.fmz.com/strategy/261634',
                 'last_modified': '2021-03-19', 'snapshot_sha256': digest('dated-fmz-261634.html'),
                 'finding': 'A contemporaneous Python Go/IO USD-M example explicitly constructs an integer timestamp in a JSON body. This is a different input shape and is not a gateway implementation.'},
                {'url': 'https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/trade#new-order-trade',
                 'finding': 'USD-M New Order expects a required signed int64 millisecond timestamp.'},
                {'url': 'https://github.com/fmzquant/docker', 'dockerfile_sha256': digest('fmz-docker.Dockerfile'),
                 'finding': 'The public project packages a language runtime environment. It does not contain the native Binance signing adapter.'},
                {'url': 'https://www.fmz.com/bbs-topic/9125',
                 'finding': 'The dated vendor installation guide documents a mutable docker binary download rather than a versioned public implementation.'},
            ],
            'historical_signer_precedence': 'unverified',
            'performance_qualification': 'pending',
            'actual_market_order_requests': 0,
            'authored_4416_bootstrap_events': [row[0] for row in candidate_4416['events']]}


if __name__ == '__main__':
    audit = audit_transport()
    arg_proof = document_4416()
    pending = {'coverage': [
        [4415, 'Pending · historical FMZ signed timestamp handling unresolved',
         'Published Python sends decimal milliseconds on the USD-M private order route. The literal offline fixture rejected every request. '
         'The conditional execution proof uses explicit integer replacement. Dated public sources confirm signing and the integer parameter, '
         'but do not establish that FMZ overwrote the authors’ supplied decimal field. No closed-trade metrics are promoted.'],
        [4416, 'Pending · published startup has an unbound target parameter',
         'Two dated GitHub exports and the author page have the same code and the same five parameters. Both target names lack authored '
         'bindings. The original source stops at the first ticker before submitting any order. There is no source-defined replacement value.'],
    ], 'results': [], 'source_report': {'path': ARTIFACTS + DETAILS, 'sha256': digest(DETAILS)},
        'support': {'timestamp_audit': audit, 'source_parameter_audit': arg_proof}}
    target = ROOT / 'fmz-native-round62-4415-4416-pending.json'
    target.write_text(json.dumps(pending, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
    print(target, digest(target.name))
