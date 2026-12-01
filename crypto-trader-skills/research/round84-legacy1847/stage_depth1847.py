"""Join the separately pinned L5 feed to the four already fixed windows."""
import csv
import gzip
import json
from pathlib import Path
import sys

from verify1847 import DEPTH_SHA, ROOT, digest


def stage(path):
    assert digest(path) == DEPTH_SHA
    packet = json.loads((ROOT/'inputs1847.json').read_bytes())
    with gzip.open(path, 'rt', encoding='ascii', newline='') as stream:
        for raw in csv.DictReader(stream):
            at, event = int(raw['local_timestamp']), int(raw['timestamp'])
            assert raw['symbol'] == 'BTCUSDT' and raw['exchange'] == 'binance' and event <= at
            if at > packet[-1]['end']:
                break
            for case in packet:
                if case['start']-10_000_000 <= at <= case['end']:
                    sides = [[(raw[f'{side}[{ix}].price'], raw[f'{side}[{ix}].amount']) for ix in range(5)]
                             for side in ('asks', 'bids')]
                    case['tape'].append([at, event, 'depth', *sides])
    for case in packet:
        case['tape'].sort(key=lambda event: (event[0], event[2]))
    (ROOT/'inputs-depth1847.json').write_bytes((json.dumps(packet, separators=(',', ':'))+'\n').encode())


if __name__ == '__main__':
    stage(Path(sys.argv[1]))
