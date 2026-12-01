"""Run all in-day one-hour sessions against the Round 80 pinned offline host."""
import asyncio
from bisect import bisect_left, bisect_right
from hashlib import sha256
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
R80 = ROOT.parent.parent / 'round80' / 'avellaneda5991'
sys.dont_write_bytecode = True
sys.path.insert(0, str(R80))
import replay5991 as runtime


def prepare_tapes():
    paths = [
        (runtime.OLDER / 'ETHBTC-quotes-2021-11-01.csv.gz', 'top'),
        (runtime.OLDER / 'ETHBTC-trades-2021-11-01.csv.gz', 'print'),
        (R80 / 'ETHBTC-book5-2021-11-01.csv.gz', 'depth'),
    ]
    prepared = []
    for path, kind in paths:
        rows = [(stamp, kind, event, row) for stamp, event, row in runtime.read_tape(path, 'ETHBTC')]
        assert all(a[0] <= b[0] for a, b in zip(rows, rows[1:])), path.name
        prepared.append((rows, [row[0] for row in rows]))
    return prepared


async def run(hours):
    tapes = prepare_tapes()

    def select_tapes():
        for rows, received_times in tapes:
            first = bisect_left(received_times, (runtime.START - 603) * runtime.US)
            last = bisect_right(received_times, runtime.NATIVE_CLEANUP_END * runtime.US)
            yield from rows[max(0, first - 1):last]

    runtime.warm_inputs = select_tapes
    summary = []
    for hour in hours:
        runtime.START = runtime.DAY + hour * 3600
        runtime.END = runtime.START + 3600
        runtime.NATIVE_CLEANUP_END = runtime.END + 61
        try:
            receipt = await runtime.replay()
        except (AssertionError, ArithmeticError, ValueError) as error:
            summary.append({'hour': hour, 'error': repr(error)})
            print(summary[-1], flush=True)
            continue
        raw = (json.dumps(receipt, indent=2, default=str) + '\n').encode()
        (ROOT / f'hour-{hour:02}.json').write_bytes(raw)
        summary.append({
            'hour': hour, 'sha256': sha256(raw).hexdigest(), 'status': receipt['status'],
            'fills': len(receipt['fills']), 'orders_open': len(receipt['outstanding_orders']),
            'inventory_eth': receipt['inventory_delta_eth'], 'gross_btc': receipt['gross_cash_delta_btc'],
            'fees_btc': receipt['fee_cost_btc'], 'clock_ticks': receipt['clock_ticks'],
        })
        print(summary[-1], flush=True)
    (ROOT / 'scan5991.json').write_text(json.dumps(summary, indent=2, default=str) + '\n', encoding='utf-8')


if __name__ == '__main__':
    hours = [int(h) for h in sys.argv[1:]] or list(range(1, 23))
    asyncio.run(run(hours))
