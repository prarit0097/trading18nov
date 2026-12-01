from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent


def load(file):
    return json.loads((ROOT / file).read_bytes())


def digest(file):
    return sha256((ROOT / file).read_bytes()).hexdigest()


if __name__ == '__main__':
    market = load('market642.json')
    runtime = load('runtime642.json')
    checks = load('independent642.json')
    receipts = load('targeted642.json')
    l2 = load('bbo642.json')
    assert checks['verified_market_sha256'] == digest('market642.json')
    assert checks['independent_vector_checks'] == len(market) * 2 == 20
    pre = [row for row in market if not row['legacy_cmc_retired_for_day']]
    post = [row for row in market if row['legacy_cmc_retired_for_day']]
    totals = {}
    for age in ('3s', '15s'):
        totals[age] = {
            'paired_receive_times': sum(r['profiles'][age]['joint_fresh_receive_times'] for r in pre),
            'possible_gate_receive_times': sum(r['profiles'][age]['possible_within_retrospective_bar'] for r in pre),
            'previous_bar_close_proxy_gate_receive_times': sum(r['profiles'][age]['entry_at_previous_interval_close_assuming_availability'] for r in pre),
            'maximum_absolute_adjusted_basis_fraction': max(r['profiles'][age]['largest_possible_abs']['abs_basis'] for r in pre),
        }
        assert totals[age]['possible_gate_receive_times'] == totals[age]['previous_bar_close_proxy_gate_receive_times'] == 0
    assert totals['3s']['paired_receive_times'] == 1_159_436 and totals['15s']['paired_receive_times'] == 1_397_061
    assert [row['profiles']['3s']['guaranteed_within_retrospective_bar'] for row in post] == [18182, 1554]
    assert receipts['legacy-cmc-original']['http_status'] == 403
    assert runtime['controls'][0]['source_exception'] == 'SyntaxError'
    assert runtime['controls'][4]['physical_reads'] == 1
    assert runtime['controls'][5]['physical_reads'] == 2
    assert all(float(x['fee_excluded_taking_best_quotes_fraction_at_fx_one']) < .002 for x in l2)

    public = {
        'author_source': 'https://www.fmz.com/strategy/157269',
        'author_snapshot': 'https://web.archive.org/web/20190818113203id_/https://www.fmz.com/strategy/157269',
        'fmz_dated_api_reference': 'https://www.fmz.com/bbs-topic/5447',
        'fmz_current_http_query': 'https://www.fmz.com/lang/en/syntax-guide/fun/global/httpquery',
        'fmz_current_retry': 'https://www.fmz.com/syntax-guide/fun/global/_c',
        'fmz_weekly_alias': 'https://www.fmz.com/syntax-guide/fun/futures/exchange.setcontracttype',
        'coinmarketcap_legacy_migration': 'https://pro.coinmarketcap.com/migrate/',
        'okx_2019_weekly_delivery_clock': 'https://www.okx.com/en-us/help/launch-of-futures-contract-daily-settlement-and-adjustments-of-perpetual-swap-settlement-and-funding-time',
        'tardis_spot_archive_docs': 'https://docs.tardis.dev/historical-data-details/okex',
        'tardis_futures_archive_docs': 'https://docs.tardis.dev/historical-data-details/okex-futures',
    }
    dependencies = [
        'fetch_642_monthstart.py', 'scan_642_monthstart.py', 'independent_642_monthstart.py',
        'verify_642_fx_runtime.cjs', 'fetch_642_bbo.py', 'verify_642_bbo.py', 'build_642_checkpoint.py',
        'inputs642.json', 'market642.json', 'independent642.json',
        'targeted642.json', 'runtime642.json', 'bbo642.json',
    ]
    report = {
        'id': 642,
        'title': 'OKEX spot and weekly futures hedge',
        'coverage': 'Pending \u00b7 Public BTC/ETH weekly spot-futures market screens and exact legacy FX dependency diagnostics. No source-faithful historical closed hedge or score.',
        'results': [],
        'metrics': None,
        'sources': public,
        'source_pins': {'original_markdown_sha256': runtime['source_pin'], 'normalized_javascript_sha256': runtime['normalized_strategy_pin']},
        'published_defaults': {
            'contract_alias': 'this_week', 'spot': ['BTC-USDT', 'ETH-USDT'], 'futures': 'Matching dated USD inverse',
            'leverage': 10, 'desired_profit_fraction': .01, 'fee_factor_per_leg': .001,
            'entry_strictly_greater_than_fraction': .015, 'close_at_or_below_fraction': .001,
            'settlement_cut_utc_2019_11_01': '2019-11-01T08:00:00Z'
        },
        'new_before_legacy_retirement': {
            'profiles': [x for x in market if not x['legacy_cmc_retired_for_day']],
            'aggregate': totals,
            'scope': '2019-11-01 expiration split at documented Friday 08:00 UTC, 2019-12-01 and 2020-03-01. Sequential observed spot/futures executions were causally paired by receive time per asset. Recency applies to both exchange event time and archive receive time. Candidate counts are pair-observation counts within each separate staleness profile. Age profiles overlap.',
            'conversion_limit': 'Same-day CMC retrospective 15m low and high form a conditional envelope. Previous bar close is a second timing proxy without proven publication or as-requested CMC identity. Venue executions proxy for the last ticker and archive clocks proxy for author receipt. Missing prints and stale samples limit coverage. No inferred direct legacy feed values.',
        },
        'after_legacy_retirement_control': {
            'profiles': post, 'raw_public_venue_ticker_witnesses': l2,
            'legacy_migration_date': '2020-03-05',
            'migration_receipt_note': 'The indexed first-party CoinMarketCap migration FAQ contains the dated shutdown statement. The same URL currently fetched directly returned a marketing shell without the dated text. The shell and exact original endpoint requests have separate fingerprints.',
            'disposition': 'The April 1 observed BTC/ETH premium crossed the numeric threshold only with the retrospective low FX regime at the paired witness. The retired input leaves these as counterfactual opportunity observations. Archived BBO is displayed venue ticker size and carries no assumed fills. The source premium branch also supplies a futures Buy method after sell direction.',
        },
        'host_semantics': runtime,
        'public_request_receipts': receipts,
        'independent_check': checks,
        'previous_checkpoint_dependency': 'R82 sampled 67 near-expiry raw pairs and tested both rollover state branches. Exact official 2019 delivery price and original executable position state remain unproved. No terminal economic inference was made from a final print or index proxy.',
        'remaining_exact_evidence': 'A continuous timestamped single-token legacy CMC response and original FMZ receipt path through an eligible setup, source-compatible spot/futures fill state with position and cost evidence, and terminal exact weekly delivery or paired unwind. Proxy ranges and provider prices are insufficient to score P&L or drawdown.',
        'file_proofs': {name: digest(name) for name in dependencies},
    }
    path = ROOT / 'fmz-native-round96-642-legacy-cmc-arrival.json'
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf8', newline='\n')
    print(path.name, sha256(path.read_bytes()).hexdigest(), '20 independently verified profiles, 0 scored historical closes')

