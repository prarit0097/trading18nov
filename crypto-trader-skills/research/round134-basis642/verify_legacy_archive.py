import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ARCHIVE = 'https://tr.okx.com/api/v5/public/market-data-history'
CMC_ARCHIVE = 'https://web.archive.org/web/20200217141708id_/https://api.coinmarketcap.com/v2/ticker/'
SOURCE_SHA256 = '15796d64a8ac503d51cc215f13c64e8ac0201746b10817f1b7e3133625634f6f'
GZIP_SHA256 = 'ece69775bbe4fc9d0fbfff7723d1d7d3a620c6e125063daaa020413f9fc09d6f'
JSON_SHA256 = 'ef72922c6d8dc1a1a4e21de6f9cbc5455818ba280e89b3f1881a19580231be57'


def sha256(body):
    return hashlib.sha256(body).hexdigest()


def check_market(module, instrument_type, key, value):
    date = int(datetime(2020, 2, 17, tzinfo=timezone.utc).timestamp() * 1000)
    query = dict(module=module, instType=instrument_type, dateAggrType='daily', begin=date, end=date)
    query[key] = value
    url = ARCHIVE + '?' + urlencode(query)
    with urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=8) as response:
        status = response.status
        raw = response.read()
    payload = json.loads(raw)
    batches = payload.get('data', [])
    records = [record['filename'] for item in batches for group in item.get('details', [])
               for record in group.get('groupDetails', [])]
    return {'url': url, 'http_status': status, 'code': payload.get('code'), 'message': payload.get('msg'),
            'response_sha256': sha256(raw), 'group_count': len(batches), 'filenames': records}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('strategy_source', type=Path)
    parser.add_argument('retained_cmc_gzip', type=Path)
    args = parser.parse_args()
    strategy = args.strategy_source.read_bytes()
    raw = args.retained_cmc_gzip.read_bytes()
    decoded = gzip.decompress(raw)
    assert sha256(strategy) == SOURCE_SHA256 and sha256(raw) == GZIP_SHA256
    assert sha256(decoded) == JSON_SHA256
    assert b'https://api.coinmarketcap.com/v2/ticker/825/' in strategy
    assert b'o.data.quotes.USD.price' in strategy
    capture = json.loads(decoded, parse_float=Decimal)
    assert 'quotes' not in capture['data']
    tether = capture['data']['825']
    fx = tether['quotes']['USD']['price']
    assert fx == Decimal('0.9995858368')
    archive_time = datetime(2020, 2, 17, 14, 17, 8, tzinfo=timezone.utc)
    assert max(tether['last_updated'], capture['metadata']['timestamp']) <= int(archive_time.timestamp())
    market_queries = [(module, instrument_type, key, value)
                      for module in ('1', '6')
                      for instrument_type, key, value in (
                          ('SPOT', 'instIdList', 'BTC-USDT'), ('FUTURES', 'instFamilyList', 'BTC-USD'))]
    with ThreadPoolExecutor(max_workers=4) as executor:
        market = list(executor.map(lambda query: check_market(*query), market_queries))
    assert all(record['code'] == '0' and not record['filenames'] for record in market), market
    report = {
        'coverage': [[642, 'Pending · February legacy FX archive recovered',
                      'Recovered February 2020 native USDT/USD from a retained legacy full ticker. The original single-token parser and same-date OKX BTC spot and weekly trade/book inputs remain unavailable in the checked public archives. No scored replay.']],
        'results': [],
        'strategy': {'source_url': 'https://www.cnblogs.com/alinwo/p/10037351.html', 'source_sha256': SOURCE_SHA256,
                     'required_endpoint': 'https://api.coinmarketcap.com/v2/ticker/825/',
                     'required_json_path': 'data.quotes.USD.price', 'no_order_gate': '0.015'},
        'cmc_february_witness': {'archive_url': CMC_ARCHIVE, 'archive_capture_utc': archive_time.isoformat(),
                                 'payload_sha256': GZIP_SHA256, 'payload_bytes': len(raw),
                                 'decoded_sha256': JSON_SHA256, 'decoded_bytes': len(decoded),
                                 'json_path': 'data.825.quotes.USD.price', 'usdt_usd': str(fx),
                                 'asset_last_updated_utc': datetime.fromtimestamp(tether['last_updated'], timezone.utc).isoformat(),
                                 'metadata_timestamp_utc': datetime.fromtimestamp(capture['metadata']['timestamp'], timezone.utc).isoformat(),
                                 'source_parser_accepts_body_as_returned': False},
        'venue': {'official_catalogue': 'https://www.okx.com/historical-data', 'trade_module': '1', 'book_module': '6',
                  'contracts': ['BTC-USDT', 'BTC-USD-200221'], 'date': '2020-02-17', 'queries': market},
    }
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
