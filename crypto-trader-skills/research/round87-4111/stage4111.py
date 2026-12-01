"""Bind Drexel's archived source, public lineage and causal replay inputs."""
import csv
from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parent
DAY=86_400_000
MINUTE=60_000
QUARTER=15*MINUTE
H4=16*QUARTER


def stamp(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=UTC).timestamp()*1000)


START=stamp('2023-11-11')-8*60*MINUTE
STOP=stamp('2023-12-11')-8*60*MINUTE
HISTORY=stamp('2023-11-09')
ORIGINAL='64f5462fed9d68ae9076827f9905e3f0639635f87d7db744cf1839ec7a5691d0'
PIN='c576a80d643f4a06c681e9c44ea9b1cba1e13bc0bfb07f9647fbefe5ecfc0788'


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def source(doc):
    assert digest(doc)==PIN
    upstream=ROOT/'tradingview-drexel-source.json'
    original=json.loads(upstream.read_bytes())
    assert original['scriptAccess']=='open_no_auth' and original['created']==original['updated']
    assert sha256(original['source'].encode()).hexdigest()==ORIGINAL
    body,=re.findall(r'(?ms)^```[ \t]*pinescript[^\n]*\n(.*?)^```',doc.read_text(encoding='utf8'))
    body=re.sub(r'(?ms)^/\*backtest\n.*?^\*/\n*','',body).strip()
    before=[r.rstrip() for r in original['source'].strip().splitlines()]
    after=[r.rstrip() for r in body.splitlines()]
    assert len(before)==len(after)
    assert sum(l!=r for l,r in zip(before,after))==19
    profile=before[1]
    assert all(s in profile for s in ('default_qty_value=10000','initial_capital=1000','commission_value=2'))
    before[1]=after[1]
    for i,line in enumerate(before):
        before[i]=line.replace('security(tickerid,','request.security(syminfo.tickerid,')
    assert before==after
    assert 'c3a = nz(c3a[1])' in body and 'Length(mod)=>(mod*c3a)+Length2' in body
    assert all(line in body for line in ('strategy.entry("Long",true,when=x1)', 'strategy.close("Long",y1)',
                                          'strategy.entry("Short",false,when=y1)', 'strategy.close("Short",x1)'))
    return {'pinned_export_sha256':PIN,'public_original_sha256':ORIGINAL,'public_response_sha256':digest(upstream),
            'line_changes':{'strategy_profile':1,'security_namespace':18},'version':'2'}


def market(symbol,timeframe):
    rows=[]
    manifest=[]
    count=MINUTE if timeframe=='1m' else QUARTER
    for month,days in (('2023-11',30),('2023-12',31)):
        name=f'{symbol}-{timeframe}-{month}.zip'
        path=ROOT/name
        sha, filename=path.with_suffix('.zip.CHECKSUM').read_text().split()
        assert name==filename and digest(path)==sha
        with ZipFile(path) as file:
            [member]=file.namelist()
            with io.TextIOWrapper(file.open(member), encoding='ascii') as text:
                part=[(int(x[0]),*map(D,x[1:6])) for x in csv.reader(text) if x[0].isdigit()]
        assert len(part)==days*DAY//count
        rows.extend(part)
        manifest.append({'file':name,'sha256':sha,'rows':len(part),
            'url':f'https://data.binance.vision/data/futures/um/monthly/klines/{symbol}/{timeframe}/{name}'})
    assert all(a[0]+count==b[0] for a,b in zip(rows,rows[1:]))
    return rows,manifest


def aggregate(rows,timeframe,source_step):
    n=timeframe//source_step
    assert len(rows)%n==0 and rows[0][0]%timeframe==0
    output=[]
    for i in range(0,len(rows),n):
        q=rows[i:i+n]
        output.append((q[0][0],q[0][1],max(r[2] for r in q),min(r[3] for r in q),q[-1][4],sum(r[5] for r in q)))
    return output


def make_gates(chart,lows,previous_days):
    state={policy:{'long':[],'short':[]} for policy in ('developing','prior','projected')}
    high=low=day=None
    for bar in chart:
        t=bar[0]
        bucket=t//DAY*DAY
        oh,ol=bar[2:4]
        if day!=bucket:
            day=bucket
            high,low=oh,ol
        else:
            high,low=max(high,oh),min(low,ol)
        if t<START:
            continue
        earlier=previous_days[bucket-DAY]
        complete=previous_days[bucket]
        sub=min(lows[t])
        assert sub==ol
        refs={'developing':(high,low),'prior':earlier,'projected':complete}
        for key,(rh,rl) in refs.items():
            if ol==max(sub,rl): state[key]['long'].append(t)
            if oh==rh: state[key]['short'].append(t)
    return state


def compare_tape(cuts):
    archive = ROOT / 'BTCUSDT-aggTrades-2023-11-10.zip'
    expected, name = archive.with_suffix('.zip.CHECKSUM').read_text().split()
    assert name == archive.name and digest(archive) == expected
    buckets = {published[0]: [] for published, _ in cuts}
    with ZipFile(archive) as z, io.TextIOWrapper(z.open(z.namelist()[0]), encoding='ascii') as stream:
        for row in csv.DictReader(stream):
            when = int(row['transact_time'])
            bucket = when // QUARTER * QUARTER
            if bucket in buckets:
                assert row['is_buyer_maker'] in ('true', 'false')
                buckets[bucket].append((when, int(row['agg_trade_id']), D(row['price']), D(row['quantity'])))
    windows = []
    for published, minute in cuts:
        fills = buckets[published[0]]
        assert all((a[0], a[1]) < (b[0], b[1]) for a, b in zip(fills, fills[1:]))
        prices = [fill[2] for fill in fills]
        observed = (prices[0], max(prices), min(prices), prices[-1], sum(x[3] for x in fills))
        assert observed[:3] == published[1:4]
        windows.append({'timestamp': published[0], 'publisher_15m': published[1:], 'rebuilt_1m': minute[1:],
                        'trade_tape': observed, 'events': len(fills), 'first': fills[0], 'last': fills[-1]})
    assert len(windows) == 2 and windows[0]['events'] == 20485 and windows[1]['events'] == 10744
    assert all(START <= w['timestamp'] < STOP for w in windows)
    assert windows[0]['trade_tape'][3] != windows[0]['publisher_15m'][3]
    assert windows[1]['trade_tape'][:4] == windows[1]['publisher_15m'][:4]
    return {'sha256': expected, 'url': f'https://data.binance.vision/data/futures/um/daily/aggTrades/BTCUSDT/{name}',
            'columns': ['open', 'high', 'low', 'close', 'base volume'], 'windows': windows}


def main(doc):
    packet = {
        'source': source(doc), 'start': START, 'end': STOP, 'markets': {}, 'results': [],
        'coverage': [[4111, 'Pending - Drexel hosted calculation and fill clock',
                      'Original TradingView source, FMZ profile changes and UTC+08 terminal candle are verified. '
                      'Public BTC archives disagree on two early quarters; trade tape resolves several extrema but leaves a close discrepancy. '
                      'Causal daily inputs and legacy projected inputs change signal gates. Native evaluation and order arbitration remain unverified.']],
    }
    png = ROOT / 'chart-4111.png'
    assert digest(png) == '659f907fded891ac5115b8945611c41e5cb79741543b232f0d5a7b1ccbecf9fc'
    for symbol in ('BTCUSDT','ETHUSDT'):
        quarter,q=market(symbol,'15m')
        minute,m=market(symbol,'1m')
        # Full published archives are independently available, including the
        # unused final three UTC quarters after the local-hour cutoff.
        rebuilt=aggregate(minute,QUARTER,MINUTE)
        cuts=[(a,b) for a,b in zip(quarter,rebuilt,strict=True) if a[1:5]!=b[1:5]]
        if symbol == 'BTCUSDT':
            packet['archive_differences'] = compare_tape(cuts)
        else:
            assert not cuts
        daily=aggregate(quarter,DAY,QUARTER)
        full={r[0]:r[2:4] for r in daily}
        limited=[r for r in quarter if HISTORY<=r[0]<STOP]
        chart=aggregate(limited,H4,QUARTER)
        minuted={}
        for block in (QUARTER,2*QUARTER,4*QUARTER,8*QUARTER,H4):
            for candle in aggregate(limited,block,QUARTER):
                end=candle[0]+block
                if end%H4==0:
                    minuted.setdefault(end-H4,[]).append(candle[3])
        assert all(len(value)==5 for value in minuted.values())
        gates=make_gates(chart,minuted,full)
        if symbol=='BTCUSDT':
            last=chart[-1]
            assert last[0]==stamp('2023-12-10T12:00:00')
            assert last[1:5]==tuple(map(D,('43760.1','44039.7','43750','43945.4')))
            assert last[5]==D('27497.949')
            assert last == aggregate([x for x in minute if STOP-H4 <= x[0] < STOP], H4, MINUTE)[0]
            packet['publisher_clock']={'last_bar_start_utc':last[0],'local_saved_cutoff_utc':STOP,
                'publisher_chart_url': 'https://www.fmz.com/upload/asset/13379417cb32fc47592.png',
                'publisher_chart_sha256': digest(png), 'archive_ohlc': last[1:5],
                'reported_status_last_trade_local':'2023-12-10 20:02:01','archive_volume':last[5],
                'publisher_volume':'27497.86','quote_volume_delta':last[5]-D('27497.86')}
        packet['markets'][symbol] = {
            'bar_count': sum(START <= x[0] < STOP for x in chart),
            'market_files': q+m,
            'compared_15m_rows': len(quarter),
            'gates': {key: {side: len(times) for side, times in value.items()} for key, value in gates.items()},
            'developing_vs_projected_gate_changes': {
                side: len(set(gates['developing'][side]) ^ set(gates['projected'][side]))
                for side in ('long', 'short')
            },
        }
        assert packet['markets'][symbol]['bar_count'] == 180
        print(symbol,[(key,len(v['long']),len(v['short'])) for key,v in gates.items()])
    (ROOT/'fmz-round87-4111-lineage-clock.json').write_text(json.dumps(packet, default=str, indent=2)+'\n', encoding='utf8', newline='\n')


if __name__=='__main__':
    main(Path(sys.argv[1]))
