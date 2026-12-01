from decimal import Decimal as D
from hashlib import sha256,file_digest
from pathlib import Path
from zipfile import ZipFile
import csv,gzip,io,json,tarfile

p=Path(__file__).resolve().parent
jr=lambda f:json.loads((p/f).read_bytes())
g=lambda f:json.loads(gzip.decompress((p/f).read_bytes()))
def check_near(x,y):
    assert abs(D(str(x))-D(str(y)))<D('0.0000000000001'),(x,y)
def digest(target):
    with (p/target).open('rb') as f: return file_digest(f,'sha256').hexdigest()
r=g('run635.json.gz')
raw=(p/'run635.json.gz').read_bytes()
assert raw==(p/'rerun635.json.gz').read_bytes()
assert digest('input635.json.gz')==r['staged_input_sha256']
bounds=g('input635.json.gz')
assert r['args']=={**bounds['source_default_args'],'CType':1}
a=r['args']
assert a['TriggerPrice']==2000 and a['OrderPrice']==2005 and a['StopLossTrigger']==1800 and a['StopOrderPrice']==1790
for f in bounds['verified_raw_archive_provenance']['books']:
    assert digest(f['local'])==f['file_sha256']
for f in bounds['verified_raw_archive_provenance']['trades']:
    assert digest(f['name'])==f['sha256']
fragments=[]
for day in (10,11):
    with ZipFile(p/f'trade{day}.zip') as z:
        with z.open(z.namelist()[0]) as f:
            fragments.extend([x for x in csv.DictReader(io.TextIOWrapper(f)) if x['instrument_name']==bounds['market']])
assert len(fragments)==sum(x['n_signed_market_rows'] for x in bounds['verified_raw_archive_provenance']['trades'])
byid={int(row['trade_id']):row for row in fragments}
assert len(fragments)==len(byid)
for t,trid,side,p100,v in bounds['tape']:
    raw_trade=byid[trid]
    assert t==int(raw_trade['created_time'])
    assert side=={'buy':1,'sell':-1}[raw_trade['side']]
    assert p100==D(raw_trade['price'])*100 and v==D(raw_trade['size'])

def verify_top(day,order_subset):
    stamps=sorted({o['accepted'] for o in order_subset})
    snapshots={}
    with tarfile.open(p/f'orderbooks{day}.tar.gz','r|gz') as z:
        member=z.next()
        assert member.name.startswith(bounds['market'])
        bid,ask={},{}
        prior=None
        i=0
        with z.extractfile(member) as source:
            for binary in source:
                frame=json.loads(binary)
                tm=int(frame['ts'])
                while i<len(stamps) and stamps[i]<tm:
                    assert prior is not None and prior<=stamps[i]<tm
                    a=min(ask)
                    b=max(bid)
                    snapshots[stamps[i]]=[prior,int(b*100),int(a*100),bid[b],ask[a]]
                    i+=1
                if i==len(stamps):
                    break
                if frame['action']=='snapshot':
                    bid.clear()
                    ask.clear()
                assert frame['instId']==bounds['market']
                for key,levels in [('bids',bid),('asks',ask)]:
                    for px,q,_ in frame[key]:
                        value=D(px)
                        amount=int(D(q))
                        if amount:
                            levels[value]=amount
                        else:
                            levels.pop(value,None)
                prior=tm
    assert len(snapshots)==len(stamps)
    for o in order_subset:
        assert o['orderbook']==snapshots[o['accepted']]
        assert o['accepted']-o['orderbook'][0]<=250
    return snapshots
entry_books=verify_top(10,[x['orders'][0] for x in r['runs']])
stop_books=verify_top(11,[x['orders'][1] for x in r['runs']])
annotated=[]
for x in r['runs']:
    ent,stop=x['orders']
    assert ent['ticker_trade'][3]>200000 and stop['ticker_trade'][3]<=180000
    assert all(o['sent']+x['latency_ms']==o['accepted'] and o['qty']==1 for o in x['orders'])
    assert ent['orderbook'][2]>200500
    entry_fill=ent['fill']
    stop_fill=stop['fill']
    assert entry_fill['ms']>ent['accepted']
    signed=byid[entry_fill['witness'][1]]
    assert signed['side']=='sell' and D(signed['price'])<2005 and D(signed['size'])>=1
    assert int(signed['created_time'])==entry_fill['ms']==bounds['first_signed_sell_below_entry'][0]
    assert entry_fill['price']==2005 and not entry_fill['taker']
    assert stop_fill['taker'] and stop_fill['ms']==stop['accepted']==x['source_return_ms']
    q=stop_books[stop['accepted']]
    assert q[3]>=1 and q[1]>=179000 and D(str(stop_fill['price']))==D(q[1])/100
    assert x['score']['ending_contract_position']==0
    top=x['external_margin_fixture_events'][0]
    assert top['ms']==entry_fill['ms']+5000 and top['increase_eth']==bounds['supplemental_isolated_margin_in_model_eth']
    assert x['unmodified_nominal_10x_no_extra_margin_counterfactual_first_below_current_tier_line']['ms']<stop['sent']
    face=D(str(bounds['face_usd']))
    open_px=D(str(entry_fill['price']))
    close_px=D(str(stop_fill['price']))
    gross=face*(1/open_px-1/close_px)
    fees=D('0.0002')*face/open_px+D('0.0005')*face/close_px
    net=gross-fees
    boot=D('0.02')
    peak=boot
    dd=D(0)
    dd_fraction=D(0)
    marked_path=x['same_contract_last_trade_path']
    entry_fee=D('.0002')*face/open_px
    for row in marked_path:
        if row['position']:
            wallet=boot-entry_fee
            upl=face*(1/open_px-1/D(str(row['last_usd'])))
        else:
            wallet=boot if row['ms']<entry_fill['ms'] else boot+net
            upl=D(0)
        val=wallet+upl
        check_near(row['equity_eth'],val)
        peak=max(peak,val)
        dd=max(dd,peak-val)
        dd_fraction=max(dd_fraction,(peak-val)/peak)
    check_near(x['score']['gross_eth'],gross)
    check_near(x['score']['fee_eth'],fees)
    check_near(x['score']['net_eth'],net)
    check_near(x['score']['absolute_last_trade_marked_drawdown_eth'],dd)
    check_near(x['score']['fractional_last_trade_marked_dd'],dd_fraction)
    nominal_liq=open_px*(1+D('.02')+D('.0005'))/D('1.1')
    zero_mmr_bankruptcy_level=open_px/D('1.1')
    supported_margin=face/(open_px*10)+D('.005')
    alternate_liq=face*(1+D('.02')+D('.0005'))/(supported_margin+face/open_px)
    assert nominal_liq>zero_mmr_bankruptcy_level>1800>alternate_liq
    annotated.append({'latency_ms':x['latency_ms'],'closed':1,'win_gross':int(gross>0),'win_net':int(net>0),
        'gross_eth':float(gross),'fee_eth':float(fees),'net_eth':float(net),
        'open_fill_ms':entry_fill['ms'],'exit_fill_ms':stop_fill['ms'],'drawdown_closed_eth':float(-net),
        'drawdown_last_trade_marked_eth':float(dd),'drawdown_last_trade_marked_pct':float(dd_fraction),
        'current_tier_10x_est_liq_usd':float(nominal_liq),'unfunded_10x_zero_maintenance_bankruptcy_usd':float(zero_mmr_bankruptcy_level),
        'supplemented_current_tier_est_liq_usd':float(alternate_liq)})
out={'id':635,'exact_two_sandbox_replay_hash':sha256(raw).hexdigest(),'native_signed_trade_rows_total':len(fragments),
 'native_signed_trade_rows_through_test':len(bounds['tape']),'checked_two_independent_official_raw_book_member_reads':True,
 'checked_limit_fill_receipts_and_decimal_inverse_accounting':True,
 'conditional_results':annotated}
(p/'verified635.json').write_bytes((json.dumps(out,indent=2)+'\n').encode())
print(json.dumps(out))
