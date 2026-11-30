from concurrent.futures import ThreadPoolExecutor
import gzip, hashlib, json, sys
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

def sha(body):
    return hashlib.sha256(body).hexdigest()

def encoded(data):
    return json.dumps(data, ensure_ascii=False, separators=(',',':')).encode()

def market(coin, job):
    start, end = job['start'], job['end']
    old = job['feeds'][coin]
    symbol = coin + '_USDT.swap'
    low = start + 65
    high = end + 5
    query = {'detail':'true','round':'true','feeder':'local','event':'feed','eid':'Futures_Binance',
             'depth':10,'trades':1,'custom':0,'period':1000,'symbol':symbol,'from':low,'to':high}
    url = 'https://q.fmz.com/data/history?' + urlencode(query)
    with urlopen(url, timeout=60) as r:
        body = r.read(49_000_001)
    assert 0 < len(body) <= 49_000_000
    feed = json.loads(body)
    assert feed['schema'] == old['schema'] and feed['detail'] == old['detail']
    new = [row for row in feed['data'] if low*1000 <= row[0] < high*1000]
    assert new[0][0] < (low+5)*1000 and new[-1][0] > (high-5)*1000
    rows = old['data'] + new
    assert all(a[0] <= b[0] for a,b in zip(rows,rows[1:]))
    feed['data'] = rows
    return coin, feed, [url,len(new),sha(encoded(new))]

task = Path(sys.argv[1])
previous = Path(sys.argv[2]).read_bytes()
job = json.loads(gzip.decompress(previous))
assert job['start'] == 1795089600 and job['end'] == 1795089660
job['parent_payload_sha256'] = sha(previous)
job['end'] = job['start'] + 1200
with ThreadPoolExecutor(max_workers=2) as pool:
    for coin, feed, proof in pool.map(lambda c: market(c,job), ('BTC','ETH')):
        job['feeds'][coin] = feed
        job['witness'][coin].append(proof)
data = gzip.compress(encoded(job), compresslevel=2, mtime=0)
(task / 'r51-5773-20m-input.json.gz').write_bytes(data)
print('preset 20-minute window',job['start'],job['end'],[(c,len(f['data'])) for c,f in job['feeds'].items()],sha(data))
