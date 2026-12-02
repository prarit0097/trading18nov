"""Verify source bindings and produce a compact Round 126 coverage report."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import json
import re

parser = ArgumentParser(description=__doc__)
parser.add_argument('--data-root', required=True, type=Path)
parser.add_argument('--scratch', type=Path, default=Path(__file__).resolve().parent)
args = parser.parse_args()
root, scratch = args.data_root, args.scratch

def checked(path, digest):
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == digest, path.name
    return raw

def embedded_javascript(document):
    return max(re.findall(rb'\x60{3}\s*(?:javascript|js)?\s*(.*?)\x60{3}',
                          document.replace(b'\r\n', b'\n'), re.S), key=len)

history = root / 'round120/botvstools'
calendar = embedded_javascript((history/'fmzquant-strategies-calendar-0b6c45ecbb55.body').read_bytes())
turtle = embedded_javascript((history/'fmzquant-strategies-turtle-0b6c45ecbb55.body').read_bytes())
calendar_digest = 'c3025ac822b8e3cf28765ab87fde138adb307c7b6237d8b63684456e196578a7'
turtle_digest = 'ef1ea54d6ce0e18ac43e4ee56d5a6f2716828014d6ef5107aacd377af47304b7'
assert sha256(calendar).hexdigest() == calendar_digest
assert sha256(turtle).hexdigest() == turtle_digest
gitee = checked(scratch/'calendar-gitee-mirror.body', '5044248b66043677fae9bb069999c978d0f96360939e4f6914cffcb9c398a36b')
assert embedded_javascript(gitee) == calendar

python_digest = 'aa44c3f467a23427ddf05ede88bbd3d8d4740a4f838e220c6c37a974c7b97fc8'
python_program = checked(root/'round113/hedge4426/publisher-20200810042834-0.py', python_digest)
js = embedded_javascript(checked(scratch/'redsword-mirrored-javascript.body',
                     '44d06dc91e80ab13e2df1996b5638d687afa1411a0b48c63c117a3ccceac9baa'))
js_digest = sha256(js).hexdigest()
assert js_digest == 'a418cc925cd4314de78279bdc6b1ea59cbd3273718003ccb15af7cee44af436b'

def zero_fields(definition):
    return set(re.findall(rb"\b([A-Za-z]+)\b['\"]?\s*:\s*0", definition))
keys = {b'totalProfit', b'profitNumber', b'tradeNumber', b'buyNumber', b'sellNumber'}
py_init = re.search(rb'WinRateData\[symbols\[i\]\] = (\{[^\r\n]+)', python_program)[1]
js_init = re.search(rb'WinRateData\[symbols\[i\]\] = (\{[^}]+\})', js)[1]
assert zero_fields(py_init) == zero_fields(js_init) == keys
for side in ('buyNumber', 'sellNumber'):
    field = side.encode()
    increment = b'WinRateData[symbol].' + field + b' += 1'
    assert python_program.count(increment) == js.count(increment) == 1
    assert b"rateData[symbols[i]]['" + field + b"']" in python_program
    assert b'rateData[symbols[i]].' + field in js
    for source in python_program, js:
        assert source.index(b'exchange.CancelOrder(id)') < source.index(increment) < source.index(b'_G("WinRateData", WinRateData)')

parameter_maps = {'price_n': '2', 'num_n': '0', 'minestbuy': '1', 'price_step': '0.05', 'contract_min': '10'}
for program, reads, orders in ((calendar, 6, 36), (turtle, 4, 10)):
    actual = re.findall(rb'var (\w+)\s*=\s*\{(Futures_OKCoin_\w+):([\d.]+)\}', program)
    assert [market for _, market, _ in actual] == [b'Futures_OKCoin_BSV_USD'] * 5
    assert {key.decode(): value.decode() for key, _, value in actual} == parameter_maps
    assert program.count(b'contract_min[$.get_exchange_id(exchange)]') == reads
    assert program.count(b'$.perform_limited_order(') == orders
    assert program.count(b'GetCurrency()') == 1 and b'SetCurrency(' not in program
    assert b'$.set_params(price_n,num_n,minestbuy,price_step,wait_ms,max_wait_order)' in program
assert b"var ok_future_target='bsv'" in calendar
assert calendar.count(b'account.Info.info[ok_future_target]') == 5
assert b'ok_future_target' not in turtle
assert b'position_unit*sell1/contract_min[$.get_exchange_id(exchange)]' in turtle

diagnostic_file = scratch / '4426-diagnostic.json'
raw = diagnostic_file.read_bytes()
diagnostic = json.loads(raw)
assert diagnostic['source_sha256'] == python_digest
conditional = diagnostic['runs']['diagnostic_conditional_native_VET_only']
assert conditional['fixture_end_VET_position'] == '-3133.0'
assert conditional['native_vet_only_original_lot_remaining'] == '0.0'
coverage = [
    [4426, 'Pending · original terminates and repaired diagnostic closes only a VET lot',
     'The unchanged Python release stops on the first VET order attempt with or without an order ID. An isolated two-access repair and sequence-linked VET books support a conditional VET lot offset, then leave 3,133 VET short. The published basket uses BTC solely as its benchmark and has no ETH leg. Prior configurable BTC order intents lack attributable fills or a close.'],
    [643, 'Pending · published calendar caller requires BTC/ETH collateral and instrument settings',
     'The publisher describes BTC/ETH support after instrument setup. The exact caller supplies five BSV-only maps and explicitly reads the bsv collateral row. A separately retained Gitee copy matches the dated executable. A currency change or helper recovery alone leaves the wrong collateral binding and missing per-market settings. The publisher helper and attributable lifecycle remain unavailable.'],
    [4855, 'Pending · Turtle Soup helper and BTC/ETH contract settings unavailable',
     'The publisher describes arbitrary pairs. The exact caller takes its exchange currency from the host but computes order size from a local BSV-only contract-value map. A genuine BTC/ETH market key supplies no divisor and produces NaN before any order helper can size the request. The original helper, deployable instrument settings and attributable lifecycle remain unavailable.'],
]
report = {
    'strategy_ids': [4426, 643, 4855], 'coverage': coverage, 'results': [],
    'closed_replays': 0, 'metrics': None,
    'python_4426': {
        'publisher': 'https://www.fmz.com/strategy/201963',
        'published_executable_sha256': python_digest,
        'related_earlier_javascript_release': 'https://www.fmz.com/strategy/196784',
        'related_javascript_executable_sha256': js_digest,
        'repair_provenance': 'Both implementations initialize the same five counters, increment the same buy or sell counter after cancel and read those counters in the dashboard. The Python initializer and dashboard use mapping keys. No corrected Python publisher release was found.',
        'native_backtest': 'Original and two-access diagnostic both exit at IsVirtual. The ordinary Python boot separately requires the host name false. The offline fixture supplies false and json to exercise the original live branch without network or trading.',
        'original': {name: {'polls': diagnostic['runs'][name]['polls'], 'completed': diagnostic['runs'][name]['completed_status'],
                            'terminal': diagnostic['runs'][name]['terminal']}
                     for name in ('original_ack_without_fill', 'original_no_ack')},
        'diagnostic_executable_sha256': diagnostic['diagnostic_executable_sha256'],
        'diagnostic_output_sha256': sha256(raw).hexdigest(),
        'gate_assumptions': diagnostic['model'],
        'conditional_native_vet_only': {
            'polls': conditional['polls'], 'orders': conditional['all_orders'], 'cancels': conditional['all_cancel_requests'],
            'modeled_vet_matches': conditional['native_vet_only_modeled_fills'],
            'end_vet': conditional['fixture_end_VET_position'],
            'attribution': 'No strategy order admission, fills, dated venue lot rules, fees or P&L are verified. A VET lot reaching zero FIFO while the account flips short supplies no qualifying complete BTC/ETH trade.',
        },
        'native_feed_receipts': diagnostic['VET_native_tape']['feeds'],
        'related_run_scope': 'Round 98 found BTC order intents under a deliberate change to the published Trade_symbols input, including 59 in the BTC extension and 56 in the BTC+ETH extension. No ETH order intent appeared there.',
    },
    'caller_configuration': {
        '643': {'publisher': 'https://www.fmz.com/strategy/157635', 'dated_executable_sha256': calendar_digest,
                'independent_gitee_copy': 'https://gitee.com/giitee/FMZ-strategies/blob/master/OKEx%E8%B7%A8%E6%9C%9F%E5%AF%B9%E5%86%B2%E7%AD%96%E7%95%A5.md',
                'same_executable': True, 'maps': parameter_maps, 'sole_key': 'Futures_OKCoin_BSV_USD',
                'hardcoded_collateral': 'bsv', 'direct_collateral_reads': 5, 'local_contract_face_value_reads': 6, 'order_helper_calls': 36,
                'remaining_evidence': 'Original Botvstools package 23363, dated BTC/ETH parameters and matching closed cycle.'},
        '4855': {'publisher': 'https://www.fmz.com/strategy/157372',
                 'dated_author_description': 'https://www.cnblogs.com/alinwo/p/10468723.html',
                 'dated_executable_sha256': turtle_digest, 'maps': parameter_maps, 'sole_key': 'Futures_OKCoin_BSV_USD',
                 'hardcoded_collateral': None, 'local_contract_face_value_reads': 4, 'order_helper_calls': 10,
                 'remaining_evidence': 'Original botvs_tools package 5404, dated BTC/ETH parameters and matching closed cycle.'},
        'publisher_package_recovery': 'The fresh Gitee copy supplies the calendar caller only. Public author blog/index checks yielded no executable helper or BTC/ETH preset.',
    },
    'reproduction': [
        'Keep the earlier Round 74 and 119 market receipts and Round 113 and 120 author captures under the research data root.',
        'Fetch both exact native-feed URLs with Accept-Encoding gzip, compare their compressed and expanded hashes and concatenate their compressed frames in chronological order. The native tape receipt expected by the runner is vet-native-receipt.json.',
        'Run python -B verify_4426_diagnostic.py --repo <checkout> --data-root <research data root> --scratch <round scratch>.',
        'Keep the calendar raw Gitee mirror and RedSword Markdown in the round scratch. Run python -B verify_basket_coverage.py --data-root <research data root> --scratch <round scratch> to reproduce this report.',
    ],
}
body = (json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode()
(scratch/'round126-basket-coverage.json').write_bytes(body)
print(sha256(body).hexdigest())

