from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from hashlib import sha256
import json, sys

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
raw_probes=json.loads((root/'raw39-witness-probes.json').read_bytes())
witness=json.loads((root/'witness39-depth-manifest.json').read_bytes())['witness']


def us(s):
    return round(datetime.fromisoformat(s).timestamp()*1_000_000)


def find_raw(file, target):
    data=(root/file).read_bytes()
    matches=[]
    for line in data.decode().splitlines():
        prefix,payload=line.split(' ',1)
        if us(prefix)==target:
            matches.append((prefix,json.loads(payload)))
    assert len(matches)==1,(file,target)
    return data,matches[0]

results=[]
for i,(probe,quote) in enumerate(zip(raw_probes,witness['lanes'],strict=True)):
    file=probe['name']+'.body'
    data,(rec,message)=find_raw(file,quote['recv'])
    assert sha256(data).hexdigest()==probe['sha256'] and probe['status']==200
    if i==0:
        assert message['type']=='l2update' and message['product_id']=='ETH-BTC'
        event=message['time']
        assert any(side=='sell' and Decimal(price)==Decimal(str(quote['ask'])) and Decimal(amount)==Decimal(str(quote['ask_size'])) for side,price,amount in message['changes'])
        assert us(rec)-us(event)>4*3600*1_000_000
    else:
        assert message['table']=='spot/depth' and message['action']=='update'
        item=message['data'][0];event=item['timestamp']
        assert item['instrument_id']==('ETH-USDT' if i==1 else 'BTC-USDT')
        assert Decimal(item['asks'][0][0])==Decimal(str(quote['ask']))
        assert Decimal(item['bids'][0][0])==Decimal(str(quote['bid']))
        assert Decimal(item['asks'][0][1])==Decimal(str(quote['ask_size']))
        assert Decimal(item['bids'][0][1])==Decimal(str(quote['bid_size']))
        assert us(rec)-us(event)<500_000
    assert us(event)==quote['exch']
    results.append({'native_market':message.get('product_id') or message['data'][0]['instrument_id'], 'receipt_utc':rec,'exchange_event_utc':event,'exchange_to_receipt_us':us(rec)-us(event),'capture_sha256':probe['sha256'],'native_raw_url':probe['url']})

file='poloniex-second-witness.body'
raw,(rec,payload)=find_raw(file,1633084127795088)
assert payload[-1]=='BTC_ETH'
assert any(row[0]=='o' and row[1]==0 and Decimal(row[2])==Decimal('0.06860176') and Decimal(row[3])==3 for row in payload[2])
assert sha256(raw).hexdigest()=='b383b123f641b974e11e45fa2189d200f4276ca6f277ebb14df6f19bfc42175f'
normalized_alternate={'description':'The two recorded normalized time fields coincide on the Poloniex best 5s-sensitivity witness. Raw Poloniex response has a separate epoch-like field in both update rows. No claim of independently clock-aligned proof is made from equality of the normalized fields.', 'receipt_utc':rec,'native_update_message':payload,'sha256':sha256(raw).hexdigest()}
proof={'comparison':results,'alternative_normalized_clock_scope':normalized_alternate}
name='witness39-native-clocks.json';(root/name).write_text(json.dumps(proof,indent=2)+'\n',encoding='utf8');print(name,sha256((root/name).read_bytes()).hexdigest())
