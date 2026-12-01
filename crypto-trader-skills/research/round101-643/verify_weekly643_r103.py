from argparse import ArgumentParser
import csv
from datetime import datetime, timedelta, timezone
import gzip
from hashlib import file_digest
import json
from pathlib import Path
import re

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parent
SOURCE_HASH = '125808d890147d2898263d46fad0377c607d135dd6ebe27b463c72b6ed0bce47'
DOC_URL = 'https://www.fmz.com/bbs-topic/5447'
HOUR_US = 3_600_000_000
DATE = '2020-06-01'
EXPIRIES = {'this_week': '200605', 'next_week': '200612', 'quarter': '200626'}


def sha(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def utc(micros):
    return datetime.fromtimestamp(micros/1_000_000, timezone.utc).isoformat()


def trades(path, symbol):
    buckets = set()
    with gzip.open(path, 'rt', newline='', encoding='ascii') as file:
        rows = csv.reader(file)
        head = next(rows)
        exchange, instrument, event, local = map(head.index, ('exchange', 'symbol', 'timestamp', 'local_timestamp'))
        count = 0
        for row in rows:
            assert row[exchange] == 'okex-futures' and row[instrument] == symbol
            recv, ts = int(row[local]), int(row[event])
            assert ts <= recv
            if not count:
                first = recv
            buckets.add(ts // HOUR_US)
            count += 1
    return count, first, recv, buckets


def main():
    parser = ArgumentParser()
    parser.add_argument('--archives', type=Path, required=True)
    parser.add_argument('--legacy', type=Path, required=True)
    parser.add_argument('--doc', type=Path, default=ROOT / 'fmz-records-doc.html')
    parser.add_argument('--output', type=Path, default=ROOT / 'nonpine-round103-643-okex-post-warmup-boundary.json')
    args = parser.parse_args()

    source = args.legacy / '643.md'
    assert sha(source) == SOURCE_HASH
    raw = source.read_text(encoding='utf-8')
    gates = re.findall(r'exchange.GetRecords,PERIOD_H1\);\s*if \((\w+)_records.length<=50\)', raw)
    assert gates == ['tw', 'nw', 'qt']
    assert raw.index('var position=_C(exchange.GetPosition);') > raw.index('qt_records.length<=50')
    for name in ('price_n', 'num_n', 'minestbuy', 'price_step', 'contract_min'):
        contents = re.search(r'var '+name+r'=\{([^}]+)\}', raw).group(1)
        assert contents.split(':')[0] == 'Futures_OKCoin_BSV_USD' and ',' not in contents
    assert "ok_future_target='bsv'" in raw and 'account.Info.info[ok_future_target]' in raw
    assert '$.set_params(' in raw and '$.retry_get_account(' in raw and '$.perform_limited_order(' in raw
    assert len(re.findall(r'if \(dealamount>0\)', raw)) >= 6

    catalog = args.legacy / 'tardis-catalog-archived.json'
    listings = {x['id']: x for x in json.loads(catalog.read_bytes())['datasets']['symbols']}
    staged = args.archives / 'stage-receipt.json'
    previous = json.loads(staged.read_bytes())['archives']
    day = datetime.fromisoformat(DATE + 'T00:00:00+00:00')
    start_us = int(day.timestamp()*1_000_000)
    archives = {}
    for coin in ('BTC', 'ETH'):
        for role, expiry in EXPIRIES.items():
            symbol = coin + '-USD-' + expiry
            catalog_row = listings[symbol]
            first_day = datetime.fromisoformat(catalog_row['availableSince'])
            assert first_day <= day - timedelta(hours=51) and catalog_row['availableTo'] > DATE
            tape_file, book_file = symbol + '.csv.gz', symbol + '-quotes.csv.gz'
            tape, book = [args.archives / name for name in (tape_file, book_file)]
            for file in (tape, book):
                assert sha(file) == previous[file.name]['sha256']
                assert f'/2020/06/01/{symbol}' in previous[file.name]['url']
            count, first, last, buckets = trades(tape, symbol)
            assert (count, first, last) == tuple(previous[tape_file][key] for key in ('rows', 'first_received', 'last_received'))
            assert buckets == set(range(start_us // HOUR_US, start_us // HOUR_US + 24))
            assert first // HOUR_US == start_us // HOUR_US and last // HOUR_US == start_us // HOUR_US + 23
            with gzip.open(book, 'rt', newline='', encoding='ascii') as f:
                quote = next(csv.DictReader(f))
            assert quote['symbol'] == symbol and quote['exchange'] == 'okex-futures'
            assert int(quote['local_timestamp']) == previous[book_file]['first_received']
            archives[symbol] = {'role': role, 'catalog_available_since': catalog_row['availableSince'],
                                'tape': previous[tape_file], 'quotes': previous[book_file],
                                'observed_first_trade_receive_utc': utc(first), 'observed_last_trade_receive_utc': utc(last),
                                'staged_nonempty_exchange_h1_hours': len(buckets)}

    document = ' '.join(BeautifulSoup(args.doc.read_bytes(), 'html.parser').stripped_strings)
    assert 'The first 1000 K-line bars at the starting moment of the backtesting period' in document
    assert 'maximum amount of data that can be acquired by the K-line interface of the exchange' in document
    report = {
        'id': 643,
        'title': 'OKEx 2020-06-01 exact weekly hedge feed and missing backfill',
        'coverage': [[643, 'Pending · post-roll BTC and ETH archive trio present with startup bars absent',
                      'Previously staged June 1, 2020 market files contain quotes and trades for both exact inverse weekly pairs and quarters. Each file has 24 occupied UTC trade hours, while the source needs 51 candles on all three legs before the position/close path. FMZ documents historical K-line prefetch in simulation, but these files provide no preceding history. The source’s BSV-only helper configuration and original template remain unresolved for BTC and ETH.']],
        'results': [],
        'metrics': [],
        'exact_venues': archives,
        'source_sha256': SOURCE_HASH,
        'prior_archive_manifest_sha256': sha(staged),
        'tardis_catalog_sha256': sha(catalog),
        'getrecords_reference': {'url': DOC_URL, 'sha256': sha(args.doc),
                                 'scope': 'FMZ documentation describes simulation prefetch and a separate live venue capacity. It does not supply exact 2020 alias records or establish the run-time response of this author’s helper.'},
        'date_and_gate': {'date': DATE, 'strict_minimum_h1_bars_per_role_in_source': 51,
                          'maximum_staged_trade_buckets_per_role': 24,
                          'bars_missing_even_after_consuming_full_staged_day': 27,
                          'next_candidate_warmup_start_utc': (day - timedelta(hours=51)).isoformat(),
                          'scope': 'All six contracts were present in the provider catalog by this warmup start. It is a request target for 51 completed H1 bars before June 1 00:00 UTC, not evidence of historical bars or a confirmed execution.'},
        'remaining_evidence': 'Retrieve or verify preceding contract-specific H1 bars, native BTC or ETH account and sizing configuration, and the authored template. The generic simulator cannot supply the missing template return and routing semantics.',
    }
    args.output.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode())
    print(args.output.name, sha(args.output))


if __name__ == '__main__':
    main()

