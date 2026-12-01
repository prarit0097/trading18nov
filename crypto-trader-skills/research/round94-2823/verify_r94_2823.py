from argparse import ArgumentParser
from csv import reader
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import file_digest, sha256
from io import TextIOWrapper
import json
from pathlib import Path
import re
from zipfile import ZipFile

from bs4 import BeautifulSoup


HERE = Path(__file__).resolve().parent
R89 = HERE.parents[1] / 'round89/rsi2823'
R85 = HERE.parents[1] / 'round85/rsi2823/public'
R90 = HERE.parents[1] / 'round90/envelope5004'
STRATEGY = 'https://www.fmz.com/strategy/430974'
IMAGE = '/upload/asset/18285e488624cd6f8d5.png'
BINANCE = 'https://data.binance.vision/data/futures/um/daily/'
CDX = 'https://web.archive.org/cdx/search/cdx?url=www.fmz.com/strategy/430974&output=json'
CAPTURE_TIMES = ('20231210072155', '20240528165532', '20241212165430', '20250426080626')
DIFF_FIELDS = ('grouptime', 'riskPerc', 'riskSize', 'riskCntr')
D = Decimal


def digest(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def csv_rows(path):
    with ZipFile(path) as archive:
        with archive.open(archive.namelist()[0]) as handle:
            for row in reader(TextIOWrapper(handle, encoding='utf-8')):
                if row[0].isdigit():
                    yield row


def normalize(text):
    return '\n'.join(line.rstrip() for line in text.splitlines()).strip()


def archives():
    manifest = json.loads((HERE / 'cdx.html').read_text(encoding='utf-8'))
    assert tuple(item[1] for item in manifest[1:]) == CAPTURE_TIMES
    path = R89 / 'source2823.md'
    assert digest(path) == '61940c7b13cc82627c6f5da3063ad9c4233e6280ef0e688265b49d805ef2fee0'
    document = path.read_text(encoding='utf-8')
    start = document.index('/*backtest')
    pinned = normalize(document[start:document.index('```', start)])
    sources = []
    attachment = re.compile(r'\b(download|attachment|trade.?log|trade.?history|order.?export|closed.?trades?|ledger)\b|\.(?:csv|json|zip|xlsx)(?:$|\?)', re.I)
    for _, stamp, url, mime, status, cdx_digest, cdx_size in manifest[1:]:
        assert status == '200' and mime == 'text/html' and url == STRATEGY
        path = HERE / f'fmz-{stamp}.html'
        soup = BeautifulSoup(path.read_bytes(), 'html.parser')
        code, = soup.select('pre')
        text = normalize(code.get_text())
        diffs = [(a, b) for a, b in zip(pinned.splitlines(), text.splitlines(), strict=True) if a != b]
        assert tuple(a.split()[0] for a, _ in diffs) == DIFF_FIELDS
        assert all('?' in a and '🇪' not in a for a, _ in diffs)
        for a, b in diffs:
            pinned_labels = re.findall("'([^']*)'", a)
            recovered_labels = re.findall("'([^']*)'", b)
            assert len(pinned_labels) == len(recovered_labels)
            overlay = b.replace(recovered_labels[0], pinned_labels[0], 1)
            assert a == overlay
        image_urls = [node.get('src') for node in soup.select('img') if str(node.get('src')).startswith('/upload/asset/')]
        assert IMAGE in image_urls
        links = sorted({str(a['href']) for a in soup.select('a[href]') if attachment.search(str(a['href']) + ' ' + a.get_text(' ', strip=True))})
        assert links == []
        sources.append({'time': stamp, 'url': f'https://web.archive.org/web/{stamp}id_/{STRATEGY}',
                        'document_sha256': digest(path), 'cdx_digest': cdx_digest, 'cdx_length': int(cdx_size),
                        'normalized_source_sha256': sha256(text.encode()).hexdigest(), 'png': 'https://www.fmz.com' + IMAGE,
                        'visible_ledger_or_download_links_found': links, 'upload_asset_references': image_urls})
    assert len({item['normalized_source_sha256'] for item in sources}) == 1
    assert sources[0]['normalized_source_sha256'] == 'ae68b26890ec3cda2a060e9ef283dbbbef558f362bdc8fd1a68945ba650f244a'
    assert re.search(r'initial_capital\s+=\s+10000', pinned)
    assert 'strategy.initial_capital = 50000' in pinned and 'slippage          = 1' in pinned
    assert 'commission_value  = 0.025' in pinned
    assert "strategy.exit (\"exit1\", from_entry=\"Long\"" in pinned
    assert "strategy.exit (\"exit1\", from_entry=\"Short\"" in pinned
    return sources


def milliseconds(iso):
    return int(datetime.fromisoformat(iso).timestamp() * 1000)


def market():
    prior_file = R89 / 'fmz-native-round89-2823-clock-funding.json'
    previous = json.loads(prior_file.read_text(encoding='utf-8'))
    panel = previous['original_publisher_provenance']['native_snapshot']
    current = previous['native_dates_and_cash_models']['native_cohorts'][-1]
    assert current['direction'] == 'long' and current['entry_date_bucket_utc'] == '2023-10-23'
    assert digest(R89 / 'publisher2823.png') == previous['original_publisher_provenance']['image_sha256']
    qty = D(current['quantity_from_label'])
    margin = D(panel['display_current_margin_usdt'])
    opened = D(panel['display_open_position_pnl_usdt'])
    entry = 10 * margin / qty
    mark = entry + opened / qty
    assert qty == D('.464') and entry == D('29981.401') and mark == D('34290.3')
    t_entry = milliseconds('2023-10-23T00:00:00+00:00')
    t_mark = milliseconds('2023-10-31T16:00:00+00:00')
    site = (
        (R90 / 'tapes/BTCUSDT-aggTrades-2023-10-23.zip', 'aggTrades', '5658fbec2645d773f5188b99476acda222bd253c3807ef7cd6666d99102d011b'),
        (HERE / 'tapes/BTCUSDT-bookTicker-2023-10-23.zip', 'bookTicker', 'a42b8c6ff23e24fd1296e01068e671954cb1be4494b3c2b1c97ee53f27fc5d10'),
        (HERE / 'tapes/BTCUSDT-aggTrades-2023-10-31.zip', 'aggTrades', 'aec506a639298643c69e7268053a161079eda29db1a0931f88e1ed9ad58062c6'),
    )
    receipts = []
    for path, part, expected in site:
        assert digest(path) == expected
        url = BINANCE + f'{part}/BTCUSDT/{path.name}'
        receipts.append({'archive': path.name, 'url': url, 'checksum_url': url + '.CHECKSUM', 'sha256': expected})
    trade, quote, later_trade = [p for p, _, _ in site]
    first_entry = next(row for row in csv_rows(trade) if int(row[5]) >= t_entry)
    first_aggressive_buy = next(row for row in csv_rows(trade) if int(row[5]) >= t_entry and row[6] == 'false')
    first_ask = next(row for row in csv_rows(quote) if min(int(row[5]), int(row[6])) > t_entry and D(row[4]) >= qty)
    first_mark = next(row for row in csv_rows(later_trade) if int(row[5]) >= t_mark)
    hourly = R85 / 'BTCUSDT-1h-2023-10.zip'
    expected_hour = (hourly.with_suffix('.zip.CHECKSUM')).read_text().split()[0]
    assert digest(hourly) == expected_hour == 'bbf0ef273c80f696ed9eb129a257812162487486692f124b9631ec38a924f6ae'
    hour_open = {int(row[0]): D(row[1]) for row in csv_rows(hourly)}
    hour = 'https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/1h/' + hourly.name
    receipts.append({'archive': hourly.name, 'url': hour, 'checksum_url': hour + '.CHECKSUM', 'sha256': expected_hour})
    assert t_entry == int(first_entry[5]) and first_entry[6] == 'true' and D(first_entry[1]) == hour_open[t_entry] == D('29981.4')
    assert int(first_aggressive_buy[5]) - t_entry == 20 and D(first_aggressive_buy[1]) == D('29981.5')
    assert int(first_ask[5]) - t_entry == 2 and int(first_ask[6]) - t_entry == 7
    assert D(first_ask[3]) == D('29981.5') and D(first_ask[4]) == D('5.515')
    assert int(first_mark[5]) - t_mark == 544 and D(first_mark[1]) == hour_open[t_mark] == mark
    return {'prior_native_report_sha256': digest(prior_file), 'native_snapshot_sha256': digest(R89 / 'publisher2823.png'),
            'archived_market_receipts': receipts, 'conditional_10x_position_base_btc': str(qty),
            'conditional_native_entry_usdt': str(entry), 'native_entry_offset_from_signed_open': str(entry - D(first_entry[1])),
            'observed_first_entry_window_trade': first_entry, 'observed_first_aggressive_buy': first_aggressive_buy,
            'first_strictly_causal_sufficient_ask': first_ask, 'counterfactual_ask_minus_native_fill': str(D(first_ask[3]) - entry),
            'counterfactual_lot_price_difference_usdt': str(qty * (D(first_ask[3]) - entry)),
            'conditional_native_valuation_usdt': str(mark), 'observed_first_valuation_window_trade': first_mark,
            'entry_clock_utc': datetime.fromtimestamp(t_entry / 1000, timezone.utc).isoformat(),
            'valuation_clock_utc': datetime.fromtimestamp(t_mark / 1000, timezone.utc).isoformat(),
            'scope': 'The 10x formula, signed market prints and executable quote bound the terminal open exposure. They do not reveal the original order log or complete that position.'}


def main():
    args = ArgumentParser(description='Verify FMZ #2823 public source captures and terminal BTC archive evidence.')
    args.add_argument('--output', type=Path, default=HERE / 'fmz-native-round94-2823-archive-terminal-quote.json')
    target = args.parse_args().output
    reports = archives()
    terminal = market()
    final = {
        'schema_version': 1, 'strategy_id': 2823, 'title': 'RSI and SuperTrend Based Dual Direction Trading Strategy',
        'coverage': [{
            'id': 2823,
            'status': 'Pending - four archived Pine versions and terminal BTC quote verified; native closed ledger unresolved',
            'reason': 'Four public FMZ HTML captures reproduce the pinned executable Pine with only display-label changes, and contain the same native chart without an order ledger. The final 0.464 BTC long matches a conditional 29,981.401 USDT simulator fill and 34,290.30 USDT valuation; signed USD-M tape and the first 5.515 BTC executable ask at 29,981.50 identify the synthetic/venue distinction. Earlier 4D and repeated partial-exit clocks still need a native ledger or independently calibrated causal replay.',
            'workbook_action': 'retain_pending', 'selected_for_backtest': True}],
        'results': [],
        'metrics': {'public_full_source_captures': len(reports), 'qualifying_closed_trade_metrics': 0,
                    'native_terminal_open_positions': 1},
        'publisher_archive_index': CDX,
        'publisher_html': reports,
        'pinned_difference_fields_display_labels_only': DIFF_FIELDS,
        'terminal_open_position_diagnostic': terminal,
        'remaining_requirement': 'Recover exchange/order/partial details or reproduce the original timeframe, same-ID order amendment and native fill model sufficiently to verify independent closed BTC/ETH executions and after-fee P&L. The terminal quote witness alone does not close the position.',
        'references': [STRATEGY, CDX, 'https://www.fmz.com/doc/9293',
                       'https://www.fmz.com/user-guide/backtesting-system/backtest-configuration-and-saving',
                       'https://www.tradingview.com/pine-script-docs/v5/faq/other-data-and-timeframes/']}
    target.write_bytes((json.dumps(final, indent=2, ensure_ascii=False) + '\n').encode())
    print('Confirmed four full archived sources with identical normalized executable content, and terminal entry/valuation against checked Binance archives.')
    print(f'{target.name}: {digest(target)}')


if __name__ == '__main__':
    main()
