"""Reuse the exact Round113 source replay with a fixed AXS timing/fee grid."""
from argparse import ArgumentParser
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, required=True)
    parser.add_argument('--research-root', type=Path, required=True)
    args = parser.parse_args()
    previous = args.research_root / 'round113/ghost-next/verify_ghost4547_reversal.py'
    raw = previous.read_bytes()
    source_hash = sha256(raw).hexdigest()
    assert source_hash == '1fb6025a25c25cd76debf72e4c60ba49167f0e29656236d48df076567ac4c9fb'
    source = raw.decode().replace('\r\n', '\n')
    for line in (
        'assert short_chain["applied_native_depth_updates"]==46_193',
        'assert [x["conditional_base_quantity"] for x in adapter.orders]==[20,20,21,21]',
        'assert [x["conditional_price"] for x in adapter.orders]==list(map(D,("23.86","22.99","22.99","22.76")))',
        'assert [x["position_after_axs"] for x in adapter.orders]==[20,0,-21,0]',
        'assert long_close["wallet_after"]==D(previous["conditional_axs_long_close"]["end_equity_usdt"])',
        'assert short_net==D("4.44570") and combined_net==D("-13.32910")',
        'assert short_close["wallet_after"]==D("986.67090")',
    ):
        assert source.count(line) == 1
        source = source.replace(line, 'pass')
    source = source.split('    payload=(json.dumps(report,', 1)[0] + '    return report\n'
    scope = {'__file__': str(previous), '__name__': 'adjusted_witness'}
    exec(compile(source, previous.name, 'exec'), scope)
    scope['native_slices'] = lru_cache(maxsize=None)(scope['native_slices'])
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(args.research_root / 'round112/ghost4547'))
    import verify_ghost4547_native_book as old
    old.read_native = lru_cache(maxsize=None)(old.read_native)
    raw_book = old.book_at
    feeds = {}

    @lru_cache(maxsize=None)
    def books(feed_id, poll):
        return raw_book(feeds[feed_id], poll)

    def book_at(events, poll):
        feeds[id(events)] = events
        return books(id(events), poll)

    old.book_at = book_at
    observations = []
    strategy_args = [str(previous), '--repo', str(args.repo), '--research-root', str(args.research_root)]
    for scan_ms, route_ms, fee_bps in product((5000, 15000, 30000), (25, 40, 100), (0, 4, 8)):
        row = dict(scanner_delay_ms=scan_ms, route_ms=route_ms, scenario_fee_bps=fee_bps)
        scope.update(SCAN=scan_ms, ROUTE=route_ms, FEE=Decimal(fee_bps)/10000)
        sys.argv = strategy_args
        try:
            replay = scope['main']()
        except (AssertionError, ValueError) as exc:
            frame = exc.__traceback__
            while frame.tb_next:
                frame = frame.tb_next
            line = frame.tb_lineno
            file = Path(frame.tb_frame.f_code.co_filename).name
            detail = source.splitlines()[line-1].strip() if file == previous.name else str(exc)
            row.update(witness=False, check={'file': file, 'line': line, 'detail': detail})
        else:
            orders = replay['marketable_order_witnesses']
            assert [order['position_after_axs'] == 0 for order in orders] == [False, True, False, True]
            row.update(witness=True, prices=[order['conditional_price'] for order in orders],
                       quantities=[order['conditional_base_quantity'] for order in orders],
                       minimum_displayed_sizes=[order['minimum_displayed_size'] for order in orders],
                       short=replay['conditional_short'], combined=replay['conditional_combined'])
        observations.append(row)
    baseline = [x for x in observations if (x['scanner_delay_ms'], x['route_ms'], x['scenario_fee_bps']) == (15000, 40, 4)]
    assert baseline[0]['combined']['net_usdt'] == Decimal('-13.3291')
    assert baseline[0]['short']['net_usdt'] == Decimal('4.4457')
    report = {'strategy_id':4547, 'source_replay_sha256':source_hash,
              'scope':'Conditional AXS execution against cached native displayed size. Zero acknowledgement lag beyond venue arrival. Fee grid is sensitivity, with dated 4 bps as baseline. Venue admission, FMZ deployment clock, actual fills and SUSHI are unverified.',
              'observations':observations}
    payload = (json.dumps(report, default=str, indent=2) + '\n').encode()
    Path(__file__).with_name('fmz-native-round114-4547-axs-timing-fees.json').write_bytes(payload)
    print(len(observations), sum(row['witness'] for row in observations), sha256(payload).hexdigest())
    print([(row['scanner_delay_ms'], row['route_ms'], row['scenario_fee_bps'],
            str(row['combined']['net_usdt']) if row['witness'] else row['check']['detail'])
           for row in observations])


if __name__ == '__main__':
    main()
