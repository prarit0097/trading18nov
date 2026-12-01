import csv,hashlib,io,json
from decimal import Decimal as D
from pathlib import Path
from datetime import datetime,UTC
from zipfile import ZipFile

HERE=Path(__file__).resolve().parent
R89=HERE.parents[1]/'round89'/'rsi2823'
R88=HERE.parents[1]/'round88'/'ngas3845'
MONTHS=(*(f'2023-{i:02}' for i in range(1,13)),'2024-01')
PUBLISHED_CASH=D('11860.637448914')-(D('13626.282')-D('651.76331'))
START=1673395200000
END=1705363200000
DAT=lambda n:json.loads((HERE/n).read_text(encoding='utf-8'))


def sha(f):return hashlib.file_digest(f.open('rb'),'sha256').hexdigest()

def unpack(folder,name):
    path=HERE/name if (HERE/name).is_file() else folder/name
    code=sha(path)
    assert code==path.with_suffix('.zip.CHECKSUM').read_text().split()[0]
    with ZipFile(path) as z:
        return ([list(r) for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r[0].isdigit()],code)


def closing_records(symbol):
    doc=DAT('native4098.json')[symbol]['models']
    selected=next(x for x in doc if x['mode']=='first complete UTC day' and x['source_cooldown'] and x['fill_policy']=='next-open' and x['price_offset']=='0.001')
    records=[r for r in selected['ledger'] if r['signal_complete_ms']<END]
    assert all(row['side']==('entry' if i%2==0 else 'close') for i,row in enumerate(records))
    return records


def utc(ms):return datetime.fromtimestamp(ms/1000,UTC).isoformat(timespec='milliseconds')


def run(symbol,records):
    rates={}; marks={}; hashes={}
    for m in MONTHS:
        folder=HERE if symbol=='ETHUSDT' or m in ('2023-01','2023-02','2023-12') else R89 if m.startswith('2023') else R88
        fname=f'{symbol}-fundingRate-{m}.zip'
        data,code=unpack(folder,fname)
        rates.update({int(row[0]): D(row[2]) for row in data})
        hashes[fname]=code
        fname=('markPriceKlines-' if folder==R88 else 'mark-')+f'{symbol}-1m-{m}.zip'
        data,code=unpack(folder,fname)
        # Keep only minutes possibly used at the eight-hour boundaries or daily equity checks.
        for row in data:
            if min(int(row[0])%28800000, 28800000-int(row[0])%28800000)>30*60000:continue
            marks[int(row[0])]=tuple(map(D,row[1:5]))
        hashes[fname]=code
    fp=f'{symbol}-native-funding.json'
    feed=DAT(fp); check=sha(HERE/fp); hashes[fp]=check
    native={row[0]:D(row[4])/D(10**8) for row in feed['data'] if isinstance(row,list)}
    assert feed['detail']['symbol']==symbol[:-4]+'_USDT.funding'
    verified_overlap=[(t,rate,native[t]) for t,rate in rates.items() if START<=t<END and t in native]
    assert len(verified_overlap)>=1100
    diff=[(t,str(a),str(b)) for t,a,b in verified_overlap if a!=b]
    print(symbol, 'rate mismatch',len(diff),diff[:8],flush=True)
    q=DAT(f'{symbol}-native-swap.json'); qidx=DAT(f'{symbol}-native-index.json')
    swap_scale=D(10**q['detail']['quotePrecision']);index_scale=D(10**qidx['detail']['quotePrecision'])
    native_swap={row[0]:tuple(D(x)/swap_scale for x in row[1:5]) for row in q['data']}
    native_index={row[0]:tuple(D(x)/index_scale for x in row[1:5]) for row in qidx['data']}
    fallback_folder=HERE.parents[1]/'round88'/'fmz5530'
    fallback_name=f'mark-{symbol}-1h-2023-02-24.zip'
    data,code=unpack(fallback_folder,fallback_name)
    hourly={int(row[0]): tuple(map(D,row[1:5])) for row in data}
    hashes[fallback_name]=code
    assert max(abs(a-b) for _,a,b in verified_overlap)<=D('.00000001')
    md_rates={'official':rates,'FMZ':native}
    gaps=set()
    ledgers=[]
    tail=records[-1:] if len(records)%2 else []
    paired=list(zip(records[::2],records[1::2]))
    for window in ('bar-open-after-funding','bar-open-before-funding','orders-two-seconds-after-open'):
        for name,d in md_rates.items():
            for mark_method in ('official preceding mark close','official funding minute mark open','FMZ index hour open','FMZ index preceding hour close','FMZ swap hour open','FMZ swap preceding hour close'):
                by_pair=[]; local=[]
                for op,cl in paired:
                    t0=op['signal_complete_ms'];t1=cl['signal_complete_ms']
                    net=D(0); used=[]; lower=upper=D(0)
                    for stamp,rate in d.items():
                        n=round(stamp/28_800_000)*28_800_000
                        if window=='bar-open-after-funding': use=t0<n<=t1
                        elif window=='bar-open-before-funding': use=t0<=n<t1
                        else: use=t0+2000<=stamp<t1+2000
                        if not use:continue
                        mark_left=marks.get(n-60000)
                        mark_right=marks.get(n)
                        if mark_left is None:
                            gaps.add((utc(n),'prior'))
                            mark_left=hourly.get(n-3600000) or native_index[n-3600000]
                        if mark_right is None:
                            gaps.add((utc(n),'at funding'))
                            mark_right=hourly.get(n) or native_index[n]
                        prices={'official preceding mark close':mark_left[3],'official funding minute mark open':mark_right[0],
                                'FMZ index hour open':native_index[n][0],'FMZ index preceding hour close':native_index[n-3600000][3],
                                'FMZ swap hour open':native_swap[n][0],'FMZ swap preceding hour close':native_swap[n-3600000][3]}
                        price=prices[mark_method]
                        pick=sorted((-rate*min(mark_left[2],mark_right[2]),-rate*max(mark_left[1],mark_right[1])))
                        lower+=pick[0];upper+=pick[1]
                        credit=-rate*price;net+=credit
                        used.append({'millisecond':stamp,'rate':rate,'mark':price,'credit_usdt':credit})
                    gross=D(cl['price'])-D(op['price']);fee=(D(cl['price'])+D(op['price']))*D('.0001')
                    by_pair.append({'open':utc(t0),'close':utc(t1),'open_price':op['price'],'close_price':cl['price'],
                                    'quantity_btc_or_eth':1,'gross':gross,'fees':fee,'funding':net,'funding_bounds':[lower,upper],
                                    'net':gross-fee+net,'funding_events':used})
                total=sum(row['funding'] for row in by_pair)
                ledgers.append({'funding_model':(window,name,mark_method),'trades':by_pair,'funding':total,
                                'remaining':PUBLISHED_CASH-total if symbol=='BTCUSDT' else None})
    public=next(r for r in ledgers if r['funding_model']==('orders-two-seconds-after-open','official','official funding minute mark open'))
    if symbol=='BTCUSDT': sorted_res=sorted(ledgers,key=lambda x:abs(x['remaining']))
    else: sorted_res=ledgers
    cols=[(x['funding_model'],str(x['funding']),str(x['remaining'])) for x in sorted_res[:10]]
    print(symbol,'trades',len(paired),'open',bool(tail),cols)
    return {'best':sorted_res[:1] if symbol=='BTCUSDT' else [],'portable_selected':public,'comparisons':[{k:v for k,v in x.items() if k!='trades'} for x in sorted_res],
            'official_minute_mark_gaps':sorted(gaps),
            'funding_rate_rows_agree_or_small':{'paired':len(verified_overlap),'different':diff},'archive_hashes':hashes,
            'time_bin_tail':tail,'fees_no_valuation':sum(D(x['price'])*D('.0001') for x in records),'gross_market':sum(D(x['gross']) for x in records)}


combined={}
for symbol in ('BTCUSDT','ETHUSDT'):
    combined[symbol]=run(symbol,closing_records(symbol))
(HERE/'cash4098.json').write_text(json.dumps(combined,indent=2,default=str)+'\n',encoding='utf-8')
