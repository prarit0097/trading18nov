"""Stage the exact FMZ source and Binance BTCUSDT perpetual evidence."""

import csv
import gzip
import hashlib
import json
import re
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT.parent.parent / 'round58' / 'nextfmz'
PINNED = ROOT.parent.parent / 'round59' / 'triage' / '1407.md'
DOC_HASH = 'd6b4a79717f610ee4d48b36581de45791ca20b841186b85ef35b7be617d1ba34'
DAY = int(datetime(2022,12,1,tzinfo=UTC).timestamp())*1_000_000
BEGIN = DAY+900_000_000
END = BEGIN+14_400_000_000
PUBLISHER = 'https://www.fmz.com/strategy/191622'
ARCHIVE = 'https://data.binance.vision/data/futures/um'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source():
    doc = PINNED.read_bytes()
    assert sha(doc)==DOC_HASH
    body=doc.decode().replace('\r\n','\n').split('``` javascript\n',1)[1].split('\n```',1)[0].rstrip()
    raw=(ROOT/'author-191622.html').read_bytes()
    text=raw.decode()
    marker='window.__reactRouterContext.streamController.enqueue('
    start=text.rfind(marker,0,text.rfind('function xiadan'))
    assert start>=0
    env=json.loads(json.JSONDecoder().raw_decode(text[start+len(marker):])[0])
    published=env[env.index('source')+1].replace('\r\n','\n').rstrip()
    assert body==published
    params={r[0]:r[3] for r in json.loads(env[env.index('args')+1])}
    assert params=={'a':.002,'k':11,'g2':100,'xx':0,'pc':50}
    assert not re.search(r'\b(?:require|fetch|eval|process|import)\s*\(',body)
    note=next(s for s in env if isinstance(s,str) and '我的1000 USDT目前只余158 USDT' in s)
    assert 'https://www.fmz.com/robot/185031' in note
    assert 'kongbai979' in env
    cited=(ROOT/'cited-robot-185031.html').read_bytes()
    shell=cited.decode().split(marker,1)[1]
    root=json.loads(json.JSONDecoder().raw_decode(shell)[0])
    loader=root[0]['_1']
    assert root[1]=='loaderData' and [root[int(k[1:])] for k in root[loader]]==['root']
    return body,params,{'url':PUBLISHER,'publisher_sha256':sha(raw),'pinned_document_sha256':DOC_HASH,
                         'body_sha256':sha(body.encode()),'poster_deployment_comment_sha256':sha(note.encode()),
                         'cited_robot_url':'https://www.fmz.com/robot/185031','cited_robot_page_sha256':sha(cited),
                         'cited_robot_state':'Public response contained only the application root loader without execution records.'}


def ohlc(path, checksum, url):
    raw=path.read_bytes()
    assert sha(raw)==checksum.read_text().split()[0]
    with ZipFile(path) as z:
        (filename,)=z.namelist()
        rows=list(csv.reader(z.read(filename).decode().splitlines()))
    parsed = {int(r[0])*1000:[int(D(p)*10) for p in r[1:5]] for r in rows if r[0].isdigit()}
    return parsed,{'url':url,'sha256':sha(raw),'rows':len(parsed)}


def trades():
    path=PREVIOUS/'BTCUSDT-trades.csv.gz'
    tape=[]
    with gzip.open(path,'rt',newline='') as f:
        rows=csv.reader(f)
        assert next(rows)==['exchange','symbol','timestamp','local_timestamp','id','side','price','amount']
        for venue,pair,event,arrive,trade,side,price,qty in rows:
            assert (venue,pair)==('binance-futures','BTCUSDT') and side in ('buy','sell')
            event,arrive=int(event),int(arrive)
            at=max(event,arrive)
            if at>=END:
                break
            if event<DAY:
                continue
            p,q=D(price)*10,D(qty)*1000
            assert int(p)==p and int(q)==q
            tape.append([at,event,arrive,int(trade),int(side=='buy'),int(p),int(q)])
    tape.sort(key=lambda r:(r[0], r[3]))
    assert all(l[3]<r[3] for l,r in zip(tape,tape[1:]))
    return tape


if __name__=='__main__':
    body,params,source_info=source()
    stage=json.loads(gzip.decompress((PREVIOUS/'stage370.json.gz').read_bytes()))
    assert stage['begin']==BEGIN and stage['end']==END
    market={}
    for name in ('trades','book_snapshot_5','quotes','derivative_ticker'):
        raw=PREVIOUS/f'BTCUSDT-{name}.csv.gz'
        assert sha(raw.read_bytes())==stage['provenance'][name]['sha256']
        market[name]=dict(stage['provenance'][name])
    tape=trades()
    market['trades']['scoped_rows_with_day_warmup']=len(tape)
    candle_path=ARCHIVE+'/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2022-12-01.zip'
    daily_path=ARCHIVE+'/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2022-11.zip'
    minutes,min_info=ohlc(ROOT/'minute20221201.zip',ROOT/'minute20221201.checksum',candle_path)
    days,day_info=ohlc(ROOT/'daily202211.zip',ROOT/'daily202211.checksum',daily_path)
    reconstructed={}
    for _,event,_,_,_,price,_ in tape:
        t=(event//60_000_000)*60_000_000
        ohlc_row=reconstructed.setdefault(t,[price,price,price,price])
        ohlc_row[1]=max(ohlc_row[1],price)
        ohlc_row[2]=min(ohlc_row[2],price)
        ohlc_row[3]=price
    audited=[t for t in sorted(reconstructed) if DAY<=t<END-60_000_000]
    bad=[t for t in audited if reconstructed[t]!=minutes[t]]
    assert not bad,[(t,reconstructed[t],minutes[t]) for t in bad[:10]]
    day_warm=[days[t] for t in sorted(days)[-4:]]
    assert len(day_warm)==4 and max(days)==DAY-86_400_000_000
    assert sha((PREVIOUS/'funding.zip').read_bytes())==stage['provenance']['funding']['sha256']
    assert stage['provenance']['funding']['records_in_scope']==0
    data={'source':body,'arguments':params,'begin':BEGIN,'end':END,'day':DAY,'daily_warmup':day_warm,
          'trades':tape,'books':stage['book_snapshot_5'],'quotes':stage['quotes'],'marks':stage['derivative_ticker'],
          'provenance':{'source':source_info,**market,'funding':stage['provenance']['funding'],
                        'official_minutes':{**min_info,'reconstructed_minutes_verified':len(audited)},'official_days':day_info}}
    (ROOT/'input1407.json.gz').write_bytes(gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode(),mtime=0))
    print(json.dumps(data['provenance'],indent=2))
