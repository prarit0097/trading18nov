from hashlib import sha256
import json
from pathlib import Path
import sys

folder=Path(sys.argv[1])
inputs={}
for name in ('candidate-receipt.json','later-triggers.json','later-issuer-quote-probe.json',
             'later-depth-receipts.json','earlier-hour-receipts.json','may23-exit-anchor.json'):
    raw=(folder/name).read_bytes()
    inputs[name]=(json.loads(raw),sha256(raw).hexdigest())
candidate,ticks,issuer,depth,preceding,exit_proof=(v[0] for v in inputs.values())
assert len(candidate['selected'])*2==len(ticks)==len(issuer)==len(depth)==8
assert candidate['candidate_count']==18 and candidate['distinct_exit_count']==7
assert all(x['http']==404 for x in issuer)
assert set(x['day'] for x in ticks)==set(x['day'] for x in issuer)
assert len(preceding)==7 and not any(x['in_hour_prior_snapshots'] for x in preceding)
assert all(d['day']==t['day'] and d['cutoff_ms']==t['trade_ms']+40 and
           d['causal_boundary']['native_id_link'] for d,t in zip(depth,ticks,strict=True))
assert [r['day'] for r in depth if r['in_hour_prior_snapshots']]==['2026-05-23']
assert exit_proof['raw_sha256']==depth[-1]['sha256'] and exit_proof['anchored']
assert exit_proof['conservative_eligible_bid_levels']==[]
assert exit_proof['snapshot_attempts'][0]['linked_messages']==1502
assert exit_proof['signed_bid_depletion_prints']==12
report={'id':2954,'results':[],
        'coverage':[[2954,'Pending · four later ZigZag windows checked against native depth',
         'All eight signed triggers and boundary sequence links verified. Seven legs lack a pre-cut snapshot in their execution or preceding hour. The May 23 exit has 1,502 linked messages from a snapshot, but after 12 signed sell prints no conservative bid capacity can be established within its anchored range. No complete fill pair qualifies.']],
        'inputs_sha256':{k:v[1] for k,v in inputs.items()},
        'scanned_daily_rows':candidate['daily_history_rows'],
        'windows_tested':candidate['selected'],
        'trigger_legs_verified':len(ticks),
        'depth_hours_verified':len(preceding)+len(depth),
        'full_fill_pairs_verified':0,
        'sources':{'source':'https://www.fmz.com/strategy/430572',
                   'signed_tape_and_daily':'https://github.com/binance/binance-public-data',
                   'parquet_metadata':'https://www.cryptohftdata.com/docs/rest-orderbook',
                   'native_book_algorithm':'https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/How-to-manage-a-local-order-book-correctly'},
        'scope':'Alternative time windows on Binance USD-M BTCUSDT only. No new P&L or original FMZ broker ledger.'}
(folder/'round126-2954-later-window-evidence.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('Verified and packaged eight signed trigger legs across four candidates')
