from bisect import bisect_right
from collections import Counter
import csv
from datetime import UTC, datetime
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
from io import StringIO
import json,sys
from pathlib import Path
from types import SimpleNamespace

repo,scratch,original_data,extra_eth=map(Path,sys.argv[1:])
sys.path.insert(0,str(repo/'research/round74-hedge4426'))
import verify_hedge4426 as prior
code,published=prior.source(original_data)
assert published['Ice_value']==published['Adjust_value']==20
assert published['Trade_value']==50 and published['Interval']==5
settings={**published,'Trade_symbols':'BTC,ETH'}
symbols=('BTC','ETH')

def check(path,expected):
    raw=path.read_bytes()
    assert sha256(raw).hexdigest()==expected
    return raw

def cached_june():
    manifest=json.loads(check(original_data/'archive-quotes-manifest.json',prior.MANIFEST_SHA))
    manifest['ETH']=json.loads((extra_eth/'eth-receipt.json').read_bytes())
    streams={}
    clocks={}
    for asset,folder in (('BTC',original_data),('ETH',extra_eth)):
        digest=manifest[asset]['bounded_slice_sha256']
        data=check(folder/f'{asset}.csv',digest)
        values=list(csv.DictReader(StringIO(data.decode())))
        clocks[asset]=[int(x['local_timestamp']) for x in values]
        assert clocks[asset]==sorted(clocks[asset])
        streams[asset]=values
    step=5_000_000
    result=[]
    for cut in range(prior.START_US+step,prior.END_US+1,step):
        offsets={asset:bisect_right(clocks[asset],cut)-1 for asset in symbols}
        if min(offsets.values())<0:
            continue
        result.append((cut,{asset:streams[asset][offsets[asset]] for asset in symbols}))
    return result,{asset:manifest[asset] for asset in symbols}

def sampled_day(folder,manifest_name):
    manifests=json.loads((folder/manifest_name).read_bytes())
    rows={m['symbol']:json.loads(check(folder/m['file'],m['sample_sha256'])) for m in manifests}
    result=[]
    for pair in zip(rows['BTC'],rows['ETH'],strict=True):
        b,e=pair
        assert b['decision_us']==e['decision_us']
        if b['quote'] and e['quote']:
            result.append((b['decision_us'],{'BTC':b['quote'],'ETH':e['quote']}))
    return result,{r['symbol']:r for r in manifests}

class FlatRuntime(prior.Runtime):
    def archive_get(self,url):
        if url.endswith('exchangeInfo'):
            # The signal callback reads neither of these conditional size-lattice fields.
            data={'symbols':[{'baseAsset':a,'filters':[{'tickSize':'0.01'},{'minQty':'0.001','stepSize':'0.001'}]} for a in symbols]}
            return SimpleNamespace(json=lambda:data)
        return super().archive_get(url)

def clock(value):
    return datetime.fromtimestamp(value/1_000_000,UTC).isoformat()

def terminates(value):
    divisor=value.denominator
    for base in (2,5):
        while divisor%base==0:
            divisor//=base
    return divisor==1

def run(samples,dated_rules):
    observer=FlatRuntime(code,settings,alias=True)
    observer.now=(samples[0][0]-5_000_000)/1_000_000
    ex=observer.scope['exchange']
    ex.GetAccount=lambda:{'Info':{'assets':[],'positions':[],'totalInitialMargin':'0',
                      'totalMaintMargin':'0','totalMarginBalance':'1000','totalWalletBalance':'1000','totalUnrealizedProfit':'0'}}
    ex.GetPosition=lambda:[]
    ex.GetRawJSON=lambda:'[]'
    observer.scope['json']=json
    observer.init()
    source_trade=observer.scope['trade']
    assert 'min' in source_trade.__code__.co_names and 'Ice_value' in source_trade.__code__.co_names
    attempts=[]
    max_skew={asset:D(0) for asset in symbols}
    def capture(asset,direction,value):
        quote=active[asset]
        level=D(quote['ask_price' if direction=='buy' else 'bid_price'])
        cap=min(D(str(value)),D(settings['Ice_value']))
        assert cap>0
        exact_qty=Fraction(cap)/Fraction(level)
        consequence=None
        if dated_rules:
            minimum=dated_rules[asset]
            if cap<minimum:
                consequence='quote budget below minimum'
            elif cap==minimum and not terminates(exact_qty):
                consequence='nonterminating base amount makes the truncated order smaller than the minimum'
            elif cap>=minimum:
                consequence='venue step would need individual verification'
        attempts.append({'symbol':asset,'direction':direction,'decision_utc':clock(cut),
                         'quote_received_utc':clock(int(quote['local_timestamp'])),
                         'requested_quote_before_cap':str(value),'source_capped_quote':str(cap),
                         'source_limit_price':str(level),'opening_admission_bound':consequence})
    observer.scope['trade']=capture
    for cut,active in samples:
        observer.now=cut/1_000_000
        for asset,row in active.items():
            assert row['symbol']==asset+'USDT'
            assert int(row['timestamp'])<=int(row['local_timestamp'])<=cut
            observer.snapshot[asset]={'symbol':row['symbol'],'bidPrice':row['bid_price'],'askPrice':row['ask_price']}
        observer.call('updateAccount')
        observer.call('updateTick')
        observer.call('stopLoss')
        observer.call('onTick')
        if cut!=samples[0][0]:
            assert observer.scope['assets']['BTC']['btc_price']==1
        for a in symbols:
            diff=D(str(observer.scope['assets'][a]['btc_diff']))
            max_skew[a]=max(max_skew[a],abs(diff))
    assert not any(c[0] in ('Buy','Sell','CancelOrder') for c in observer.calls)
    counts=Counter(f"{o['symbol']}:{o['direction']}" for o in attempts)
    timing={}
    for asset in symbols:
        events=[x for x in attempts if x['symbol']==asset]
        flips=[b for a,b in zip(events,events[1:]) if a['direction']!=b['direction']]
        timing[asset]={'first_by_side':{s:next((x for x in events if x['direction']==s),None) for s in ('buy','sell')},
                       'direction_change_count':len(flips),'first_two_direction_changes':flips[:2]}
    testable=Counter(o['opening_admission_bound'] for o in attempts if o['opening_admission_bound'])
    return {'start_utc':clock(samples[0][0]),'end_utc':clock(samples[-1][0]),'polls':len(samples),
            'max_abs_btc_index_deviation':{k:str(v) for k,v in max_skew.items()},
            'source_intents_by_symbol_side':dict(sorted(counts.items())),
            'source_intents':len(attempts),'intent_examples':attempts[:6],'admission_buckets':dict(testable),'intent_timing':timing,
            'qualified_held_positions':0}

june,old=cached_june()
december,new=sampled_day(scratch,'december-tape-receipts.json')
assert len(june)==192 and len(december)==2880
limits={'BTC':D(100),'ETH':D(20)}
d2020=run(june,{})
d2023=run(december,limits)
full_day,full_receipts=sampled_day(scratch/'june-full','june-full-tape-receipts.json')
assert len(full_day)==17279
full_june=run(full_day,{})
assert d2023['admission_buckets'].get('venue step would need individual verification',0)==0
describe=(
    f"The BTC/ETH-only setting produced {full_june['source_intents']} original-era and {d2023['source_intents']} post-rule intents. "
    "Binance's November 2023 BTC opening minimum exceeds the 20 USDT cap. "
    "The recorded ETH intents cannot reach 20 USDT at a finite decimal quantity on their observed limit prices. "
    "No intent qualifies for a closed historical BTC/ETH replay."
)
report={'id':4426,'coverage':[[4426,'Pending · BTC/ETH amount cap and dated venue floor checked',describe]],
        'results':[],'pinned_source_sha256':prior.CODE_SHA,
        'source_settings':{k:settings[k] for k in ('Trade_symbols','Trade_value','Adjust_value','Ice_value','Interval')},
        'scope':'The original signal, account and stop callbacks ran offline with flat positions. The adapter records trade intentions and applies exact quote-cap arithmetic. No trade function, accounts, historical acceptance or fills are attributed.',
        'opening_rule':{'date':'2023-11-02T10:00:00Z',
           'minimum_quote':{k:str(v) for k,v in limits.items()},
           'issuer':'https://www.binance.com/en/support/announcement/detail/e4384cba297a4bd2a154be644d5d76f9'},
        'june_2020':d2020,'june_2020_full_day':full_june,'december_2023':d2023,'june_receipts':old,'june_full_receipts':full_receipts,'december_receipts':new,
        'protocol_sha256':sha256((scratch/'protocol.md').read_bytes()).hexdigest()}
(scratch/'round129-4426-pair-eligibility.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
for key in ('june_2020','june_2020_full_day','december_2023'):
    v=report[key]
    print(key,v['polls'],v['max_abs_btc_index_deviation'],v['source_intents'],v['source_intents_by_symbol_side'],
          v['admission_buckets'])




