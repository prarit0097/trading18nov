from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json

root = Path(__file__).resolve().parent
queries = {
    '358': 'www.fmz.com/strategy/171560',
    '359': 'www.fmz.com/strategy/171042',
    'resting': 'www.fmz.com/strategy/171258',
    '358digest': 'www.fmz.com/digest-topic/5834',
    '359digest': 'www.fmz.com/digest-topic/5843',
    'venue-forum': 'www.fmz.com/bbs-topic/4476',
}

def retrieve(url):
    try:
        with urlopen(Request(url, headers={'User-Agent': 'Public archive research'}), timeout=7) as response:
            body = response.read(1500000)
            return {'url':url, 'final_url':response.url, 'status':response.status,
                    'bytes':len(body), 'sha256':sha256(body).hexdigest()}, body
    except Exception as error:
        return {'url':url, 'error':repr(error)}, b''

def discover(task):
    label, path, date = task
    url = 'https://archive.org/wayback/available?' + urlencode({'url': path, 'timestamp': date})
    record, body = retrieve(url)
    if body:
        record['capture'] = json.loads(body).get('archived_snapshots', {}).get('closest')
    return label, date, record

tasks = [(label, path, date) for label, path in queries.items()
         for date in ('20191024', '20200115', '20200920', '20210601')]
with ThreadPoolExecutor(max_workers=12) as pool:
    discovery = list(pool.map(discover, tasks))
(root / 'discovery-receipts.json').write_text(json.dumps(discovery, indent=2) + '\n')
captures = {(label, record['capture']['timestamp']): record['capture']
            for label, _, record in discovery if record.get('capture')}
def pull_capture(task):
    (label, stamp), capture = task
    archive_url = f'https://web.archive.org/web/{stamp}id_/https://{queries[label]}'
    record, body = retrieve(archive_url)
    filename = f'{label}-{stamp}.html'
    if body:
        (root / filename).write_bytes(body)
    return filename, record

with ThreadPoolExecutor(max_workers=8) as pool:
    receipts = dict(pool.map(pull_capture, captures.items()))
(root / 'capture-receipts.json').write_text(json.dumps(receipts, indent=2) + '\n')
print(json.dumps(receipts, indent=2))
