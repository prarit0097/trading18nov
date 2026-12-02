from hashlib import sha256
from pathlib import Path
import argparse, json

p = argparse.ArgumentParser()
p.add_argument('raw_16m',type=Path)
p.add_argument('output_dir',type=Path)
args = p.parse_args()
raw = args.raw_16m.read_bytes()
assert sha256(raw).hexdigest()=='a2585c07819a5e41efa056e134b585645d55614755658c7c66073d0dcef6d921'
data = json.loads(raw)
assert data['detail']['eid']=='OKX' and data['detail']['alias']=='BTC-USDT'
assert data['schema']==['time','asks','bids','close','vol','position','trades']
assert len(data['data'])==10260 and all(
    1796083200000<=r[0]<=1796084160000 for r in data['data'])
data['data']=[r for r in data['data'] if r[0]<1796083920000]
scope=(json.dumps(data,separators=(',',':'))+'\n').encode()
assert len(data['data'])==7961
assert sha256(scope).hexdigest()=='0f04e95c2eec7dec1f33943e5bfd20803f65c852c607af36befde59a2e883f9f'
(args.output_dir/'okx-btc-dec-1-first-twelve-minutes.json').write_bytes(scope)
