import json
from decimal import Decimal
from hashlib import file_digest
from pathlib import Path


ROOT = Path(__file__).resolve().parent
NAME = 'fmz-native-round73-4406-perpetual-net-hedge'


def load(name):
    return json.loads((ROOT / name).read_bytes())


def sha(name):
    with (ROOT / name).open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def write(name, report):
    (ROOT / (name + '.json')).write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf8')


def main():
    previous = load('fmz-native-round59-4406-okx-binance-swap.json')
    screen = load('execution-screen4406.json')
    checked = load('validation4406.json')
    native = load('native4406.json')
    scope = load('lifecycle-input4406.json')
    assert checked['replay_sha256'] == sha('native4406.json') == sha('native4406-repeat.json')
    gross = Decimal(checked['gross_usdt'])
    fee = Decimal(checked['fees_usdt'])
    net = Decimal(checked['net_usdt'])
    funding = Decimal(checked['funding_usdt'])
    assert net == (gross - fee + funding)
    assert native['results']['closed_cohorts'] == 1
    assert native['results']['ending_net_positions_btc'] == {'okx': 0, 'binance': 0}
    start, end = '2024-07-01 16:13:48.300', '16:13:49.100 UTC'
    coverage = [[4406, 'Tested · bounded Binance/OKX BTC perpetual net hedge',
                 'Unchanged FMZ JavaScript completes one flat-to-flat BTC cycle with explicitly varied BTC contract multiplier and price precision. '
                 'One of 17 July opening-first consecutive opposite-branch pairs met four depth/price screens. '
                 'The original defaults and author’s deployment remain unverified for a closed lifecycle.']]
    row = {
        'id': 4406, 'group': 'FMZ BTC contract-unit alternate / paired perpetual hedge',
        'period': f'{start}–{end}', 'market': 'OKX BTC-USDT-SWAP + Binance USD-M BTCUSDT perpetual',
        'quote_currency': 'USDT', 'exit': 'Source opposite branch sells Binance and buys OKX in one-way net mode. Both legs flatten.',
        'interval': '700 ms source sleep and 25 ms per sequential order in the replay model',
        'trades': 1, 'unsettled': 0, 'gross_wins': int(gross > 0), 'fee_wins': int(gross - fee > 0),
        'net_wins': int(net > 0), 'gross': float(gross), 'fees': float(fee), 'after_fees': float(gross - fee),
        'net': float(net), 'execution': 0, 'funding': float(funding), 'gross_dd': float(max(0, -gross)),
        'fee_dd': float(max(0, fee - gross)), 'net_dd': float(max(0, -net)),
        'net_dd_pct': float(max(0, -net) / 200000), 'realized_gross': float(gross),
        'realized_after_fees': float(gross - fee), 'realized_net': float(net),
    }
    source = {**previous['source'], 'replay_settings': native['fixture'], 'archive_revision': '7853bb2bf262c4567ac238d3552d97f0e50cb801',
              'varied_parameters': {'Price_N': [2, 1], 'Multiplier': [10, 100]},
              'position_modes': {'okx': 'net_mode', 'binance': 'one-way'},
              'lot_reason': 'The 1 BTC Binance iceberg matches 100 OKX BTC-USDT-SWAP contracts at 0.01 BTC each. The original multiplier submits only 10 OKX contracts on BTC.',
              'price_reason': 'One decimal explicitly aligns the price to 0.1 on both public BTC product definitions. Two decimal source defaults would submit nonaligned limits at the four selected quotes.',
              'original_defaults_status': 'Round 59 ran original numeric defaults against authentic quotes. Its only captured default ETH opening was rejected by the native OKX collar. No verified original-wallet, default BTC hedge, or original complete market session exists in the evidence.'}
    detail = {
        'schema': 'fmz-native-scope-evidence-v1', 'coverage': coverage, 'results': [row], 'source': source,
        'selection': {
            'prior_dates_screened_for_quote_pairs': ['2023-12-01', '2024-01-01', '2024-07-01'],
            'depth_date': '2024-07-01', 'why_this_date': 'Existing both-venue causal five-level and derivative-ticker public archives, plus accessible native OKX price-limit partitions. The matching full-size case was selected without using P&L.',
            'quote_pair_counts': {'2023-12-01': 13, '2024-01-01': 1, '2024-07-01': 35},
            'july_source_open_then_opposite_immediate_candidate_count': 17, 'july_full_size_four_fill_candidate_count': 1,
            'phase_rule': screen['scope_predeclared'], 'boundary': 'Flat initial positions at the selected 16:13:48.300 poll. Replay ends at the source’s post-order sleep after the first verified flat cycle at 16:13:49.100. The unbounded author loop would continue.',
            'scope_limit': 'This is an execution-feasibility-selected observation. It provides no representative win rate, trading recommendation, or claim of measured author production performance.'},
        'execution': {
            'guard': 'Original source must issue the order sides in original sequence. One-way net positions allow the second branch to net the first. The source itself sets neither mode and it does not submit reduce-only or check fill completion.',
            'source_delay_ms': 700, 'modeled_per_order_delay_ms': 25, 'largest_accepted_quote_and_depth_age_ms': 500,
            'maximum_okx_price_limit_age_ms': 500, 'maximum_mark_age_ms': 1500,
            'market_clock': 'Records are visible no earlier than both exchange and capture timestamps. No use of post-submission book or mark updates for a match.',
            'match': 'Marketable source limits sweep at most five causally visible levels at each modeled arrival. All four required amounts fit the first visible level. Current public Binance BTC mark-based 0.97–1.03 filter models quantity/price validation. Native historical OKX band is rechecked per arrival. No private order receipts or actual execution are inferred.',
            'entry_trigger_usdt': 18.9, 'exit_trigger_usdt': -1.5,
            'cost_bps_per_fill_each_exchange': 5, 'separate_slippage_charge_usdt': 0,
            'slippage_detail': 'Spread, sequential latency and depth slippage are already in the realized gross fill prices. The Binance buy at 63,316.5 was 35.8 USDT beyond the source poll ask at 63,280.7.',
            'mark_and_margin': 'The isolated model begins with 100,000 USDT at each venue and marks at each causal derivative-ticker update. One-times notional collateral remains positive throughout.',
            'minimum_venue_free_margin_usdt_at_one_times': native['results']['minimum_free_margin_usdt'],
            'funding': 'Zero. Both recorded next funding timestamps were beyond the second same-second pair. Funding values are read directly from exchange derivative-ticker captures.',
            'first_fill_and_last_fill_utc': [native['requests'][0]['timestamp_utc'], native['requests'][-1]['timestamp_utc']],
            'drawdown': 'The workbook uses closed-cycle equity. Full marked pooled equity including the temporary one-sided intervals was measured independently at the exchange mark updates.',
            'full_marked_drawdown_usdt': round(float(checked['marked_drawdown_usdt']), 8), 'order_witness': checked['four_orders'],
        },
        'archives': {**screen['archives'], **{v + '-quotes': x for v, x in checked['quote_archives'].items()},
                     'exact_raw_price_limit_partition': next(x for x in screen['available_cap_manifest'] if x['offset_minutes'] == 970)},
        'reproduction': {
            'first_replay_sha256': checked['replay_sha256'], 'second_replay_identical': True,
            'commands': ['py shortlist4406.py', 'py get_july_caps4406.py', 'py stage_hedge4406.py', 'py stage_lifecycle4406.py',
                         'powershell.exe -NoProfile -ExecutionPolicy Bypass -File sandbox.ps1 -Root . -Script replay4406.cjs -Argument native4406.json -TimeoutSeconds 55',
                         'powershell.exe -NoProfile -ExecutionPolicy Bypass -File sandbox.ps1 -Root . -Script replay4406.cjs -Argument native4406-repeat.json -TimeoutSeconds 55',
                         'py verify_lifecycle4406.py', 'py report4406.py'],
            'note': 'Reuse the shared verified R59 2024-07-01 archives. Do not send the third-party script to an exchange connector. The shortlisting also reads the R59 December and January BTC quote archives.',
            'checks': 'Pinned source hash, reused archive hashes, unchanged-source isolated repeat, independent Decimal native-capture reconstruction, zero inventory and four fee-bearing fills, fee and funding reconciliation, marked and closed equity.',
            'file_sha256': {fname: sha(fname) for fname in ['4406.md', 'shortlist4406.py', 'get_july_caps4406.py', 'stage_hedge4406.py',
                'stage_lifecycle4406.py', 'replay4406.cjs', 'sandbox.ps1', 'verify_lifecycle4406.py', 'report4406.py', 'pair-shortlist4406.json',
                'execution-screen4406.json', 'lifecycle-input4406.json', 'native4406.json', 'native4406-repeat.json', 'validation4406.json',
                'okx-pub-meta.json', 'binance-pub-meta.json', 'fmz-native-round59-4406-okx-binance-swap.json']},
        },
        'primary_references': previous['primary_references'] + [
            'https://www.okx.com/en-us/help/how-to-calculate-the-contract-transaction-fee',
            'https://www.binance.com/en-PH/support/faq/detail/360033544231',
            'https://www.okx.com/api/v5/public/instruments?instType=SWAP&instId=BTC-USDT-SWAP',
            'https://fapi.binance.com/fapi/v1/exchangeInfo', 'https://docs.tardis.dev/historical-data-details/binance-futures',
        ],
    }
    assert all(mark['funding_timestamp'] > scope['orders'][-1]['accepted_us'] for records in scope['marks'].values() for mark in records)
    write(NAME, detail)
    write(NAME + '-workbook', {'coverage': coverage, 'results': [row], 'source_report': NAME + '.json'})
    print(f'Wrote {NAME}.json and workbook companion.')


if __name__ == '__main__':
    main()
