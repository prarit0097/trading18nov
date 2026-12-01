"""Pin both XMaxZone versions and one causal Binance BTCUSDT perp window."""

import ast
import csv
import gzip
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
DAY=int(datetime(2022,5,1,tzinfo=UTC).timestamp())*1_000_000
BEGIN=DAY+(16*60+15)*60_000_000
END=DAY+(23*60+55)*60_000_000
WARM=BEGIN-120_000_000
TARDIS='https://datasets.tardis.dev/v1/binance-futures'
BINANCE='https://data.binance.vision/data/futures/um'
VERSIONS={4415:(322284,'a4cc7058f39841bbba51d81686def72ef01862034575c1ec6830a9231f14e101'),
          4416:(322060,'75b0b0ee2982efac29bc3cdfcecb387fb5d48b733dfde98e927a3dbed2d7b234')}
FILES={'trades':'trades','quotes':'quotes','book':'book_snapshot_5','marks':'derivative_ticker'}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def source(strategy):
    publisher,digest=VERSIONS[strategy]
    doc=(ROOT/f'{strategy}.md').read_bytes()
    assert sha(doc)==digest
    body=doc.decode().replace('\r\n','\n').split('``` python\n',1)[1].split('\n```',1)[0].strip()
    raw=(ROOT/f'author-{publisher}.html').read_bytes()
    page=raw.decode()
    marker='window.__reactRouterContext.streamController.enqueue('
    start=page.rfind(marker,0,page.rfind('def Process'))
    assert start>=0
    tree=json.loads(json.JSONDecoder().raw_decode(page[start+len(marker):])[0])
    assert body==tree[tree.index('source')+1].replace('\r\n','\n').strip()
    args={r[0].split('@')[0]:r[3] for r in json.loads(tree[tree.index('args')+1])}
    expect={'value':150,'pct':.01,'Show':True,'Interval':2,'LogInterval':600}
    if strategy==4415:
        expect.update(target=False,target_price=1000)
    assert args==expect
    ast_nodes=list(ast.walk(ast.parse(body)))
    allowed=['time','requests','math']+(['pandas'] if strategy==4416 else [])
    assert [x.name for node in ast_nodes if isinstance(node,ast.Import) for x in node.names]==allowed
    assert not any(isinstance(n,ast.ImportFrom) or isinstance(n,ast.Name) and n.id in ('pd','eval','exec','open') for n in ast_nodes)
    return {'body':body,'args':args,'pinned_document_sha256':digest,'body_sha256':sha(body.encode()),
            'publisher_snapshot_sha256':sha(raw),'publisher_url':f'https://www.fmz.com/strategy/{publisher}'}


def exact(signal, factor):
    scaled=D(signal)*factor
    assert scaled==int(scaled),(signal,factor)
    return int(scaled)


def market(kind):
    file=ROOT/f'{kind}.csv.gz'
    records=[]
    removed=0
    previous_received=0
    with gzip.open(file,'rt',newline='') as stream:
        csv_rows=csv.reader(stream)
        fields=next(csv_rows)
        assert fields[:4]==['exchange','symbol','timestamp','local_timestamp']
        for venue,symbol,event,arrived,*row in csv_rows:
            assert (venue,symbol)==('binance-futures','BTCUSDT')
            event,arrived=int(event),int(arrived)
            assert arrived>=previous_received
            previous_received=arrived
            if arrived>=END:
                break
            at=max(event,arrived)
            if not WARM<=at<END:
                continue
            if kind=='trades':
                trade_id,side,p,q=row
                assert side in ('buy','sell')
                body=[int(trade_id),int(side=='buy'),exact(p,100),exact(q,1000)]
                assert body[-2]>0 and body[-1]>0
            elif kind=='marks':
                if not row[-1]:
                    continue
                body=[float(row[-1])]
            else:
                if kind=='quotes':
                    q,p,l,r=row
                    row=[p,q,l,r]
                body=[exact(x,100 if i%2==0 else 1000) if x else 0 for i,x in enumerate(row)]
                if min(body[:4])<=0 or body[0]<=body[2]:
                    removed+=1
                    continue
                assert all(a<b for a,b in zip(body[0::4],body[4::4]))
                assert all(a>b for a,b in zip(body[2::4],body[6::4]))
            records.append([at,event,arrived,*body])
    records.sort(key=lambda r:(r[0],r[3]) if kind=='trades' else (r[0],r[2]))
    if kind=='trades':
        assert len({r[3] for r in records})==len(records)
    assert records[0][0]<BEGIN and records[-1][0]>END-30_000_000
    return records,{'url':f'{TARDIS}/{FILES[kind]}/2022/05/01/BTCUSDT.csv.gz','sha256':sha(file.read_bytes()),
                    'compressed_bytes':file.stat().st_size,'valid_scoped_rows':len(records),'excluded_invalid':removed,
                    'first_avail_us':records[0][0],'last_avail_us':records[-1][0]}


def official_zip(file, checksum, url):
    checksum_value=(ROOT/checksum).read_text().split()[0]
    assert sha((ROOT/file).read_bytes())==checksum_value
    with ZipFile(ROOT/file) as z:
        name,=z.namelist()
        rows=[r for r in csv.reader(z.read(name).decode().splitlines()) if r[0].isdigit()]
    return rows,{'url':url,'sha256':checksum_value,'row_count':len(rows)}


if __name__=='__main__':
    scripts={fmt:source(fmt) for fmt in VERSIONS}
    market_results={kind:market(kind) for kind in FILES}
    raw_prices=[r[5] for r in market_results['trades'][0]]
    market_results['trades'][1]['prints_outside_new_order_tick']=sum(p%10!=0 for p in raw_prices)
    assert market_results['trades'][1]['prints_outside_new_order_tick']/len(raw_prices)<.001
    market_results['trades'][1]['historical_new_order_tick_reference']='https://www.binance.com/en/support/announcement/detail/81e6795b0bae49828cbd52479094a987'
    for mode in ('quotes','book'):
        market_results[mode][1]['level_prices_outside_new_order_tick']=sum(p%10!=0 for r in market_results[mode][0] for p in r[3::2])
    dates,ohlc=official_zip('BTCUSDT-May.zip','BTCUSDT-May.checksum',BINANCE+'/daily/klines/BTCUSDT/1m/BTCUSDT-1m-2022-05-01.zip')
    relevant=[r for r in dates if BEGIN<=int(r[0])*1000<END]
    ohlc.update(selected_open=relevant[0][1],selected_high=str(max(D(r[2]) for r in relevant)),
                selected_low=str(min(D(r[3]) for r in relevant)),selected_close=relevant[-1][4])
    funding,meta=official_zip('funding.zip','funding.checksum',BINANCE+'/monthly/fundingRate/BTCUSDT/BTCUSDT-fundingRate-2022-05.zip')
    funding_times=[int(r[0])*1000 for r in funding]
    assert not any(BEGIN<=t<END for t in funding_times)
    meta.update(inside_scope=0,prior_us=max(t for t in funding_times if t<BEGIN),next_us=min(t for t in funding_times if t>=END))
    packed={'begin':BEGIN,'end':END,'warm':WARM,'scripts':scripts,
            'provenance':{'candle_scope_screen':ohlc,'funding':meta,**{k:v[1] for k,v in market_results.items()}},
            **{k:v[0] for k,v in market_results.items()}}
    wire=json.dumps(packed,separators=(',',':'),ensure_ascii=False).encode()
    (ROOT/'input4415.json.gz').write_bytes(gzip.compress(wire,mtime=0))
    print(json.dumps(packed['provenance'],indent=2))
