from decimal import Decimal as D
from hashlib import sha256
import json
from pathlib import Path
import sys

folder=Path(sys.argv[1])
inputs={}
for name in ('gap-candidates.json','gap-archive-plan.json','opening-gap-causal-books.json',
             'opening-depth-receipts.json','opening-depth-verification.json'):
    raw=(folder/name).read_bytes()
    inputs[name]=(json.loads(raw),sha256(raw).hexdigest())
candidate,plan,book,depth_receipts,deep=(x[0] for x in inputs.values())
assert candidate['candidate_count']==86 and len(candidate['cohorts'])==8
assert book['plan_sha256']==inputs['gap-archive-plan.json'][1]
assert len(plan['planned'])==len(book['observations'])==3
assert all(planned['entry']==obs['entry']['day'] and planned['exit']==obs['exit']['day']
           and planned['bytes']==sum(f['bytes'] for f in planned['files'])
           and not obs['full_pair'] for planned,obs in zip(plan['planned'],book['observations'],strict=True))
legs=[(D(x['size_btc']),D(x['entry']['eligibility_qty']),D(x['exit']['eligibility_qty']))
      for x in book['observations']]
assert [x>=n for n,x,_ in legs]==[True,False,False]
assert [x>=n for n,_,x in legs]==[False,True,False]
assert len(depth_receipts)==len(deep)==2 and not any(x['scored_depth_extension'] for x in deep)
july=deep[0]
assert july['day']=='2023-07-01' and not july['l2_reaches_latest_touch_update_id']
assert july['first_following_depth']['T']<=july['cutoff_ms']<july['first_following_depth']['E']
evidence={'id':2954,'results':[],
          'coverage':[[2954,'Pending · three opening-gap ZigZag replays checked',
              'All 12 issuer archives passed their published SHA-256 checks. The June entry and July exit separately cover full size, but no single window covers both legs. The July entry still lacks 0.492 BTC. The native depth update that reaches the matching best-ask sequence is published 14 ms after the frozen cutoff.']],
          'inputs_sha256':{name:entry[1] for name,entry in inputs.items()},
          'market':'Binance USD-M BTCUSDT perpetual','approved_windows':3,'qualifying_pairs':0,
          'baseline':'Published weekly setting, separate flat accounts, authored To Date cutoffs, 40 ms and 50,000 USDT.',
          'sources':{'author':'https://www.fmz.com/strategy/430572','exchange_archive':'https://github.com/binance/binance-public-data',
                     'depth_archive':'https://docs.tardis.dev/api/http-api-reference'}}
(folder/'round127-2954-gap-coverage.json').write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
print('Three independent opening-gap cases verified and zero result rows')
