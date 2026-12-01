import csv, hashlib, json, re, runpy, sys
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup

HERE=Path(__file__).resolve().parent
STAGE=HERE.parent.parent/'round94'/'ng4021'
D=Decimal
UTC=timezone.utc
LATENCY_MS=100
MAX_STALE_MS=1000
FEE=D('0.0005')
END=datetime(2023,9,12,tzinfo=UTC)
SEED=D('50000')
EXPECTED=[
    ['2023-08-13T01:00:00+00:00',1,'2023-08-11T21:00:00+00:00','2023-08-11T21:00:00+00:00'],
    ['2023-08-30T21:00:00+00:00',-1,'2023-08-30T21:00:00+00:00','2023-08-30T21:00:00+00:00'],
    ['2023-09-05T21:00:00+00:00',1,'2023-09-05T21:00:00+00:00','2023-09-05T21:00:00+00:00'],
]

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def funded_receipts(mark, rates, entry, exit, side):
    rows=[{'time_ms':t,'rate':rate,'mark':mark[t//60000*60000][0],'signed_usdt':-side*rate*mark[t//60000*60000][0]}
          for t,rate in rates.items() if entry<t<=exit]
    return rows,sum((x['signed_usdt'] for x in rows),D(0))

def eia(path):
    out={}
    soup=BeautifulSoup(path.read_bytes(),'html.parser')
    for tr in soup.select('tr'):
        cols=[x.get_text(' ',strip=True) for x in tr.select('td')]
        if len(cols)!=6:continue
        label=re.match(r'^(2023) ([A-Za-z]{3})-\s*(\d+)\s+to\s+',cols[0])
        if not label:continue
        d=datetime.strptime(' '.join(label.groups()),'%Y %b %d').date()
        for i,v in enumerate(cols[1:]):
            if v and v not in {'NA','-','--'}:
                out[d+timedelta(days=i)]=D(v)
    return out

def broker_companion():
    official=json.loads((HERE/'official4021-intake.json').read_text())
    assert official['sample-current-control-EURUSD-H1-2023']['is_gzip'] is True
    assert all(official[f'sample-quote-{s}-{tf}-2023']['http']==404 for s in ('NGAS','NATGAS') for tf in ('D1','H1'))
    assert 'NATGAS' in (HERE/'fxcm-symbols.md').read_text(encoding='utf-8')
    daily1=eia(HERE/'eia-ng1.html')
    daily2=eia(HERE/'eia-ng2.html')
    start=date(2023,8,23)
    end=date(2023,8,29)
    with (STAGE/'ng-daily.csv').open(encoding='utf8') as f:
        near={date.fromisoformat(r['date']):D(r['close']) for r in csv.DictReader(f)}
    daily={d.isoformat():{'EIA_first':daily1[d],'EIA_second':daily2[d],'Trading_Commodity_near':near[d]}
           for d in sorted(daily1) if start<=d<=end and d in daily2 and d in near}
    assert daily['2023-08-24']['Trading_Commodity_near']==daily['2023-08-24']['EIA_first']==D('2.519')
    assert daily['2023-08-25']['Trading_Commodity_near']==daily['2023-08-25']['EIA_second']==D('2.657')
    assert daily['2023-08-25']['EIA_first']==D('2.540')
    with (STAGE/'ng-60m.csv').open(encoding='utf8') as f:
        hours={r['datetime_et']:r for r in csv.DictReader(f) if r['datetime_et'].startswith('2023-08-24 ')}
    assert '2023-08-24 17:00' not in hours
    before=hours['2023-08-24 16:00']
    after=hours['2023-08-24 18:00']
    assert D(before['close'])==D('2.515')
    assert D(after['open'])==D('2.637')
    return {
        'source_notes': {
            'July_FXCM_Israel_notice':'https://www.fxcm.com/il/client-notifications/25-07-23/',
            'August_FXCM_Israel_notice':'https://www.fxcm.com/il/client-notifications/22-08-23/',
            'FXCM_UK_product':'https://www.fxcm.com/uk/help/commodities-ngas/',
            'TradingView_symbol':'https://www.tradingview.com/symbols/NGAS/',
            'EIA_settlement_definitions':'https://www.eia.gov/dnav/ng/TblDefs/ng_pri_fut_tbldef2.asp',
            'EIA_near':'https://www.eia.gov/dnav/ng/hist/rngc1d.htm',
            'EIA_second':'https://www.eia.gov/dnav/ng/hist/rngc2d.htm',
        },
        'historic_FXCM_Israel_NGAS_contract_expiries': {
            '2023-08':'2023-07-25','2023-09':'2023-08-25','2023-10':'2023-09-25'
        },
        'limits':[
            'Notices are first-party, dated customer contract metadata, not historical quote data or proof of FMZ/TradingView vendor routing. Their generic 17:15 New York close should not establish the exact NGAS chart-feed roll clock; current UK product guidance gives 17:00 and current notes say Fridays use a 16:45 bid/ask.',
            'FXCM vends history via ForexConnect, but the free static sample did not deliver either tested commodity symbol. Current TradingView attribution does not pin this 2023 FMZ source.'
        ],
        'daily_proof':daily,
        'nearby_hourly_gap':{'last_pre_gap':before,'first_post_gap':after,'change':D(after['open'])-D(before['close']),
             'interpretation':'Published proxy has a gap at Aug24 18:00 New York; the next attached trade-date settlement matches the second NYMEX contract rather than the expiring one that FXCM lists through Aug25. This does not identify the CFD chart timestamps or overnight quote basis.'},
        'direct_http_intake':official,
        'artifact_sha256':{n:sha(HERE/n) for n in ('fxcm-symbols.md','fxcm-candledata.md','eia-ng1.html','eia-ng2.html','eia-definitions.html','official4021-intake.json')},
    }

def witness(symbol, instant, side, desired):
    dt=datetime.fromisoformat(instant)
    intent=int(dt.timestamp()*1000)
    arrival=intent+LATENCY_MS
    n=f'{symbol}-bookTicker-{dt.date().isoformat()}.zip'
    p=HERE/n
    checksum=p.with_suffix('.zip.CHECKSUM').read_text().split()[0]
    assert sha(p)==checksum
    selected=None
    following=None
    prefix_seconds={str(t).encode('ascii') for t in range(arrival//1000-2,arrival//1000+4)}
    with ZipFile(p) as z,z.open(z.namelist()[0]) as raw:
        columns=tuple(raw.readline().decode('ascii').strip().split(','))
        assert columns==('update_id','best_bid_price','best_bid_qty','best_ask_price','best_ask_qty','transaction_time','event_time')
        residue=b''
        while block:=raw.read(4*1024*1024):
            merged=residue+block
            lines=merged.split(b'\n')
            residue=lines.pop()
            for r in lines:
                r=r.rstrip(b'\r')
                if r[-13:-3] not in prefix_seconds:
                    continue
                row=dict(zip(columns,r.decode('ascii').split(','),strict=True))
                event=int(row['event_time'])
                i=int(row['update_id'])
                if event<arrival and (selected is None or (event,i)>(int(selected['event_time']),int(selected['update_id']))):
                    selected=row
                elif event>=arrival and (following is None or (event,i)<(int(following['event_time']),int(following['update_id']))):
                    following=row
            if following is not None and lines and int(lines[-1].rstrip(b'\r')[-13:])>arrival+3000:
                break
    assert selected is not None and following is not None
    assert int(selected['transaction_time'])<=int(selected['event_time'])<arrival<=int(following['event_time'])
    side_column='ask' if side>0 else 'bid'
    px=D(selected[f'best_{side_column}_price'])
    capacity=D(selected[f'best_{side_column}_qty'])
    fresh=arrival-int(selected['event_time'])<=MAX_STALE_MS
    assert D(selected['best_bid_price'])<D(selected['best_ask_price'])
    return {'intent_ms':intent,'assumed_arrival_ms':arrival,'target_position':side,'base_qty':desired,'side':side_column,
            'pre_arrival_BBO':selected,'first_post_arrival_BBO':following,'price':px,'capacity':capacity,
            'top_fully_supports_modeled_order':fresh and capacity>=desired,'fresh':fresh,
            'archive_sha256':checksum,'archive_url':f'https://data.binance.vision/data/futures/um/daily/bookTicker/{symbol}/{n}'}

def crypto(symbol, mkt):
    orders=[witness(symbol, t, side, qty) for (t,side,_,_),qty in zip(EXPECTED, [1,2,2], strict=True)]
    placed=[]
    closed=[]
    for w in orders:
        if not w['top_fully_supports_modeled_order']:
            break
        if placed:
            old=placed[-1]
            side=old['target_position']
            gross=(w['price']-old['price'])*side
            fees=FEE*(w['price']+old['price'])
            details,funding=funded_receipts(mkt['mark'],mkt['funding'],old['assumed_arrival_ms'],w['assumed_arrival_ms'],side)
            closed.append({'entry_ms':old['assumed_arrival_ms'],'exit_ms':w['assumed_arrival_ms'],
                'position':side,'gross':gross,'fee':fees,'after_fee':gross-fees,'funding':funding,'net':gross-fees+funding,'funding_receipts':details})
        placed.append(w)
    result={'quote_witnesses':orders,'modeled_executed_prefix_orders':len(placed),'closed_diagnostic':closed,'whole_proxy_path_supported_at_top':len(placed)==len(orders)}
    if placed:
        tail=placed[-1]
        if len(placed)==len(orders):
            horizon=int(END.timestamp()*1000)
        else:
            horizon=orders[len(placed)]['assumed_arrival_ms']
        minute=(horizon//60000-1)*60000
        details,funding=funded_receipts(mkt['mark'],mkt['funding'],tail['assumed_arrival_ms'],horizon,tail['target_position'])
        exit_mark=mkt['mark'][minute][1]
        result['ending_open_or_unresolved']={'side':tail['target_position'],'entry':tail['price'],'last_complete_mark':exit_mark,
                                     'cutoff_ms':horizon,'funding':funding,'funding_receipts':details}
    if not closed:
        result['closed_metrics']=None
    else:
        balance=peak=SEED
        dd=D(0)
        for trade in closed:
            balance+=trade['net']
            peak=max(peak,balance)
            dd=max(dd,peak-balance)
        result['closed_metrics']={'trade_count':len(closed),'net_wins':sum(t['net']>0 for t in closed),
                                  'gross':sum(t['gross'] for t in closed),'after_fees':sum(t['after_fee'] for t in closed),
                                  'net':balance-SEED,'closed_drawdown_usdt':dd}
    return result

def main():
    old=json.loads((STAGE/'fmz-native-round94-4021-ngas-clock.json').read_text(encoding='utf-8'))
    c=next(x for x in old['diagnostic_proxy_only']['rows'] if x['timing']=='confirmed' and x['ny_h4_start_modulo4']==2 and x['assumed_publisher_display_utc_offset']==0)
    assert c['exposure_path']==EXPECTED
    assert all(datetime.fromisoformat(h)<=datetime.fromisoformat(t) and datetime.fromisoformat(d)<=datetime.fromisoformat(t) for t,_,d,h in EXPECTED)
    base=runpy.run_path(str(STAGE/'verify4021.py'))
    diag={s:crypto(s,base['market'](s)) for s in ('BTCUSDT','ETHUSDT')}
    result={
        'status':'pending_no_score','strategy_id':4021,'authored_feed':None,
        'required_for_original':['Exact FMZ resolver identity, dated daily and 240-minute closes and chart availability times',
            'Native loading or equivalent attestations on settings plus closure of the opposite-signal position'],
        'prior_report_sha256':sha(STAGE/'fmz-native-round94-4021-ngas-clock.json'),
        'source_document_sha256':sha(STAGE/'source4021.md'),
        'broker_provenance':broker_companion(),
        'bounded_CME_proxy_BBO_execution_diagnostic':{
            'selection':'Prior tested 18:00-aligned New York H4 phase 2 UTC-clock causal case, chosen before archive price inspection. Same-unit ETH is a disclosed alternate market.',
            'confirmed_events':EXPECTED, 'top_of_book_assumption':'One-unit from flat and two units on opposite target reversal, static last venue event strictly before the assumed submit time plus 100 ms, freshness <=1s, require displayed side capacity. Stop at first unsupported order; no future selection or depth invention.',
            'cost_model':'Assumed 5 bps taker fees per leg, dated archive funding and one-minute mark, closed net drawdown from 50,000 USDT, no arbitrary terminal liquidation.',
            'symbols':diag,
             'authored_scope_limit':'NG near contract archive is explicitly a proxy and does not reproduce #4021 exact native feed. BBO is recorded market evidence conditional on the proxy clock, not historical strategy execution. Host rules/depth beyond first unsupported quote remain unverified.',
        },
        'native_metrics':{'closed':None,'win_rate':None,'gross':None,'after_fees':None,'net':None,'drawdown':None},
    }
    p=HERE/(sys.argv[1] if len(sys.argv)>1 else 'fmz-native-round98-4021-fxcm-roll-and-crypto-book.json')
    p.write_text(json.dumps(result,default=str,indent=2)+'\n',encoding='utf-8')
    print(p.name,sha(p))
    for symbol,data in diag.items():
        print(symbol,[(x['price'],x['capacity'],x['top_fully_supports_modeled_order']) for x in data['quote_witnesses']], data['closed_metrics'])

if __name__=='__main__':
    main()


