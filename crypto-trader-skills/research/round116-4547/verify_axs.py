from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json

root = Path(__file__).resolve().parent
prior = root.parent.parent
round112 = prior / 'round112/ghost4547'
round113 = prior / 'round113/ghost-next'
day = 1654041600000
offsets = (120,135,150,165,180,195,210,225,240,255,270,285)
stops = sorted({day + offset*60_000 + delta for offset in offsets for delta in (15_000,15_040,15_080)})

def sha(data):
    return sha256(data).hexdigest()

def read_manifest(directory, filename, expected):
    raw = (directory / filename).read_bytes()
    assert sha(raw)==expected
    return json.loads(raw)

def prior_receipt(minute, expected):
    name = f'tardis-axsusdt-20220601-minute{minute:03}.jsonl'
    return dict(file=name, offset_min=minute, span_min=1,
                channels=['depthSnapshot','depth','bookTicker','trade'],
                bytes=(round112 / name).stat().st_size, sha256=expected)

first = prior_receipt(0,'333956d68f12b83e73213425e747b794c73ad748cdf40d9f7cddb4319ca17840')
thirty = prior_receipt(30,'f1081d0af54081ddcd06b222dfa9d5c7f2317b260529634807d36b1743fa5543')
ninety = prior_receipt(90,'93baa3e722cc3269fa9d5d963f161e089834e4ff6f93e7f03adc7c4aaf1cf87f')
old = read_manifest(round113,'axs-continuity-00-01-through-00-29.json','d9d10723dd41a9edd0326022f406b3375c477ea004fd74ab14647772e35d3b2b')
old = [dict(row,offset_min=row['offset'],span_min=row['minutes'],channels=['depthSnapshot','depth']) for row in old]
depth = read_manifest(root,'axs-depth-manifest.json','91c9b03ebe1b159853cd09fc027631a59a310fc7f7e0f6ff129fbb51a6c5a7ed')
extra_depth = read_manifest(root,'axs-depth-continuation-manifest.json','ec98a6b28684ba751b7613c2f761619558e464ff0ad86244d50ef081840c7a14')
quotes = read_manifest(root,'axs-quotes-manifest.json','dbe4f92a5e7e2cf4e3ad45a9536e0fe136a6b923aa8926bf2f655d7d202a296a')
quotes += read_manifest(root,'axs-quotes-continuation-manifest.json','a5f6b9f23c67c8d692b3a4ce3c0042d981ef08ad1e6580ed1856f305546b66bc')

def read_rows(folder, receipt):
    raw = (folder / receipt['file']).read_bytes()
    assert len(raw)==receipt['bytes'] and sha(raw)==receipt['sha256']
    lower = (day + 60_000*receipt['offset_min'])*10_000
    upper = lower + 60_000*receipt['span_min']*10_000
    prev = lower
    for row in raw.splitlines():
        if not row:
            yield None,'disconnect',{}
            continue
        stamp,body=row.split(b' ',1)
        assert stamp[:11]==b'2022-06-01T' and stamp[-1:]==b'Z'
        receive = day*10_000 + (int(stamp[11:13])*3600+int(stamp[14:16])*60+int(stamp[17:19]))*10_000_000
        if stamp[19:20]==b'.':
            receive += int(stamp[20:-1].ljust(7,b'0'))
        assert prev<=receive<upper, (receipt['file'],stamp,prev,upper)
        prev = receive
        result=json.loads(body)
        symbol,kind=result['stream'].split('@',1)
        data=result['data']
        assert symbol=='axsusdt' and (kind=='depthSnapshot' or data['s']=='AXSUSDT')
        yield receive,kind,data

depth_inputs=[(round112,first),*((round113,row) for row in old),(round112,thirty)]
depth_inputs+= [(root,row) for row in depth if row['offset_min']<90]
depth_inputs+= [(round112,ninety)]
depth_inputs+= [(root,row) for row in depth+extra_depth if row['offset_min']>90]
assert [minute for _,r in depth_inputs for minute in range(r['offset_min'],r['offset_min']+r['span_min'])]==list(range(286))
sequence = None
snapshot = None
snapshots = []
interruptions = []
waiting = False
buffer = []
updates = 0
previous_receive = 0
previous_exchange = None
bid_levels = {}
ask_levels = {}
per_slice = []
bounds = {}
cut_index = 0

def save_bound(cut_ms):
    assert sequence is not None and not waiting and previous_exchange<=cut_ms
    def levels_for(rows,descending):
        return [[f'{price//100000}.{price%100000:05d}',rows[price]]
                for price in sorted(rows,reverse=descending)[:10]]
    top_bid = max(bid_levels)
    top_ask = min(ask_levels)
    assert top_bid<top_ask
    bounds[str(cut_ms)]={'update_id':sequence,'received_100ns':previous_receive,
                         'exchange_ms':previous_exchange,'applied_depth_updates':updates,
                         'bid':[f'{top_bid/100000:.5f}',bid_levels[top_bid]],
                         'ask':[f'{top_ask/100000:.5f}',ask_levels[top_ask]],
                         'levels':[len(bid_levels),len(ask_levels)],
                         'top10_bids':levels_for(bid_levels,True),'top10_asks':levels_for(ask_levels,False)}

def price_key(price):
    whole, frac = price.split('.')
    assert len(frac)==5
    return int(whole)*100_000+int(frac)

def apply_levels(receive, q):
    global sequence, previous_receive, previous_exchange, updates
    assert q['T']*10_000<=receive and receive>=previous_receive
    for field,levels in (('b',bid_levels),('a',ask_levels)):
        for price,qty in q[field]:
            key=price_key(price)
            if int(qty):
                levels[key]=qty
            else:
                levels.pop(key,None)
    sequence=q['u']
    previous_receive=receive
    previous_exchange=q['T']
    updates+=1

for folder,receipt in depth_inputs:
    previous_sequence = sequence
    before = updates
    for receive,kind,q in read_rows(folder,receipt):
        if kind=='disconnect':
            assert not waiting
            waiting=True
            interruptions.append({'last_contiguous_receive_100ns':previous_receive,
                                  'last_contiguous_update_id':sequence,
                                  'file':receipt['file']})
            sequence=None
            continue
        while cut_index<len(stops) and receive>stops[cut_index]*10_000:
            save_bound(stops[cut_index])
            cut_index+=1
        if kind=='depthSnapshot':
            assert sequence is None
            sequence=q['lastUpdateId']
            snapshot={'sequence':sequence,'received_100ns':receive,'exchange_ms':q['T']}
            snapshots.append(snapshot)
            bid_levels={price_key(price):qty for price,qty in q['bids']}
            ask_levels={price_key(price):qty for price,qty in q['asks']}
            if waiting:
                first_receive,first_update=buffer[0]
                replay=[(stamp,item) for stamp,item in buffer if item['u']>=sequence]
                bridge_receive,bridge=replay[0]
                assert bridge['U']<=sequence<=bridge['u']
                interruptions[-1].update(first_post_disconnect_receive_100ns=first_receive,
                                         first_post_disconnect_previous_update_id=first_update['pu'],
                                         new_snapshot=snapshot, bridge_id=bridge['u'],
                                         bridge_receive_100ns=bridge_receive,
                                         buffered_events_applied=len(replay))
                apply_levels(bridge_receive,bridge)
                for stamp,item in replay[1:]:
                    assert item['pu']==sequence
                    apply_levels(stamp,item)
                previous_receive=receive
                waiting=False
                buffer=[]
            continue
        if kind!='depth@0ms':
            continue
        if waiting:
            buffer.append((receive,q))
            continue
        if sequence is None or q['u']<=sequence:
            continue
        assert q['pu']==sequence, (receipt['file'],receive,q['pu'],sequence,q['u'])
        apply_levels(receive,q)
    per_slice.append({'file':receipt['file'],'sha256':receipt['sha256'],'bytes':receipt['bytes'],
                      'offset_min':receipt['offset_min'],'span_min':receipt['span_min'],
                      'previous_sequence':previous_sequence,'last_sequence':sequence,'new_updates':updates-before})
assert cut_index==len(stops) and len(snapshots)==2 and len(interruptions)==1
quote_rows = {}
quote_evidence = {}
for receipt in quotes:
    minute=receipt['offset_min']
    rows=list(read_rows(root,receipt))
    quote_rows[minute]=dict(Counter(kind for _,kind,_ in rows))
    assert set(quote_rows[minute])=={'trade','bookTicker'}
    for delta in (15_000,15_040,15_080):
        cut=day+minute*60_000+delta
        causal=[(received,kind,row) for received,kind,row in rows if received<=cut*10_000 and row['T']<=cut]
        received,_,ticker=max((item for item in causal if item[1]=='trade'),key=lambda item:(item[2]['T'],item[2]['t']))
        local,_,bbo=max((item for item in causal if item[1]=='bookTicker'),key=lambda item:item[2]['u'])
        _,_,venue_bbo=max((item for item in rows if item[1]=='bookTicker' and item[2]['T']<=cut),key=lambda item:item[2]['u'])
        quote_evidence[str(cut)]={'last_trade':[ticker['p'],ticker['q'],ticker['t'],ticker['T'],received],
                                  'bbo':{k:bbo[k] for k in ('b','B','a','A','T','u')},
                                  'bbo_received_100ns':local,'exchange_oracle_matches_prices':all(bbo[k]==venue_bbo[k] for k in ('b','a'))}

result={'scope':'Native June 1 2022 AXSUSDT depth from midnight through the end of minute 285 UTC, and validated sparse quotes and trades.',
        'snapshots':snapshots,'interruptions':interruptions,'applied_depth_updates':updates,'last_depth_sequence':sequence,
        'depth_file_receipts':per_slice,'quote_rows':quote_rows,
        'book_cuts':bounds,'quote_cuts':quote_evidence}
out=root/'axs-continuation-validation.json'
raw=(json.dumps(result,indent=2)+'\n').encode()
out.write_bytes(raw)
print('report',sha(raw), 'applied', updates,'files',len(per_slice),'final_sequence',sequence)
for cut in (1654048815040,1654048815080,1654058715080):
    print(cut, bounds.get(str(cut)), quote_evidence.get(str(cut)))


