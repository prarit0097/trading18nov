"""Bound the documented CoinAPI route using a public exchange catalog and controls."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from subprocess import run


CATALOG = 'https://www.coinapi.io/products/market-data-api/docs/metadata-tables/supported-exchanges/exchanges_C'
HISTORY = 'https://www.coinapi.io/products/market-data-api/docs/rest-api/metadata/symbols/exchange_id/history/get'
BOOKS = 'https://www.coinapi.io/products/market-data-api/docs/rest-api/order-book/orderbooks/symbol_id/history/get'
SAMPLES = 'https://www.coinapi.io/products/flat-files/docs/data-samples'
BOOK_SAMPLES = SAMPLES + '/limitbook'
API = 'https://rest.coinapi.io/v1'
QUERY = 'time_start=2021-04-15T03%3A59%3A56Z&time_end=2021-04-15T04%3A04%3A00Z&limit=3&limit_levels=5'
URLS = {'catalog': CATALOG, 'history-doc': HISTORY, 'snapshot-doc': BOOKS, 'sample-doc': SAMPLES,
        'coinex-symbol-history': f'{API}/symbols/COINEX/history',
        'coinbase-symbol-control': f'{API}/symbols/COINBASE/history',
        'ethbch-snapshot': f'{API}/orderbooks/COINEX_SPOT_ETH_BCH/history?{QUERY}',
        'bitstamp-snapshot-control': f'{API}/orderbooks/BITSTAMP_SPOT_BTC_USD/history?{QUERY}',
        'book-sample-doc':BOOK_SAMPLES}


class TableReader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        elif self.row is not None and tag in ('td', 'th'):
            self.cell = ''

    def handle_data(self, data):
        if self.cell is not None:
            self.cell += data

    def handle_endtag(self, tag):
        if tag in ('td', 'th') and self.cell is not None:
            self.row.append(self.cell.strip())
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.rows.append(self.row)
            self.row = None


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--capture', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    registry = root / 'coinapi831-captures.json'

    def capture(item):
        label, url = item
        target = root / (label+'.body')
        result = run(['curl', '--silent', '--show-error', '--max-time', '12', '--max-filesize', '2500000',
                      '--write-out', '%{http_code}', '--output', str(target), url], check=True, capture_output=True)
        data = target.read_bytes()
        return label, {'url':url, 'http':int(result.stdout), 'bytes':len(data), 'sha256':sha256(data).hexdigest()}

    if args.capture:
        with ThreadPoolExecutor(max_workers=4) as pool:
            receipts = dict(pool.map(capture, URLS.items()))
        registry.write_bytes((json.dumps(receipts, indent=2)+'\n').encode())
    else:
        receipts = json.loads(registry.read_bytes())
    blobs = {key:(root/(key+'.body')).read_bytes() for key in URLS}
    for key, data in blobs.items():
        row = receipts[key]
        assert row['url'] == URLS[key] and len(data) == row['bytes'] and sha256(data).hexdigest() == row['sha256']
    reader = TableReader()
    reader.feed(blobs['catalog'].decode())
    selected, = (row for row in reader.rows if row[0] == 'COINEX')
    assert selected[1]=='https://www.coinex.com/' and selected[2].startswith('2019-10-01')
    checks = {}
    for label in ('coinex-symbol-history','coinbase-symbol-control','ethbch-snapshot','bitstamp-snapshot-control'):
        body = json.loads(blobs[label])
        assert receipts[label]['http'] == 401 and isinstance(body,dict)
        assert 'key' in str(body).lower()
        checks[label] = {'http':401, 'rows':0, 'response':'CoinAPI requires provider authorization.'}
    assert len({receipts[label]['sha256'] for label in checks})==1
    sample_venues = sorted(set(re.findall(r'/E-([A-Z0-9-]+)/', blobs['book-sample-doc'].decode())))
    assert sample_venues == ['BINANCE','BINANCEOPT','BYBIT','COINBASE','OKEX']
    report = {'strategy_id':831, 'results':[],
              'coverage':[[831,'Pending · independent CoinAPI CoinEx catalogue verified',
                           'CoinAPI lists CoinEx at venue level from October 2019. Its historical symbol and book routes gave the same unauthenticated response as controls. Direct BCH-pair order-book coverage by symbol, source settings and settled fills remain unverified.']],
              'public_catalog_header':next(row for row in reader.rows if row[0].lower().replace(' ','_')=='exchange_id'),
              'public_catalog_coinex_row':selected, 'anonymous_responses':checks,
              'book_sample_venues_named':sample_venues,
              'window_applied_to_book_queries':'2021-04-15 03:59:56 UTC through 04:04 UTC brackets two successive original 120-second waits if orders are acknowledged immediately at the archived snapshot. The interval does not cover additional retries, later signals, or a fallback market sell wait.',
              'identifier_limit':'The ETH/BCH identifier is a candidate constructed from the documented naming scheme. Authorization responses establish no symbol existence or date coverage. The venue-level envelope cannot corroborate the first 2019 publication window.',
              'required_next_artifact':'The per-symbol historical metadata row and a dated sample of exchange-timestamped depth and prints after the initial snapshot, plus the original author timeframe/venue preset and exact order lifecycle, including any complete fill or cancellation.',
              'capture_receipts':receipts}
    raw = (json.dumps(report, indent=2, ensure_ascii=False)+'\n').encode()
    (root/'fmz-round115-831-coinapi-market-history-boundary.json').write_bytes(raw)
    print(sha256(raw).hexdigest(), selected, checks)


if __name__ == '__main__':
    main()
