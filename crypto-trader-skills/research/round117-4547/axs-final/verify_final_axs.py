from collections import Counter
from datetime import datetime, timezone
from gzip import open as open_gzip
from hashlib import sha256
from pathlib import Path
import json

root = Path(__file__).resolve().parent
day_ms = 1654041600000
edge = root.parents[1] / 'round116' / 'axs-late-depth' / 'axs-late-native-validation.json'
edge_raw = edge.read_bytes()
edge_hash = sha256(edge_raw).hexdigest()
assert edge_hash == '2649541d1d4f7bc59faf9f8c8a83574d25a6372e51ebf1c12c641dcf8c8d9156'
start_sequence = json.loads(edge_raw)['last_sequence']
assert start_sequence == 1564294882370

def manifest(name, expected=None):
    blob = (root / name).read_bytes()
    digest = sha256(blob).hexdigest()
    if expected is not None:
        assert digest == expected
    return digest, json.loads(blob)

depth_hash, depth = manifest('axs-final-depth-manifest.json', 'e537bde24461f008b840329f8c6f4dfdbef8a8c293250c4ae6b7013db8e2c345')
quote_hash, quotes = manifest('axs-final-quotes-manifest.json')
quote_offsets = [row['offset_min'] for row in quotes]
assert quote_offsets == [*range(1110, 1440, 15), 1439]
assert [m for row in depth for m in range(row['offset_min'], row['offset_min'] + row['span_min'])] == list(range(811, 1440))
cuts = [day_ms + m*60_000 + delay for m in quote_offsets for delay in (15_000, 15_040, 15_080)]

def clock(stamp):
    assert stamp[:11] == b'2022-06-01T' and stamp[-1:] == b'Z'
    sec = int(stamp[11:13])*3600 + int(stamp[14:16])*60 + int(stamp[17:19])
    frac = int(stamp[20:-1].ljust(7, b'0')) if stamp[19:20] == b'.' else 0
    return (day_ms*10_000) + (sec*10_000_000) + frac

def iso(receive):
    seconds, fraction = divmod(receive, 10_000_000)
    stamp = datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    return f'{stamp}.{fraction:07d}Z'

def rows(receipt):
    path = root / receipt['file']
    compressed = path.read_bytes()
    assert len(compressed) == receipt['compressed_bytes']
    assert sha256(compressed).hexdigest() == receipt['compressed_sha256']
    begin = (day_ms + receipt['offset_min']*60_000) * 10_000
    end = begin + receipt['span_min']*60_000*10_000
    previous = begin
    with open_gzip(path, 'rb') as stream:
        for line in stream:
            assert line.endswith(b'\n')
            if line == b'\n':
                yield None, 'disconnect', None
                continue
            stamp, body = line.split(b' ', 1)
            receive = clock(stamp)
            assert previous <= receive < end, (receipt['file'], stamp)
            previous = receive
            packet = json.loads(body)
            symbol, kind = packet['stream'].split('@', 1)
            data = packet['data']
            assert symbol == 'axsusdt' and (kind == 'depthSnapshot' or data['s'] == 'AXSUSDT')
            yield receive, kind, data

sequence = start_sequence
previous_receive = None
previous_exchange = None
accepted = 0
buffer = []
gaps = []
slices = []
cut_index = 0
depth_cuts = {}

def record_cuts(before):
    global cut_index
    while cut_index < len(cuts) and cuts[cut_index]*10_000 < before:
        cut = cuts[cut_index]
        depth_cuts[str(cut)] = {'sequence': sequence,
                                'last_available_receive_100ns': previous_receive,
                                'last_exchange_ms': previous_exchange,
                                'usable': sequence is not None and previous_exchange is not None and previous_exchange <= cut}
        cut_index += 1

def apply(receive, event):
    global sequence, previous_receive, previous_exchange, accepted
    assert event['T']*10_000 <= receive
    sequence = event['u']
    previous_receive = receive
    previous_exchange = event['T']
    accepted += 1

for receipt in depth:
    initial = sequence
    first_accepted = None
    before = accepted
    counts = Counter()
    for receive, kind, data in rows(receipt):
        counts[kind] += 1
        if kind == 'disconnect':
            assert sequence is not None and previous_receive is not None
            gaps.append({'last_contiguous_id': sequence, 'last_contiguous_receive': iso(previous_receive),
                         'capture_file': receipt['file']})
            sequence = None
            continue
        record_cuts(receive)
        if kind == 'depthSnapshot':
            assert sequence is None and buffer
            first_stamp, first_message = buffer[0]
            snapshot_id = data['lastUpdateId']
            snapshot_bridge = [(stamp, event) for stamp, event in buffer if event['u'] >= snapshot_id]
            assert snapshot_bridge, (receipt['file'], data)
            bridge_stamp, bridge = snapshot_bridge[0]
            assert bridge['U'] <= snapshot_id <= bridge['u']
            gaps[-1].update(first_post_gap_receive=iso(first_stamp), first_post_gap_previous_id=first_message['pu'],
                            snapshot_receive=iso(receive), snapshot_id=snapshot_id, snapshot_exchange_ms=data['T'],
                            bridge_receive=iso(bridge_stamp), bridge_first_id=bridge['U'],
                            bridge_final_id=bridge['u'], buffered_applied=len(snapshot_bridge))
            apply(bridge_stamp, bridge)
            for stamp, event in snapshot_bridge[1:]:
                assert event['pu'] == sequence
                apply(stamp, event)
            previous_receive = receive
            buffer.clear()
            continue
        assert kind == 'depth@0ms'
        if sequence is None:
            buffer.append((receive, data))
            continue
        if data['u'] <= sequence:
            continue
        assert data['pu'] == sequence, (receipt['file'], iso(receive), sequence, data['pu'])
        apply(receive, data)
        if first_accepted is None:
            first_accepted = {'received': iso(receive), 'previous_id': data['pu'], 'first_id': data['U'],
                              'last_id': data['u']}
    slices.append({'file': receipt['file'], 'offset_min': receipt['offset_min'],
                   'span_min': receipt['span_min'], 'initial_sequence': initial,
                   'first_linked_update': first_accepted, 'final_sequence': sequence,
                   'applied_updates': accepted-before, 'raw_event_counts': dict(counts)})

assert sequence is not None and cut_index == len(cuts)
assert all(gap.get('snapshot_id') is not None for gap in gaps)
assert slices[0]['first_linked_update']['previous_id'] == start_sequence
quote_cuts = {}
for receipt in quotes:
    tape = list(rows(receipt))
    assert {kind for _, kind, _ in tape} == {'trade', 'bookTicker'}
    for delay in (15_000, 15_040, 15_080):
        target = day_ms + receipt['offset_min']*60_000 + delay
        causal = [(t, kind, d) for t, kind, d in tape if t <= target*10_000 and d['T'] <= target]
        trade_stamp, _, trade = max((row for row in causal if row[1] == 'trade'), key=lambda row: (row[2]['T'], row[2]['t']))
        book_stamp, _, bbo = max((row for row in causal if row[1] == 'bookTicker'), key=lambda row: row[2]['u'])
        _, _, exchange_book = max((row for row in tape if row[1] == 'bookTicker' and row[2]['T'] <= target),
                                   key=lambda row: row[2]['u'])
        quote_cuts[str(target)] = {'trade': {k: trade[k] for k in ('p', 'q', 't', 'T')},
                                  'trade_received': iso(trade_stamp),
                                  'bbo': {k: bbo[k] for k in ('b', 'B', 'a', 'A', 'u', 'T')},
                                  'bbo_received': iso(book_stamp),
                                  'exchange_clock_matches_prices': all(bbo[k] == exchange_book[k] for k in ('b', 'a'))}

report = {'strategy_id': 4547, 'symbol': 'AXSUSDT', 'utc_date': '2022-06-01',
          'depth_minutes_inclusive': [811, 1439], 'prior_report_sha256': edge_hash,
          'depth_manifest_sha256': depth_hash, 'quote_manifest_sha256': quote_hash,
          'starting_sequence': start_sequence, 'last_sequence': sequence,
          'applied_updates': accepted, 'reconnections': gaps,
          'depth_cuts': depth_cuts, 'quote_cuts': quote_cuts, 'verified_slices': slices,
          'scope': 'Checks raw capture lineage and causal market inputs. A gap is unavailable until its native replacement snapshot and buffered sequence bridge are observed.'}
out = root / 'axs-final-native-validation.json'
blob = (json.dumps(report, indent=2) + '\n').encode()
out.write_bytes(blob)
print(sha256(blob).hexdigest(), accepted, sequence, gaps)
for key, value in quote_cuts.items():
    print(key, value['trade'], value['bbo'], depth_cuts[key])
