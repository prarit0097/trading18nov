from pathlib import Path
from hashlib import sha256
import json

def digest(payload):
    return sha256(payload).hexdigest()

def public_stream(filename):
    html = Path(filename).read_text(encoding='utf-8')
    token = 'window.__reactRouterContext.streamController.enqueue('
    start = html.index(token) + len(token)
    payload, _ = json.JSONDecoder().raw_decode(html[start:])
    return json.loads(payload)

def public_source(filename):
    entries = public_stream(filename)
    return entries[entries.index('source') + 1]

current_template = public_source('pine-template.html')
saved = Path('fmz-native-current.js').read_text(encoding='utf-8')
assert current_template == saved
tmpl_hash = digest(current_template.encode())
assert tmpl_hash == '09ac6197d66085f86f51b05ecbac61ec4fa6a3c15d5eb215a8c7dd5f35c196dc'
assert '2026-10-10 19:49:04' in public_stream('pine-template.html')

current_pine = public_source('publisher.html')
archived_pine = Path('publisher-2023.pine').read_text(encoding='utf-8')
canonical = lambda text: '\n'.join(line.rstrip() for line in text.splitlines()).strip()
assert canonical(current_pine) == canonical(archived_pine)
strategy_hash = digest(canonical(current_pine).encode())
assert strategy_hash == '9ef8c4bcbcb5e8c309609cc083599a47c482e44d5b67a4059b2f5e5b97b5c512'

for token in ['strategy.entry("Long", strategy.long, limit = long)', 'strategy.entry("Stop", strategy.short, 0,', 'strategy.entry("Take", strategy.short, 0,', 'strategy.position_size == 0', 'strategy.cancel("Take")', 'strategy.cancel("Stop")']:
    assert token in archived_pine, token
assert 'strategy.exit(' not in archived_pine
assert 'strategy.entry' not in current_template

files = [
    '4650.md', 'publisher-2023.html', 'publisher-2023.pine', 'publisher.png',
    'pine-template.html', 'verify_adapter_zero.cjs', 'exact_publisher.py',
    'get_public_tape.py', 'verify_signed_tape.py', 'adapter-zero-receipt.json',
    'signed-tape-receipt.json',
]
artifact_hashes = {filename:digest(Path(filename).read_bytes()) for filename in files}
assert artifact_hashes['4650.md'] == 'f76283aab8d7edaf96390e79f1ef205368dd728826ed3a7b063084c9f229af7c'
assert artifact_hashes['publisher.png'] == '344748d52267e5e4fe1f728dfce0b525be5fd66a30ac1468734e3f559c47e3ae'
adapter = json.loads(Path('adapter-zero-receipt.json').read_text(encoding='utf-8'))
assert len(adapter['cases']) == 16
assert adapter['source_normalized_sha256'] == tmpl_hash
tape = json.loads(Path('signed-tape-receipt.json').read_text(encoding='utf-8'))

receipt = {
    'archive_strategy_id': 4650,
    'source_hashes':{'pinned_markdown_sha256':artifact_hashes['4650.md'], 'canonical_pine_source_sha256':strategy_hash},
    'archived_source': {
        'fmz_publisher_strategy_id':431665, 'name':'An Indicator-Driven Stop Loss and Take Profit Strategy',
        'publisher':'ChaoZhang', 'original_venue':'Futures_Binance BTC_USDT USD-M perpetual swap',
        'embedded_start':'2023-01-01 00:00:00','embedded_end':'2023-11-09 00:00:00',
        'bar_period':'1d','base_period':'1h',
        'explicit_template_parameter_args':False,
        'archive_capture_utc':'2023-12-06T18:01:35+00:00',
        'canonical_match_current_publisher_and_pinned_export':True,
        'orders':[
            'Long: default 100% equity limit at 95% of three-day SMA of OHLC4 when the SMA is positive.',
            'Take: opposite numeric zero quantity short limit at 105% of position average.',
            'Stop: opposite numeric zero quantity short stop at 98% of position average.',
            'Both named short orders are immediately canceled when the published code reads a flat strategy position. There is no strategy.exit, explicit positive short size or explicit OCA group.'
        ],
    },
    'publisher_backtest_image_observations_unscored':{
        'image_sha256':artifact_hashes['publisher.png'],
        'publisher_displayed_event_count':59,
        'event_count_is_verified_closed_trade_count':False,
        'visible_existing_short_exposure':'The price chart includes short and Stop annotations, and the account graph has a red Position Short series continuing into November. A literal zero-reject or close-only interpretation cannot create that reported short exposure from the source alone.',
        'each_order_lifecycle_identified':False,
    },
    'public_template_execution_adapter':adapter,
    'historical_market_chronology':tape,
    'availability':{
        'public_adapter_version':'Public FMZ pine core template #358374, last modified 2026-10-10 19:49:04. Not established as the original 2023 execution version.',
        'current_weeks_quota_remaining_percent':65,
        'five_hour_quota_visible':False,
        'official_local_engine_pine_support':False,
        'public_uncredentialed_native_compiler_found':False,
        'missing_dependency':'A verified native FMZ Pine runtime/order trace pinning the 2023 planner behavior for explicit opposite zero-quantity short stops and limits, RunMode, fee-inclusive position average, new/amended/canceled order timestamps, opposite close/reopen sizing and settled account ledger. The documented hosted route requires authorized FMZ credentials and 2023 parity would still need testing.',
    },
    'references':[
        'https://www.fmz.com/strategy/431665',
        'https://web.archive.org/web/20231206180135id_/https://www.fmz.com/strategy/431665',
        'https://www.fmz.com/upload/asset/d761aeb2d9d27ca74e.png',
        'https://www.fmz.com/strategy/358374',
        'https://www.fmz.com/digest-topic/9735',
        'https://www.fmz.com/doc/9293#strategyentry',
        'https://www.fmz.com/user-guide/backtesting-system/local-backtesting-engine',
        'https://www.fmz.com/user-guide/extended-api-interface/ai-integration',
        'https://github.com/binance/binance-public-data',
    ],
    'artifacts_sha256':artifact_hashes,
    'metrics':{'closed_trades':None, 'win_rate':None, 'gross_pnl':None,'after_fee_pnl':None,'max_drawdown':None},
    'coverage':[[4650,'Pending · original FMZ Pine zero-quantity opposite-order planner','Contemporaneous source equals the pinned export and publisher chart has actual short exposure. The unchanged public 2026 adapter accepts positive controls but numeric zero cannot open or close positions in 16 isolated cases. Exact signed Binance prints disprove the translated February 9 exit. The 2023 planner or authoritative native order/fill ledger remains unavailable. Win rate, P&L, and drawdown are unmeasured.']],
    'results':[],
}
output = Path('fmz-round68-4650-native-zero-stop-evidence.json')
output.write_bytes((json.dumps(receipt,ensure_ascii=False,indent=2)+'\n').encode())
print(json.dumps({'file':str(output.absolute()),'sha256':digest(output.read_bytes()),'coverage':receipt['coverage'],'results':receipt['results']},ensure_ascii=True))
