from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import re
from urllib.parse import urlencode


ROOT = Path(__file__).resolve().parent
SITE = 'https://contractmarketcap.com'
VENUE = 'https://api.fmex.com/v2/market/indexes/'
WAYBACK = 'https://archive.org/wayback/available?'
FILES = {
    'contractmarketcap-home.html': SITE + '/',
    'details.html': SITE + '/contractpage.html?excode=fmex&scode=BTCUSD_P',
    'cmc-contractpage.js': SITE + '/dist/js/cmc/cmc-contractpage.js',
}
INDEXES = {
    'funding-8h.json': '.btcusdfr8h',
    'funding-8h-upper.json': '.BTCUSDFR8H',
    'funding-estimate.json': '.btcusdfr',
}


def get_row(source):
    candidates = list(re.finditer(r'\{"excode":"fmex","contract_code":"BTCUSD_P"', source))
    (candidate,) = candidates
    start = candidate.start()
    row, consumed = json.JSONDecoder().raw_decode(source[start:])
    return row, source[start:start+consumed].encode()


def main():
    parser = ArgumentParser()
    parser.add_argument('--evidence-dir', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, default=ROOT / 'fmex-r100-public-archive-boundary.json')
    args = parser.parse_args()
    evidence = args.evidence_dir
    details, encoded = get_row((evidence / 'details.html').read_text(encoding='utf-8'))
    homepage, _ = get_row((evidence / 'contractmarketcap-home.html').read_text(encoding='utf-8'))
    keys = ('updated_at', 'contract_settlement_index_symbol', 'contract_settlement_type',
            'contract_nominated_type', 'last_price', 'last_vol', 'best_bid_price',
            'best_ask_price', 'vol24h_contracts', 'open_interest', 'current_funding_rate')
    row = {key: details[key] for key in keys}
    assert row == {key: homepage[key] for key in keys}
    assert tuple(row.values()) == (1581384343, '.BTCUSD_SPOT', 'CASH', 'INVERSE',
                                    9766.5, 32, 9766.5, 9767, 31522305, 9661839, 0)
    stamp = datetime.fromtimestamp(row['updated_at'], timezone.utc).isoformat()
    js = (evidence / 'cmc-contractpage.js').read_text(encoding='utf-8')
    assert 'api.contractmarketcap.com/contractkline.html?excode=' in js
    assert 'api.contractmarketcap.com/contractmd.html?excode=' in js
    for name, suffix in INDEXES.items():
        endpoint = VENUE + suffix
        reply = json.loads((evidence / name).read_bytes())
        assert reply == {'url': endpoint, 'archived_snapshots': {}, 'timestamp': '20200930'}
        FILES[name] = WAYBACK + urlencode({'url': endpoint, 'timestamp': '20200930'})
    doc = {
        'strategy_ids': [10, 11, 358, 359],
        'results': [],
        'interpretation': 'The two pages reproduce one dated CoinIndex row. The snapshot is a third-party observation without trade direction, transaction order, funding-fixing timestamps, account orders, fees, mining rewards or credited balances. The zero displayed funding field does not establish zero settled funding.',
        'publisher_market_snapshot': row | {'updated_utc': stamp, 'detail_payload_row_sha256': sha256(encoded).hexdigest()},
        'bounded_capture': {
            'issuer_reference': 'https://web.archive.org/web/20200311155348id_/https://developer.fmex.com/zh.html',
            'issuer_reference_funding_fields': {'.btcusdfr8h': '8-hour funding index', '.btcusdfr': 'estimated funding index'},
            'observed_archive_availability': 'Each of three Wayback availability requests returned HTTP 200 and an empty archived_snapshots object.',
            'chart_transport': 'The documented FMEX detail and candle requests and the BitMEX detail control each hit a connection timeout in the bounded capture. This does not establish availability elsewhere.',
        },
        'source_receipts': {key: {'url': url, 'sha256': sha256((evidence / key).read_bytes()).hexdigest()}
                            for key, url in sorted(FILES.items())},
    }
    args.output.write_bytes((json.dumps(doc, indent=2) + '\n').encode())
    print(stamp, sha256(args.output.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()

