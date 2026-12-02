"""Verify an additional native BCH market window compatible with dated CMC public capture."""
from collections import Counter
from decimal import Decimal as D
from gzip import decompress
from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
RESEARCH = ROOT.parents[1]
CMC_SHA = 'da60d621a93f1cc648f5530bd31a2e3e5b67478c8e48d2f3f6eeffe6e9bf521a'
MARKETS_SHA = '8bb3a592cfa1a60ab2dd578d1d7cb071804d2c5de243c65a22b3dc2f3b7efca1'
CMC_RECEIVE = '2019-10-01T00:17:15.0000000Z'
END = '2019-10-01T00:18:00.0000000Z'
GATE = D('.015')


def checked(path,digest):
    data=path.read_bytes()
    assert sha256(data).hexdigest()==digest, path
    return data


cmc=RESEARCH/'round71'/'hedge642'/'v2-full-cmc-20191001001715.json'
article=RESEARCH/'round109'/'legacy642'/'642.md'
source=checked(article,'15796d64a8ac503d51cc215f13c64e8ac0201746b10817f1b7e3133625634f6f')
for required in (b'https://api.coinmarketcap.com/v2/ticker/825/',b'BCH_USDT:4',b'BCH_USDT:3',b'cdiff>target_bofu',b'A_last*USDT_r'):
    assert required in source
provider=json.loads(checked(cmc,CMC_SHA),parse_float=D)
quote=provider['data']['825']
assert quote['symbol']=='USDT' and quote['last_updated']==1569888977
fx=quote['quotes']['USD']['price']
assert fx==D('1.0041648564')
receipts=json.loads(checked(ROOT/'bch-oct1-capture-manifest.json',MARKETS_SHA))
assert len(receipts)==4
observations=[]
counts=Counter()
for receipt in receipts:
    assert receipt['status']==200
    raw=decompress(checked(ROOT/receipt['file'],receipt['file_sha256']))
    assert sha256(raw).hexdigest()==receipt['decoded_sha256'] and len(raw)==receipt['decoded_size']
    prefix=f"2019-10-01T00:{receipt['minute']:02d}:"
    previous=prefix
    for line in raw.splitlines():
        if not line.strip():
            counts['disconnect_lines']+=1
            continue
        stamp,body=line.decode().split(' ',1)
        assert stamp.startswith(prefix) and stamp>=previous
        previous=stamp
        packet=json.loads(body)
        kind=packet['table']
        counts[kind]+=1
        if packet.get('action')=='partial':
            counts['native_depth_snapshots']+=1
        for row in packet['data']:
            assert row['instrument_id']==receipt['market'] and row['timestamp'][:23]<=stamp[:23]
            if kind.endswith('/ticker'):
                observations.append((stamp, receipt['market'], row))


def evaluate(stamp,state):
    spot,future=state['BCH-USDT'], state['BCH-USD-191004']
    p,q=D(spot['last']),D(future['last'])
    spread=(q-p*fx)/(p*fx)
    return {'as_of_utc':stamp,'spot':spot,'future':future,'source_abs_basis_pct':str(abs(spread)*100),
            'signed_basis_pct':str(spread*100),'source_gate_exceeded':abs(spread)>GATE}


state={}
series=[]
for received,market,packet in sorted(observations):
    if received>=END:
        break
    if received>=CMC_RECEIVE and not series:
        assert len(state)==2
        series.append(evaluate(CMC_RECEIVE,state))
    state[market]={**{key:packet[key] for key in ('instrument_id','last','best_bid','best_ask','timestamp')},'received':received}
    if received>=CMC_RECEIVE:
        series.append(evaluate(received,state))
assert series and series[0]['spot']['last']=='226.62' and series[0]['future']['last']=='226.8'
assert not any(row['source_gate_exceeded'] for row in series)
report={'id':642, 'classification':'Pending','results':[],
        'native_alternate_route':{'spot':'BCH-USDT','futures':'BCH-USD-191004','weekly_delivery_date':'2019-10-04',
            'source_precision_entries_for_BCH_USDT_verified':True,'modeled_gate_abs_pct':'1.5',
            'capture_manifest_sha256':MARKETS_SHA,'raw_packet_counts':dict(counts),'pair_count':len(series),
            'first_pair':series[0],'max_abs_basis':max(series,key=lambda x:D(x['source_abs_basis_pct'])),
            'last_pair':series[-1], 'evaluation_pairs':series},
        'external_quote':{'kind':'Archived issuer v2 full-ticker body, Tether record selected without changing price',
            'direct_exact_single_ticker_helper_response':False,'archive_url':'https://web.archive.org/web/20191001001715id_/https://api.coinmarketcap.com/v2/ticker/',
            'as_of_capture_utc':CMC_RECEIVE,'publisher_last_updated_utc':'2019-10-01T00:16:17Z',
            'price':str(fx),'last_updated':quote['last_updated'],'body_sha256':CMC_SHA},
        'published_bch_usdc_timing':{'notice_quote_contemporary_news_url':'https://www.xinjiapo.news/news/279492',
            'notice_quote_planned_launch_utc':'2020-03-26T07:00:00Z','independent_market_monitor_url':'https://listedon.org/en/exchange/okex?page=24',
            'independent_market_monitor_observation_utc':'2020-03-26T07:09:00Z',
            'coinmarketcap_legacy_shutdown_utc_date':'2020-03-05','coinmarketcap_issuer_notice':'https://pro.coinmarketcap.com/migrate/'},
        'remaining':'Exact single endpoint body sequence and FMZ receipt path, an eligible synchronized entry with compatible order acceptance, both fees and attributable unwind or same-contract delivery plus spot release.',
        'scope':'Market screen at and immediately after an independently dated full-ticker response. Native ticker top quotes are preserved. Depth updates were captured without anchor snapshot, and the historical exact helper request and order lifecycle remain unverified.'}
encoded=(json.dumps(report,indent=2)+'\n').encode()
(ROOT/'round119-642-bch-oct1-native-screen.json').write_bytes(encoded)
print(sha256(encoded).hexdigest(),len(series),dict(counts),series[0]['signed_basis_pct'],max(D(row['source_abs_basis_pct']) for row in series))