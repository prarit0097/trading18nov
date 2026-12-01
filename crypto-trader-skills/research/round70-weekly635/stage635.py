from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import csv,gzip,hashlib,io,json,re,tarfile

root=Path(__file__).resolve().parent
product='ETH-USD-250314'
fmt=lambda t:datetime.fromtimestamp(t/1000,timezone.utc).isoformat()
ms=lambda y,m,d,h=0,minute=0,s=0:int(datetime(y,m,d,h,minute,s,tzinfo=timezone.utc).timestamp()*1000)
start=ms(2025,3,10,0,0,10)
end=ms(2025,3,11,1)
sealed_docs=json.loads((root/'publisher-arguments.json').read_bytes())
assert sealed_docs['types']['OrderAmount']=='int'
assert (root/'635.md').read_bytes().startswith(b'\n> Name')
archive_api=json.loads((root/'module4-eea.okx.com.json').read_bytes())
alt_api=json.loads((root/'module4-us.okx.com.json').read_bytes())
main=archive_api['data'][0]['details'][0]
assert main==alt_api['data'][0]['details'][0]
assert main['instFamily']=='ETH-USD' and main['instType']=='FUTURES'
tiers=json.loads((root/'maintenance-tiers.json').read_bytes())['data']
tier=next(x for x in tiers if x['instFamily']=='ETH-USD' and x['tier']=='1')
assert tier['mmr']=='0.02'
current_products=json.loads((root/'living-contracts.json').read_bytes())['data']
assert all(x['ctType']=='inverse' and x['ctVal']=='10' and x['ctValCcy']=='USD' and x['ctMult']=='1' for x in current_products)
assert json.loads((root/'mark-direct.json').read_bytes())['code']=='51001'

def sha(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def cent(v):
    p=D(v)*100
    assert p==int(p),(v,p)
    return int(p)
def integer(v):
    p=D(v)
    assert int(p)==p
    return int(p)
def collect_trade_day(n):
    source=root/f'trade{n}.zip'
    path=f'https://static.okx.com/cdn/okex/traderecords/trades/daily/202503{n}/ETH-USD-futureschain-trades-2025-03-{n}.zip'
    with ZipFile(source) as z:
        item=z.namelist()[0]
        assert z.testzip() is None
        with z.open(item) as f:
            r=list(csv.DictReader(io.TextIOWrapper(f)))
    rows=[[int(x['created_time']),int(x['trade_id']),1 if x['side']=='buy' else -1,cent(x['price']),integer(x['size'])]
          for x in r if x['instrument_name']==product]
    rows.sort(key=lambda row:(row[0],row[1]))
    assert all(row[4]>0 and row[3]>0 for row in rows)
    assert all(b[1]>a[1] and b[0]>=a[0] for a,b in zip(rows,rows[1:]))
    return rows, {'name':source.name,'url':path,'sha256':sha(source),'member':item,'n_signed_market_rows':len(rows),'first_utc':fmt(rows[0][0]),'last_utc':fmt(rows[-1][0])}
a,record10=collect_trade_day(10)
b,record11=collect_trade_day(11)
assert a[-1][0]<b[0][0]
tape=[r for r in a+b if start-180_000<=r[0]<=end+1000]
startup=next(r for r in reversed(tape) if r[0]<=start)
assert startup[3]>2000_00
entry_reach=next(r for r in tape if r[0]>start and r[2]==-1 and r[3]<2005_00 and r[4]>=1)
stop_reach=next(r for r in tape if r[0]>entry_reach[0] and r[3]<=1800_00)
assert stop_reach[0]<end
quote_windows={
  10:[('startup',start-3_000,start+5_000),('first_strict_entry_cross',entry_reach[0]-3_000,entry_reach[0]+5_000)],
  11:[('stop_trigger',stop_reach[0]-5_000,stop_reach[0]+12_000)],
}
print('Scope',fmt(start),fmt(end),'entry opportunity',entry_reach,'stop opportunity',stop_reach,flush=True)

def books(day):
    source=root/f'orderbooks{day}.tar.gz'
    headers=(root/f'orderbooks{day}.headers').read_text(encoding='utf8')
    lengths=re.findall(r'^Content-Length:\s*(\d+)',headers,re.I|re.M)
    assert lengths and int(lengths[-1])==source.stat().st_size,(lengths,source.stat().st_size)
    confirmed=next(x for x in main['groupDetails'] if x['filename'].endswith(f'2025-03-{day}.tar.gz'))
    window_rows={key:[] for key,_,_ in quote_windows[day]}
    included_before=set()
    bounds=quote_windows[day]
    previous=None
    snapshots=0
    seq_rows=0
    bids={}
    asks={}
    end_last=max(w[2] for w in bounds)
    def observe():
        bp=max(bids)
        ap=min(asks)
        assert 0<bp<ap,(previous,bp,ap)
        return [previous,bp,ap,bids[bp],asks[ap]]
    with tarfile.open(source,'r|gz') as tar:
        match=tar.next()
        assert match.name==f'{product}-L2orderbook-400lv-2025-03-{day}.data'
        with tar.extractfile(match) as data:
            for line in data:
                row=json.loads(line)
                assert row['instId']==product
                t=int(row['ts'])
                assert previous is None or t>=previous,(previous,t)
                if t>end_last: break
                if previous is not None:
                    for key, lo, hi in bounds:
                        if t>=lo and key not in included_before:
                            window_rows[key].append(observe())
                            included_before.add(key)
                if row['action']=='snapshot':
                    assert seq_rows==0 or row['bids'] and row['asks']
                    snapshots+=1
                    bids.clear()
                    asks.clear()
                else:
                    assert row['action']=='update' and snapshots>=1
                for side,bank in [('bids',bids),('asks',asks)]:
                    for quote in row[side]:
                        p=cent(quote[0])
                        q=integer(quote[1])
                        if q:bank[p]=q
                        else:bank.pop(p,None)
                previous=t
                seq_rows+=1
                for key,lo,hi in bounds:
                    if lo<=t<=hi:
                        window_rows[key].append(observe())
    assert snapshots>=1
    assert all(window_rows[k][0][0]<=lo and window_rows[k][-1][0]>hi-200 for k,lo,hi in bounds)
    return window_rows,{'url':confirmed['url'],'local':source.name,'file_sha256':sha(source),'complete_bytes':source.stat().st_size,
      'exact_instrument_member':match.name,'member_bytes':match.size,'n_reconstructed_update_rows_before_cut':seq_rows,'n_snapshots':snapshots,
      'official_catalog_group':confirmed}
b0,prov0=books(10)
b1,prov1=books(11)
ranges={**b0,**b1}
assert len(ranges)==3
params={r[0]:0 if isinstance(r[3],str) and r[3].startswith('$$$__list__$$$') else r[3] for r in sealed_docs['arguments']}
assert params=={'CType':0,'ContractType':0,'OpType':0,'MLevel':0,'TriggerType':0,'TriggerPrice':2000,'OrderPrice':2005,
                'OrderAmount':1,'StopLossTrigger':1800,'StopOrderPrice':1790,'LoopInterval':300}
payload={'id':635,'source_default_args':params,'later_scope':'2025-03-10/11, explicitly published USD mode on subsequent compatible exchange family',
   'market':product,'expiry_utc':'2025-03-14T08:00:00Z','start_ms':start,'end_ms':end,'venue_latency_ms':[25,50,150],
   'limit_model':'at arrival, cross at recorded best or rest; maker subsequently fills against strict through-open print only',
   'leverage_requested':10,'research_wallet_eth':0.02,'supplemental_isolated_margin_in_model_eth':0.005,
   'supplemental_delay_after_entry_fill_ms':5000,'mmr_sensitivity_current_tier':float(tier['mmr']),
   'fee_maker_rate':0.0002,'fee_taker_rate':0.0005,'face_usd':10,'tape':tape,'book_windows':ranges,
   'initial_trade':startup,'first_signed_sell_below_entry':entry_reach,'first_stop_print':stop_reach,
   'verified_raw_archive_provenance':{'trades':[record10,record11],'books':[prov0,prov1]},
   'official_mark_api':'Exact expired instrument returns 51001. Marks shown in research trace are same-contract last trades; no original exchange mark or liquidation receipt.',
}
(root/'input635.json.gz').write_bytes(gzip.compress(json.dumps(payload,separators=(',',':')).encode(),mtime=0))
print('Checksums',[(x['local'],x['file_sha256'],x['n_reconstructed_update_rows_before_cut']) for x in (prov0,prov1)],'structural cases',[(k,len(v)) for k,v in ranges.items()],flush=True)
