from argparse import ArgumentParser
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parent
PIN = '6e961cda6ce0aff8ebce453c43fb5be201d0602ad68b5265c22be06fa242e27f'
START_MS = 1682899200000
END_MS = 1683676800000
PROBES = ('ethbch-may-2023', 'btcusdt-may-2023', 'btcusdt-latest-control')


def digest(raw):
    return sha256(raw).hexdigest()


def text(raw):
    return ' '.join(BeautifulSoup(raw, 'html.parser').stripped_strings)


def main():
    args = ArgumentParser()
    args.add_argument('--evidence-dir', type=Path, default=ROOT)
    args.add_argument('--source', type=Path, required=True)
    args.add_argument('--prior-report', type=Path, required=True)
    args.add_argument('--output', type=Path, default=ROOT / 'nonpine-round102-831-coinex-v2-and-warmup.json')
    config = args.parse_args()

    raw = config.source.read_bytes()
    assert digest(raw) == PIN
    script = raw.decode()
    assert 'exc_obj.GetCurrency()' in script and '_C(exc_obj.GetRecords)' in script
    assert 'SetCurrency(' not in script and 'SetPeriod(' not in script and 'if (records.length<=50)' in script
    names = {'BTC_BCH', 'ETH_BCH', 'XRP_BCH', 'EOS_BCH', 'LTC_BCH', 'DASH_BCH', 'CET_BCH'}
    for name in ('price_n', 'num_n', 'minest_buy', 'minest_sell'):
        contents = re.search(r'var '+name+r'=\{([^}]+)\}', script).group(1)
        market_keys = {part.split(':')[0] for part in contents.split(',')}
        assert market_keys == names
    prior = config.prior_report.read_bytes()
    market = json.loads(prior)['exact_public_archive_window']['exact_coinex_provider_metadata']
    assert market['exchange_pair_code'] == 'ETHBCH' and market['trade_end_timestamp'] == 1683618972428
    period_ms = 4 * 3600 * 1000
    historical_full_bars = (market['trade_end_timestamp'] - START_MS) // period_ms
    assert historical_full_bars == 49

    evidence = config.evidence_dir
    receipts = json.loads((evidence / 'capture-receipts.json').read_bytes())
    payloads = {name: (evidence / row['body_file']).read_bytes() for name, row in receipts.items()}
    assert all(digest(payloads[name]) == row['sha256'] for name, row in receipts.items())
    for name in PROBES:
        row = receipts[name]
        assert row['status'] == 503 and not row['json_response']
        assert b'503 Service Temporarily Unavailable' in payloads[name]
    assert len({receipts[name]['sha256'] for name in PROBES}) == 1
    for name in PROBES[:2]:
        assert receipts[name]['params']['start_time'] == START_MS and receipts[name]['params']['end_time'] == END_MS
    assert 'start_time' not in receipts[PROBES[-1]]['params']
    assert 'millisecond-level timestamps' in text(payloads['v2-integration'])
    kline = text(payloads['v2-kline'])
    assert all(token in kline for token in ('start_time', 'end_time', '4hour'))
    v1 = text(payloads['v1-changelog'])
    bbo = v1.index('Added endpoint subscription for')
    assert '01-Feb-2024' in v1[bbo-65:bbo] and 'Best-bid-offer' in v1[bbo:bbo+100]
    v2 = text(payloads['v2-changelog'])
    assert '25-Sep-2024' in v2 and 'Discontinued API V1 services' in v2
    assert 'March 7, 2024 (UTC)' in text(payloads['v2-launch'])

    report = {
        'id': 831,
        'title': 'CoinEx ETH/BCH public range access and warmup limit',
        'coverage': [[831, 'Pending · May warmup bound and CoinEx v2 control failure verified',
                      'The published source needs more than 50 records. The reported May ETH/BCH market window spans at most 50 UTC-aligned four-hour candles including the unfinished candle. CoinEx v2 range queries returned the same HTTP 503 for May ETHBCH, May BTCUSDT and latest BTCUSDT. CoinEx introduced a dedicated Spot BBO subscription after the overlap, leaving historical depth or equivalent quote evidence necessary.']],
        'results': [],
        'metrics': [],
        'source': {'strategy_sha256': PIN, 'prior_report_sha256': digest(prior),
                   'market_keys': sorted(names), 'minimum_records': 51,
                   'binding': 'The active FMZ exchange object provides market and period. No specific venue or period is pinned.'},
        'diagnostic_warmup': {'first_possible_may_utc': datetime.fromisoformat('2023-05-01T00:00:00+00:00').isoformat(),
                              'provider_last_observed_trade_utc': market['trade_end_time'],
                              'complete_utc_four_hour_bars_max': historical_full_bars,
                              'utc_four_hour_bars_including_final_incomplete_max': historical_full_bars + 1,
                              'scope': 'A calendar upper bound from the previously sealed provider endpoints, not a count of retrieved candles. A four-hour-or-longer UTC-aligned preset needs pre-May warmup.'},
        'api_timeline': {'dedicated_v1_spot_bbo_subscription_added': '2024-02-01', 'v2_launched': '2024-03-07',
                         'v1_retired': '2024-09-25',
                         'scope': 'The 2024 release date is for the dedicated BBO channel. Native depth data could have supported top-of-book reconstruction earlier.'},
        'source_receipts': receipts,
        'remaining_evidence': 'A delivered May ETH/BCH archive with historical signed prints and matching depth or equivalent BBO. Confirm the intended preset and carry pre-May candle warmup when needed. The matching 503 controls leave the v2 market/retention outcome unresolved.',
    }
    data = (json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode()
    config.output.write_bytes(data)
    print(config.output.name, digest(data))


if __name__ == '__main__':
    main()

