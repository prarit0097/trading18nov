import csv
import gzip
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DATE = '2026-09-01'
S = 1_000_000


def main():
    data = json.loads((ROOT / f'{DATE}-screen5986.json').read_bytes())
    witness = data['candidates'][0]
    model_submit = witness['through_print'][0] + data['modeled_order_and_cancel_latency_us']
    size = Decimal(str(witness['maker_order']['base_amount']))
    bins = []
    with gzip.open(ROOT / f'{DATE}-binance-book.csv.gz', 'rt', newline='') as frozen:
        reader = csv.DictReader(frozen)
        for row in reader:
            if int(row['local_timestamp']) > model_submit + 10 * S:
                break
            if abs(int(row['timestamp']) - model_submit) < S:
                bins.append(row)
    prior = max((r for r in bins if int(r['timestamp']) <= model_submit), key=lambda r: int(r['timestamp']))
    next_book = min((r for r in bins if int(r['timestamp']) >= model_submit), key=lambda r: int(r['timestamp']))
    selected = int(next_book['timestamp'])
    assert 0 <= selected - model_submit <= 150_000
    assert Decimal(next_book['bids[0].amount']) >= size
    parsed_depth, native_tickers = [], []
    with gzip.open(ROOT / 'native-binance-quote786.jsonl.gz', 'rt') as frozen:
        for line in frozen:
            if not line.strip():
                continue
            recv, raw = line.split(' ', 1)
            msg = json.loads(raw)
            payload = msg['data']
            if msg['stream'] == 'btcusdt@depth@100ms' and payload['E'] in {selected, int(prior['timestamp'])}:
                parsed_depth.append({'receipt': recv, 'event': payload['E'], 'first_seq': payload['U'], 'last_seq': payload['u']})
            elif msg['stream'] == 'btcusdt@bookTicker' and abs(int(datetime.fromisoformat(recv).timestamp() * S) - selected) <= 2 * S:
                native_tickers.append({'receipt': recv, 'seq': payload['u'], 'bid': payload['b'], 'bid_amount': payload['B'],
                                       'ask': payload['a'], 'ask_amount': payload['A']})
    depth = next(ev for ev in parsed_depth if ev['event'] == selected)
    previous_depth = next(ev for ev in parsed_depth if ev['event'] == int(prior['timestamp']))
    assert previous_depth['last_seq'] + 1 == depth['first_seq']
    ticker = max((row for row in native_tickers if depth['first_seq'] <= row['seq'] <= depth['last_seq']), key=lambda row: row['seq'])
    for key in ('bid', 'ask'):
        assert Decimal(ticker[key]) == Decimal(next_book[f'{key}s[0].price'])
        assert Decimal(ticker[key + '_amount']) == Decimal(next_book[f'{key}s[0].amount'])

    adverse = []
    with gzip.open(ROOT / f'{DATE}-binance-trades.csv.gz', 'rt', newline='') as frozen:
        for row in csv.DictReader(frozen):
            if int(row['local_timestamp']) > selected + 10 * S:
                break
            stamp = int(row['timestamp'])
            if int(prior['timestamp']) < stamp <= model_submit and row['side'] == 'sell' and Decimal(row['price']) < Decimal(prior['bids[0].price']):
                adverse.append(row)
    assert adverse and min(int(r['timestamp']) for r in adverse) < model_submit
    decision = {'scope': 'Simulator fills a dispatched market order on the first Binance exchange-timestamped reconstructed depth event at or after the fixed 25 ms minimum order delay, with at most 150 ms extra. This event grid does not claim exact private matching inside the previous 100 ms batch.',
                'market_submitted_us': witness['through_print'][0], 'earliest_fill_eligible_us': model_submit,
                'first_matching_event_us': selected, 'event_delay_from_min_arrival_us': selected - model_submit,
                'rejected_receipt_only_model_bid': witness['hedge_price'],
                'previous_depth': previous_depth, 'previous_depth_bid': prior['bids[0].price'],
                'signed_prints_below_previous_bid_before_min_arrival': len(adverse),
                'direct_trade_witness': min(adverse, key=lambda row: Decimal(row['price'])),
                'matched_depth_native': depth, 'matched_book_ticker_native': ticker,
                'matched_snapshot': next_book, 'matched_base_qty': str(size)}
    (ROOT / 'venue_execution5986.json').write_text(json.dumps(decision, indent=2) + '\n', encoding='utf-8')
    print(f'Found native bid {ticker["bid"]} x {ticker["bid_amount"]} at {selected}. {len(adverse)} trades invalidate the previous bid.')


if __name__ == '__main__':
    main()
