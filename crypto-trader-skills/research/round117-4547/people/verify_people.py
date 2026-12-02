from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from gzip import open as gzopen
from hashlib import sha256
from pathlib import Path
import json

root = Path(__file__).resolve().parent
day = 1654041600000

def manifest(name, expected=None):
    data = (root / name).read_bytes()
    got = sha256(data).hexdigest()
    if expected:
        assert got == expected
    return got, json.loads(data)

depth_hash, depths = manifest('people-depth-manifest.json', '231422bf67ba538575102e4873d73b54794a770863502a743136a12bdda62762')
quote_hash, quotes = manifest('people-quote-manifest.json', '4d7b973835f91bc791a84c75366010faf28ee261c5e2bcc54e3d0b1e72744c1a')
snap_hash, snapshots = manifest('people-snapshot-manifest.json', '20b1c600e26f2831ae9265af47c5c98dac333e3e19b1b36df09a608a1273f03d')
minutes = [row['offset_min'] for row in quotes]
assert [m for row in depths for m in range(row['offset_min'], row['offset_min']+row['span_min'])] == list(range(841,1111))
assert minutes == [915,930,945,960,975,990,1005,1020,1035,1050,1065,1080,1095,1110]
targets = [day+minute*60_000+delay for minute in minutes for delay in (15_000,15_040,15_080)]

def clock(stamp):
    assert stamp[:11] == b'2022-06-01T' and stamp[-1:] == b'Z'
    seconds = int(stamp[11:13])*3600+int(stamp[14:16])*60+int(stamp[17:19])
    fraction = int(stamp[20:-1].ljust(7,b'0')) if stamp[19:20] == b'.' else 0
    return day*10_000+seconds*10_000_000+fraction

def utc(receive):
    seconds,fraction=divmod(receive,10_000_000)
    whole=datetime.fromtimestamp(seconds,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')
    return f'{whole}.{fraction:07d}Z'

def stream(receipt):
    path = root / receipt['file']
    raw = path.read_bytes()
    assert len(raw) == receipt['compressed_bytes'] and sha256(raw).hexdigest() == receipt['compressed_sha256']
    first = (day+receipt['offset_min']*60_000)*10_000
    limit = first+receipt['span_min']*60_000*10_000
    previous=first
    with gzopen(path,'rb') as contents:
        for line in contents:
            assert line.endswith(b'\n')
            if line == b'\n':
                yield None,'disconnect',None
                continue
            stamp,encoded=line.split(b' ',1)
            tick=clock(stamp)
            assert previous<=tick<limit
            previous=tick
            packet=json.loads(encoded)
            market,kind=packet['stream'].split('@',1)
            body=packet['data']
            assert market=='peopleusdt' and (kind=='depthSnapshot' or body['s']=='PEOPLEUSDT')
            assert body['T']*10_000<=tick
            yield tick,kind,body

probe_snapshots=[(at,body['lastUpdateId']) for receipt in snapshots for at,kind,body in stream(receipt) if kind=='depthSnapshot']
assert len(probe_snapshots)==2
assert probe_snapshots[1]==(16540920739491220,1564403879748)

def decimal_levels(levels):
    return {Decimal(p):Decimal(q) for p,q in levels if Decimal(q)}

def ladder(levels,reverse):
    return [[format(price,'f'), format(levels[price],'f')] for price in sorted(levels,reverse=reverse)[:10]]

sequence=None
bids={}
asks={}
attempt=[]
links=[]
coverage=[]
cuts={}
applied=0
index=0
last_received=None
last_exchange=None
seen_gap=False

def apply(at, body):
    global sequence, last_received, last_exchange, applied
    for key,book in (('b',bids),('a',asks)):
        for price,amount in body[key]:
            px,qty=Decimal(price),Decimal(amount)
            if qty:
                book[px]=qty
            else:
                book.pop(px,None)
    sequence=body['u']
    last_received,last_exchange=at,body['T']
    applied+=1

for receipt in depths:
    counts=Counter()
    entering=sequence
    first_accepted=None
    before=applied
    for receive,kind,body in stream(receipt):
        counts[kind]+=1
        if kind=='disconnect':
            links.append({'file':receipt['file'],'previous_sequence':sequence,
                          'last_linked_receive':utc(last_received) if last_received else None})
            sequence=None
            seen_gap=True
            attempt=[]
            continue
        while index<len(targets) and targets[index]*10_000<receive:
            target=targets[index]
            assert sequence is not None and last_exchange<=target and max(bids)<min(asks)
            cuts[str(target)]={'sequence':sequence,'received':utc(last_received),'venue_ms':last_exchange,
                               'top10_bids':ladder(bids,True),'top10_asks':ladder(asks,False)}
            index+=1
        if kind=='depthSnapshot':
            assert sequence is None and seen_gap and attempt and links
            snapshot_sequence=body['lastUpdateId']
            buffer=[(at,delta) for at,delta in attempt if delta['u']>=snapshot_sequence]
            assert buffer, (receipt['file'], snapshot_sequence)
            bridge_clock,bridge=buffer[0]
            assert bridge['U']<=snapshot_sequence<=bridge['u']
            bids=decimal_levels(body['bids'])
            asks=decimal_levels(body['asks'])
            links[-1].update(snapshot_receive=utc(receive),snapshot_sequence=snapshot_sequence,
                             first_buffered_receive=utc(attempt[0][0]),bridge_receive=utc(bridge_clock),
                             bridge_first=bridge['U'],bridge_last=bridge['u'],buffered_applied=len(buffer))
            apply(bridge_clock,bridge)
            for at,delta in buffer[1:]:
                assert delta['pu']==sequence
                apply(at,delta)
            last_received=receive
            attempt=[]
            seen_gap=False
            continue
        assert kind=='depth@0ms'
        if sequence is None:
            if seen_gap:
                attempt.append((receive,body))
            continue
        if body['u']<=sequence:
            continue
        assert body['pu']==sequence, (receipt['file'],utc(receive),body['pu'],sequence)
        apply(receive,body)
        if first_accepted is None:
            first_accepted={'received':utc(receive),'predecessor':body['pu'],'last_update_id':body['u']}
    coverage.append({'file':receipt['file'],'incoming_update_id':entering,'outgoing_update_id':sequence,
                     'first_accepted':first_accepted,'applied_updates':applied-before,'counts':dict(counts)})

assert index==len(targets) and all(link.get('snapshot_sequence') for link in links)
assert [link['snapshot_sequence'] for link in links] == [row[1] for row in probe_snapshots]
quote_cuts={}
for receipt in quotes:
    data=list(stream(receipt))
    assert {kind for _,kind,_ in data}=={'trade','bookTicker'}
    for delta in (15_000,15_040,15_080):
        target=day+receipt['offset_min']*60_000+delta
        received=[(at,kind,row) for at,kind,row in data if at<=target*10_000 and row['T']<=target]
        trade_at,_,trade=max((x for x in received if x[1]=='trade'),key=lambda x:(x[2]['T'],x[2]['t']))
        bbo_at,_,bbo=max((x for x in received if x[1]=='bookTicker'),key=lambda x:x[2]['u'])
        _,_,exchange_trade=max((x for x in data if x[1]=='trade' and x[2]['T']<=target),
                               key=lambda x:(x[2]['T'],x[2]['t']))
        _,_,exchange_bbo=max((x for x in data if x[1]=='bookTicker' and x[2]['T']<=target),key=lambda x:x[2]['u'])
        quote_cuts[str(target)]={'last_trade':{k:trade[k] for k in ('p','q','t','T')},'trade_received':utc(trade_at),
                                 'book_ticker':{k:bbo[k] for k in ('b','B','a','A','u','T')},'book_received':utc(bbo_at),
                                 'book_exchange_clock':{k:exchange_bbo[k] for k in ('b','B','a','A','u','T')},
                                 'trade_exchange_clock':{k:exchange_trade[k] for k in ('p','q','t','T')},
                                 'clock_prices_agree':all(bbo[k]==exchange_bbo[k] for k in ('b','a')) and trade['p']==exchange_trade['p']}
report={'strategy_id':4547,'symbol':'PEOPLEUSDT','date_utc':'2022-06-01',
        'depth_manifest_sha256':depth_hash,'quote_manifest_sha256':quote_hash,'snapshot_manifest_sha256':snap_hash,
        'latest_anchored_receive':links[-1]['snapshot_receive'],'latest_snapshot_sequence':links[-1]['snapshot_sequence'],
        'last_sequence':sequence,'applied_native_depth_updates':applied,'observed_reconnect_boundaries':links,
        'depth_cuts':cuts,'quote_and_trade_cuts':quote_cuts,'verified_depth_slices':coverage,
        'results':[]}
out=root/'people-native-14h01-through-18h30.json'
payload=(json.dumps(report,indent=2)+'\n').encode()
out.write_bytes(payload)
print(sha256(payload).hexdigest(),applied,sequence,links)
for key,value in quote_cuts.items():
    print(key,value['last_trade'],value['book_ticker'],cuts[key]['top10_bids'][:3],cuts[key]['top10_asks'][:3])
