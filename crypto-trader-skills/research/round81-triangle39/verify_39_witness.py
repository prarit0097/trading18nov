from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
import csv,json,requests,sys

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
manifest=json.loads((root/'witness39-depth-manifest.json').read_bytes())
cut=round(datetime.fromisoformat(manifest['witness']['asof_utc']).timestamp()*1_000_000)
start,stop=manifest['clip_bound_us']

def view(row):
    file=root/row['file']
    assert sha256(file.read_bytes()).hexdigest()==row['sha256']
    with file.open(newline='') as lines: events=list(csv.DictReader(lines))
    assert len(events)==row['rows']
    assert all(x['symbol']==row['symbol'] and x['exchange']==row['venue'] for x in events)
    assert all(int(a['local_timestamp'])<=int(b['local_timestamp']) for a,b in zip(events,events[1:]))
    assert max(int(x['local_timestamp']) for x in events)<=stop
    causally_available=[x for x in events if int(x['local_timestamp'])<=cut]
    lane=f"{row['venue']}:{row['symbol']}"
    if row['kind']=='book_snapshot_5':
        top=causally_available[-1]
        names=['asks[0].price','asks[0].amount','bids[0].price','bids[0].amount']
        return ['top',lane,{'latest_decoded_bbo':{key:top[key] for key in names},'at_exchange_us':int(top['timestamp']),'at_receive_us':int(top['local_timestamp']),'exchange_to_receive_us':int(top['local_timestamp'])-int(top['timestamp']),'rows':len(events),'rows_at_or_before_cut':len(causally_available)}]
    selected=[x for x in causally_available if int(x['local_timestamp'])>=start]
    grouping={label:{'rows':sum(x['side']==label for x in selected),'base_total':str(sum((D(x['amount']) for x in selected if x['side']==label),D('0')))} for label in ('buy','sell')}
    tail=causally_available[-1]
    return ['prints',lane,{'last_causally_available_print':tail,'recorded_rows_before_cut_in_selected_6s':len(selected),'six_second_taker_side_groups':grouping,'exchange_to_receive_us':int(tail['local_timestamp'])-int(tail['timestamp'])}]

observations=[view(r) for r in manifest['clips']]
upper={lane:ob for kind,lane,ob in observations if kind=='top'}
flows={lane:ob for kind,lane,ob in observations if kind=='prints'}
lanes=[':'.join(spec) for spec in manifest['route']]
for decoded,prior in zip([upper[l] for l in lanes],manifest['witness']['lanes'],strict=True):
    top=decoded['latest_decoded_bbo']
    for p,q in [('ask','asks[0].price'),('ask_size','asks[0].amount'),('bid','bids[0].price'),('bid_size','bids[0].amount')]:
        assert D(top[q])==D(str(prior[p]))
    assert decoded['at_receive_us']<=cut and (cut-decoded['at_receive_us'])<5_000_000
assert upper[lanes[0]]['exchange_to_receive_us']>4*3600*1_000_000
assert flows[lanes[0]]['exchange_to_receive_us']>4*3600*1_000_000
assert all(upper[lane]['exchange_to_receive_us']<500_000 for lane in lanes[1:])
a,b,c=[upper[key]['latest_decoded_bbo'] for key in lanes]
q=D('0.1'); required_b_spend=q*D(b['asks[0].price']); required_c_base=required_b_spend/D(c['bids[0].price'])
assert D(a['bids[0].amount'])>=q and D(b['asks[0].amount'])>=q and D(c['bids[0].amount'])>=required_c_base
spread=D(a['bids[0].price'])-D(b['asks[0].price'])/D(c['bids[0].price'])
assert abs(spread-D(str(manifest['witness']['gap_btc_per_eth'])))<D('0.000000000000001')
assert spread < D('0.0007')
ack={'raw_gap_btc_per_eth':str(spread),'source_required_strict_gap_btc_per_eth':'0.0007','hypothetical_presize_if_only_the_unchanged_source_amount_is_applied':{'A_ETH_sell':str(q),'B_quote_USDT_buy':str(required_b_spend),'C_BTC_sell':str(required_c_base)},'capacity_conclusion':'All three displayed sizes cover the dimensional quantities under this raw view. The origin timestamps of the books do not line up, the trigger is false, and no fills can be inferred.'}
result={'market':manifest['route'],'cut_receive_utc':manifest['witness']['asof_utc'],'quotes_decoded_at_cut':upper,'archived_prints':flows,'input_manifest':manifest['clips'],'source_threshold_and_sizes':ack,'independence_limit':'Journal reads from separate normalized quote, five-level book and signed-print files of the same recorder. The timestamp mismatch is directly observed. The capture files do not identify its infrastructure cause.'}
out=root/'verified39-witness.json';out.write_text(json.dumps(result,indent=2)+'\n');print('verified historical top, displayed sizes and dual-clock limits',sha256(out.read_bytes()).hexdigest())
