from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
URL = 'https://q.fmz.com/data/history'
FROM = 1581948960
TO = 1581949140
FX = Decimal('0.9995858368')
GATE = Decimal('0.015')
QUERIES = [
    ('spot-ticks', 'OKX', 'BTC_USDT', 1000),
    ('weekly-alias-ticks', 'Futures_OKX', 'BTC_USD.this_week', 1000),
    ('dated-weekly-ticks', 'Futures_OKX', 'BTC_USD.BTC-USD-200221', 1000),
    ('spot-candles', 'OKX', 'BTC_USDT', 60000),
    ('weekly-alias-candles', 'Futures_OKX', 'BTC_USD.this_week', 60000),
]


def get_case(query):
    label, venue, symbol, period = query
    params = dict(detail='true', round='true', feeder='local', event='feed', eid=venue,
                  depth=3, trades=int(period == 1000), custom=0, period=period, symbol=symbol)
    params.update({'from': FROM, 'to': TO})
    url = URL + '?' + urlencode(params)
    try:
        response = urlopen(Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=9)
    except HTTPError as error:
        response = error
    with response:
        raw = response.read(200001)
        status = response.status
    assert len(raw) <= 200000
    result = {'url': url, 'status': status, 'bytes': len(raw), 'sha256': sha256(raw).hexdigest()}
    if status != 200:
        error = raw.decode().strip()
        result['error'] = error.split(' in scope ', 1)[0]
        return label, result, []
    payload = json.loads(raw, parse_float=Decimal)
    detail = payload['detail']
    rows = payload['data']
    assert detail['eid'] == venue and detail['symbol'] == symbol
    result.update(schema=payload['schema'], rows=len(rows), alias=detail['alias'],
                  price_tick=str(detail['priceTick']))
    if rows:
        body_name = label + '.json'
        (ROOT / body_name).write_bytes(raw)
        result['archive_file'] = body_name
    return label, result, rows


def percent(ratio):
    return str((ratio * 100).quantize(Decimal('0.000001')))


def main():
    with ThreadPoolExecutor(max_workers=3) as pool:
        captured = {label: (receipt, rows) for label, receipt, rows in pool.map(get_case, QUERIES)}
    assert captured['spot-ticks'][0]['rows'] == 0
    assert [captured[key][0]['status'] for key in ('weekly-alias-ticks', 'dated-weekly-ticks')] == [500, 500]
    spot_meta, spot = captured['spot-candles']
    futures_meta, futures = captured['weekly-alias-candles']
    assert len(spot) == len(futures) == 4
    assert spot_meta['schema'] == futures_meta['schema'] == ['time', 'open', 'high', 'low', 'close', 'vol']
    spot_tick, futures_tick = [Decimal(meta['price_tick']) for meta in (spot_meta, futures_meta)]
    observations = []
    for spot_bar, futures_bar in zip(spot, futures):
        timestamp = spot_bar[0]
        assert timestamp == futures_bar[0]
        spot_close = spot_bar[4] * spot_tick
        futures_close = futures_bar[4] * futures_tick
        premium = futures_close / (spot_close * FX) - 1
        assert premium > GATE
        observations.append({'bar_timestamp_utc': datetime.fromtimestamp(timestamp / 1000, timezone.utc).isoformat(),
                             'spot_close_usdt': str(spot_close), 'weekly_family_close_usd': str(futures_close),
                             'conditional_premium_pct': percent(premium)})

    report = {
        'schema_version': 1, 'round': 136,
        'coverage': [[642, 'Pending · February FMZ weekly-family candle premium verified',
                      'Four matching FMZ spot and weekly-family minute candles imply a premium above 1.5% using archived full-ticker FX. Spot tick rows were empty and weekly tick lookups failed. The dated weekly contract identity, original USD helper response and executable lifecycle remain unverified.']],
        'results': [],
        'source': 'https://www.cnblogs.com/alinwo/p/10037351.html',
        'fmz_data_docs': 'https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching',
        'fx_witness': {'url': 'https://web.archive.org/web/20200217141708id_/https://api.coinmarketcap.com/v2/ticker/',
                       'captured_utc': '2020-02-17T14:17:08Z', 'usd_per_usdt': str(FX),
                       'scope': 'Legacy full ticker. The original code requires a single-token /825/ response. The February capture is used solely to illustrate sensitivity in a narrow window.'},
        'requested_utc': ['2020-02-17T14:16:00Z', '2020-02-17T14:19:00Z'],
        'quote_receipts': {label: receipt for label, (receipt, _) in captured.items()},
        'conditional_candle_arithmetic': observations,
        'formula': 'Futures close in USD / (spot close in USDT * recovered USD per USDT) - 1',
        'gate_pct': percent(GATE),
        'scope': 'The 14:16 candle timestamp precedes capture of the FX witness, and later observations have no repeated FX observations. The OHLC payload gives an unverified 2026 contract alias for the historical weekly family, with no date-specific contract attribution or depth. Candle arithmetic gives no source-time executable entry or settled P&L.'
    }
    report_path = ROOT / 'round136-642-hosted-february-boundary.json'
    report_path.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8', newline='\n')
    print(report_path.name, sha256(report_path.read_bytes()).hexdigest())


if __name__ == '__main__':
    main()
