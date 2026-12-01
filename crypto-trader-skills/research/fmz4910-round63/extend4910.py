"""Recover full official crossing depth at precisely identified order clocks."""

import gzip
import json
import tarfile
from datetime import UTC, datetime
from pathlib import Path

from stage4910 import SYMBOL, integer, sha

ROOT = Path(__file__).resolve().parent


def read_full(file, times):
    records = {}
    with tarfile.open(file, 'r|gz') as archive:
        for member in archive:
            if not member.name.startswith(SYMBOL + '-'):
                continue
            with archive.extractfile(member) as stream:
                status = [{}, {}]
                ts = None
                cursor = 0

                def freeze(wanted):
                    assert ts is not None and ts <= wanted
                    bid, ask = sorted(status[0].items(), reverse=True), sorted(status[1].items())
                    assert bid and ask and bid[0][0] < ask[0][0]
                    records[str(wanted)] = [ts, bid, ask]

                for raw in stream:
                    row = json.loads(raw)
                    t = int(row['ts'])
                    assert row['instId'] == SYMBOL and (ts is None or t >= ts)
                    while cursor < len(times) and times[cursor] < t:
                        freeze(times[cursor])
                        cursor += 1
                    if cursor == len(times):
                        break
                    if row['action'] == 'snapshot':
                        status = [{}, {}]
                    else:
                        assert row['action'] == 'update' and ts is not None
                    for ladder, key in zip(status, ['bids', 'asks'], strict=True):
                        for price, raw_size, _ in row[key]:
                            p, q = integer(price, 100), integer(raw_size, 1)
                            if q:
                                ladder[p] = q
                            else:
                                ladder.pop(p, None)
                    ts = t
            break
    assert len(records) == len(times)
    return records


if __name__ == '__main__':
    receipt = json.loads(gzip.decompress((ROOT / 'receipt4910.json.gz').read_bytes()))
    samples = sorted({r['required'][0] for r in receipt['results'] if r['required']})
    p = ROOT / 'deep4910.json'
    output = json.loads(p.read_bytes()) if p.exists() else {}
    assert samples and all(str(t) not in output for t in samples)
    dates = {datetime.fromtimestamp(t / 1000, UTC).day for t in samples}
    for day in sorted(dates):
        filename = ROOT / f'depth-{day}.tar.gz'
        out = read_full(filename, [t for t in samples if datetime.fromtimestamp(t / 1000, UTC).day == day])
        output.update(out)
        print(day, sha(filename), [(k, [len(r) for r in v[1:]]) for k, v in out.items()])
    p.write_bytes((json.dumps(output, separators=(',', ':')) + '\n').encode())
    print('depth_at_order_clocks_sha256', sha(p))
