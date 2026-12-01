"""Pin FMZ #2131 defaults and synchronized Binance/Huobi spot market archives."""

import csv
import gzip
import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BINANCE = ROOT.parent.parent / 'round59' / 'polling5497'
DOCS = ROOT.parent.parent / 'round59' / 'triage'
DOC_HASH = '1508a9dbebd3032402b730bb56e440430e61a696c17763b8ea09b063f7d8e6d5'
SOURCE = 'https://www.fmz.com/strategy/57556'
PERIOD = (1669853700000000, 1669857300000000)
WARM = PERIOD[0] - 120_000_000
CHANNELS = ('depth', 'quotes', 'trades')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pinned():
    original = (DOCS/'2131.md').read_bytes()
    assert sha(original) == DOC_HASH
    body = original.decode().replace('\r\n','\n').split('``` javascript\n', 1)[1].split('\n```', 1)[0].rstrip()
    snapshot = (ROOT/'author-57556.html').read_bytes()
    page = snapshot.decode()
    marker = 'window.__reactRouterContext.streamController.enqueue('
    where = page.rfind(marker, 0, page.rfind('function cancelAll'))
    assert where >= 0
    envelope = json.loads(json.JSONDecoder().raw_decode(page[where+len(marker):])[0])
    assert body == envelope[envelope.index('source')+1].replace('\r\n','\n').rstrip()
    assert all(token not in body for token in ['require(', 'Function(', 'fetch(', 'import(', 'process.', 'eval('])
    args = {row[0]:row[3] for row in json.loads(envelope[envelope.index('args')+1]) if not row[0].startswith('$$$')}
    assert args == {'MinSpreadA': .51, 'MinSpreadB': .52, 'MaxAmount': .3, 'BalanceTime': 10, 'LoopInterval': 200}
    return body, args, {'url': SOURCE, 'pinned_document_sha256': DOC_HASH,
                        'publisher_sha256': sha(snapshot), 'body_sha256': sha(body.encode())}


def scale(txt, multiplier, size=False):
    if not txt:
        return 0
    n = Decimal(txt)*multiplier
    assert size or n == int(n), (txt, multiplier)
    return int(n)


def stream(venue, channel, both_25):
    if channel == 'depth':
        channel = 'book_snapshot_25' if venue == 'huobi' or both_25 else 'book_snapshot_5'
    label = 'BTCUSDT' if venue=='binance' else 'btcusdt'
    if venue=='binance' and channel!='book_snapshot_25':
        path = BINANCE / (channel+'.csv.gz')
    else:
        path = ROOT / (venue+'-'+channel+'.csv.gz')
    rows = []
    invalid = last_received = 0
    with gzip.open(path, 'rt', newline='') as f:
        csv_rows = csv.reader(f)
        assert next(csv_rows)[:4] == ['exchange', 'symbol', 'timestamp', 'local_timestamp']
        for ex, symbol, ts, local, *col in csv_rows:
            assert (ex, symbol) == (venue, 'BTCUSDT')
            event, received = int(ts), int(local)
            assert received >= last_received
            last_received = received
            if received >= PERIOD[1]:
                break
            available = max(event, received)
            if not WARM <= available < PERIOD[1]:
                continue
            if channel=='trades':
                trade, side, p, q = col
                assert side in ['buy','sell']
                prices = [trade, int(side=='buy'), scale(p,100), scale(q,100_000_000,size=True)]
                assert prices[2]>0 and prices[3]>0
            else:
                if channel=='quotes':
                    aq, ap, bp, bq = col
                    col = [ap,aq,bp,bq]
                prices = [scale(x,100 if i%2==0 else 100_000_000,size=i%2==1) for i,x in enumerate(col)]
                if min(prices[:4])<=0 or prices[0]<=prices[2]:
                    invalid += 1
                    continue
                assert all(a<b for a,b in zip(prices[0::4],prices[4::4]))
                assert all(a>b for a,b in zip(prices[2::4],prices[6::4]))
            rows.append([available,event,received,*prices])
    rows.sort(key=lambda r:(r[0],int(r[3])) if channel=='trades' else (r[0],r[2]))
    if channel=='trades':
        assert len({r[3] for r in rows})==len(rows)
    assert rows[0][0] < PERIOD[0] and rows[-1][0] > PERIOD[1]-30_000_000
    return rows, {'url':f'https://datasets.tardis.dev/v1/{venue}/{channel}/2022/12/01/{label}.csv.gz',
                  'sha256':sha(path.read_bytes()),'scoped_rows':len(rows),'excluded_invalid':invalid,
                  'first_avail_us':rows[0][0],'last_avail_us':rows[-1][0]}


if __name__=='__main__':
    source, params, source_info = pinned()
    captures = {venue:{ch:stream(venue,ch,'--both-25' in sys.argv) for ch in CHANNELS} for venue in ['binance','huobi']}
    out = {'source':source,'arguments':params,'begin':PERIOD[0],'end':PERIOD[1],
           'venues':[{k:value[0] for k,value in captured.items()} for captured in captures.values()],
           'provenance':{'source':source_info,**{venue:{k:value[1] for k,value in captured.items()}
                                              for venue,captured in captures.items()}}}
    (ROOT/'input2131.json.gz').write_bytes(gzip.compress(json.dumps(out, ensure_ascii=False, separators=(',',':')).encode(),mtime=0))
    print(json.dumps(out['provenance'],indent=2))
