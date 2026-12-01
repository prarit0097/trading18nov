from datetime import datetime,timezone
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile
from hashlib import file_digest,sha256
from html import unescape
import csv,gzip,io,json,re

root=Path(__file__).resolve().parent
read=lambda n:json.loads((root/n).read_bytes())
zread=lambda n:json.loads(gzip.decompress((root/n).read_bytes()))
iso=lambda n:datetime.fromtimestamp(n/1_000_000,timezone.utc).isoformat()
def dig(name):
    with (root/name).open('rb') as stream: return file_digest(stream,'sha256').hexdigest()
native=zread('native1204.json.gz')
assert (root/'native1204.json.gz').read_bytes()==(root/'repeat1204.json.gz').read_bytes()
f=zread('runtime-input1204.json.gz')
archives=read('archive-downloads.json')
tape_registry=read('trade-downloads.json')
assert dig('runtime-input1204.json.gz')==native['runtime_input_sha256']
assert native['source_canonical_sha256']=='63a3109b8be1f6c7d04adeaed86a0592c1143d856462fbd3e8a689506dfe3aba'
assert native['default_settings']['runMode']==0
evidence=[]
for file,url in [('publisher-20220704.html','20220704055327'),('publisher-20221127.html','20221127051148')]:
    page=(root/file).read_text(encoding='utf8')
    body=unescape(re.search(r'<pre[^>]*>(.*?)</pre>',page,re.S)[1])
    norm='\n'.join(x.rstrip() for x in body.splitlines()).strip()
    assert sha256(norm.encode()).hexdigest()==native['source_canonical_sha256']
    evidence.append({'publisher_snapshot':'https://web.archive.org/web/'+url+'id_/https://www.fmz.com/strategy/365407','public_capture_sha256':dig(file),'matching_normalized_source_sha256':native['source_canonical_sha256']})

def load_trades(file):
    assert dig(file)==tape_registry[file]['sha256']
    out=[]
    with gzip.open(root/file,'rt',newline='') as stream:
        for row in csv.DictReader(stream):
            out.append((int(row['timestamp']),row['id'],row['side'],D(row['price']),D(row['amount'])))
    return out
def quote_at_times(file,times):
    assert dig(file)==archives['downloads'][file]['sha256']
    timestamps=sorted(times)
    i=0
    before=None
    out={}
    with gzip.open(root/file,'rt',newline='') as raw:
        for row in csv.DictReader(raw):
            v=max(int(row['timestamp']),int(row['local_timestamp']))
            while i<len(timestamps) and v>timestamps[i]:
                assert before is not None
                out[timestamps[i]]=before
                i+=1
            if i==len(timestamps):break
            if not all(row[f'{d}[{a}].{k}'] for d in ('bids','asks') for a in range(5) for k in ('price','amount')):
                continue
            before=(v,D(row['bids[0].price']),D(row['asks[0].price']),D(row['asks[0].amount']))
    assert len(out)==len(timestamps)
    return out
details=[]
for w in f['windows']:
    c=next(c for c in native['cases'] if c['active'] and c['scene']==w['product'])
    default=next(c for c in native['cases'] if not c['active'] and c['scene']==w['product'])
    assert not default['makerOrders'] and not default['forwarded']
    assert len(c['makerOrders'])>0 and not c['sourceFills'] and not c['forwarded'] and c['currentBaseInventory']==0
    orders=[]
    fee={'Binance':D('.00075'),'Huobi':D('.0009')}[w['names'][0]]
    bids={0:c['triple_first_depth'][0],-1:c['triple_last_depth'][0]}
    w0,v0=bids[0][4:6]
    pre_spread=(D(str(v0))*(1-fee)-D(str(w0))*(1+fee))/(D(str(v0))*(1-fee))
    assert pre_spread>=D('.005')
    w1,v1=bids[-1][4:6]
    observed_terminal_spread=(D(str(v1))*(1-fee)-D(str(w1))*(1+fee))/(D(str(v1))*(1-fee))
    if c['reason']=='交易对差价比例过小':assert observed_terminal_spread<D('.005')
    raw=load_trades(w['files'][0].replace('-book5','-trades'))
    top=quote_at_times(w['files'][0],{o['accepted'] for o in c['makerOrders']})
    for o in c['makerOrders']:
        px=D(str(o['limit']))
        stamp,bid,ask,ask_qty=top[o['accepted']]
        assert stamp==o['book'][0] and ask==D(str(o['book'][3][0][0])) and bid==D(str(o['book'][2][0][0]))
        assert ask>px
        finish=next((x['effective'] for x in c['cancelled'] if x['id']==o['id']),w['end'])
        assert o['filled']==0
        competing=[v for v in raw if o['accepted']<=v[0]<=finish and v[2]=='sell' and v[3]<=px]
        assert competing==[],(w['product'],o['id'],competing)
        later=[v for v in raw if v[0]>finish and v[2]=='sell' and v[3]<=px]
        orders.append({'limit':float(px),'size_eth':o['size'],'accepted_utc':iso(o['accepted']),'end_utc':iso(finish),
            'maker_active_at_observation_cutoff':o['status']==0,'nonmarketable_causal_ask_at_acceptance':float(ask),
            'eligible_sell_prints_until_accept_cancel_or_cutoff':0,'later_same_day_reachable_volume_eth_at_fixed_limit':float(sum((v[4] for v in later),D(0))),
            'first_later_reachable_sell_utc':iso(later[0][0]) if later else None})
    details.append({'route':w['product'],'test_mode_orders':0,'active_orders':len(orders),
        'safety_end':c['reason'],'qualification_fee_adjusted_maker_spread':str(pre_spread),
        'terminal_causal_maker_spread':str(observed_terminal_spread),'orders':orders})
assert sum(c['active_orders'] for c in details)==7
direct=next(w for w in f['windows'] if w['product'][0]=='ETHTUSD')
raw=load_trades(direct['files'][0].replace('-book5','-trades'))
official='official-ETHTUSD-2022-06-01.zip'
assert (root/(official+'.CHECKSUM')).read_text(encoding='utf8').split()[0]==dig(official)
with ZipFile(root/official) as z:
    assert z.testzip() is None
    with z.open(z.namelist()[0]) as f0:
        canonical={row[0]:(int(row[4])*1000,'sell' if row[5].lower()=='true' else 'buy',D(row[1]),D(row[2])) for row in csv.reader(io.TextIOWrapper(f0)) if row[0].isdigit()}
assert len(canonical)>=len(raw)
assert all((ts,side,price,qty)==canonical[tid] for ts,tid,side,price,qty in raw)
assert all(not direct['t0']<=tick[0]<direct['t0']+5_000_000 for tick in canonical.values())
out={'id':1204,'isolated_repeats_match':True,'receipt_sha256':dig('native1204.json.gz'),
     'archived_publisher_source_matches':evidence,'official_ethtusd_trade_count':len(canonical),
     'signed_tardis_ethtusd_prints_matching_official':len(raw),'ethtusd_no_prints_first_five_seconds':True,
     'native_cases':details}
(root/'verified-native1204.json').write_bytes((json.dumps(out,ensure_ascii=False,indent=2)+'\n').encode())
print(json.dumps({'source':evidence,'counts':(len(raw),len(canonical)),
                  'case_count':len(details),'active_maker_orders':sum(x['active_orders'] for x in details)},ensure_ascii=True))
