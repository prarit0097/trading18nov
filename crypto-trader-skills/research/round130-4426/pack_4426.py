from hashlib import sha256
import json
from pathlib import Path
import sys

folder=Path(sys.argv[1])
files={
    'quote_only':'round130-4426-stateful-diagnostic.json',
    'initial_print_check':'round130-4426-signed-depletion.json',
    'signed_replay':'round130-4426-signed-replay.json',
    'final_print_check':'round130-4426-final-tape-check.json',
    'venue_rules':'venue-rules/round130-4426-era-venue-rules.json',
    'native_quotes':'native/native-evidence.json',
    'native_depth':'native/snapshot-anchored-depth.json',
}
payload={}
hashes={}
for key,name in files.items():
    raw=(folder/name).read_bytes()
    payload[key]=json.loads(raw)
    hashes[name]=sha256(raw).hexdigest()

def require_link(replay,check):
    assert payload[check]['diagnostic_sha256']==hashes[files[replay]]
    market=payload[check]['market_data_crosscheck']
    book=payload[replay]['modeled_replay']
    assert sum(d['modeled_fills'] for d in market)==len(book['fills'])
    return market,book

previous,without_gate=require_link('quote_only','initial_print_check')
final,with_gate=require_link('signed_replay','final_print_check')
assert sum(d['inconsistent'] for d in previous)==5
assert all(d['inconsistent']==0 for d in final) and len(with_gate['fills'])==33
assert all(int(d['modeled_fills'])==int(d['full_size_consistent']) for d in final)
assert payload['signed_replay']['signed_trade_gate']
assert sum(with_gate['order_counts'].values())==62
assert len(without_gate['fills'])+sum(without_gate['unfilled_at_arrival'].values())==40
assert len(with_gate['fills'])+sum(with_gate['unfilled_at_arrival'].values())==62
assert all(row['book_utc']<=row['arrival_utc'] for row in with_gate['fills'])
assert with_gate['open_positions']=={'BTC':'-0.005','ETH':'0.231'}
assert not with_gate['flat_portfolio_cycles']
assert payload['venue_rules']['strategy_id']==4426
report={'id':4426,'results':[], 'coverage':[[4426,
        'Pending · signed June BTC/ETH replay retains open inventory',
        'Dated Binance captures and June quotes agree on the BTC and ETH price and amount grids. An offline two-counter repair ran the BTC/ETH configuration against a full June day. The signed-capacity run modeled 33 fills from 62 attempts. All 33 passed independent signed-depletion checks. The terminal position was short 0.005 BTC and long 0.231 ETH, with no fully closed portfolio cycle.']],
    'case_utc':'2020-06-01 00:00–23:59 UTC',
    'comparison_of_runs':{'quote_only_attempts':sum(without_gate['order_counts'].values()),
            'quote_only_capacity_conflicts':sum(x['inconsistent'] for x in previous),
            'signed_attempts':sum(with_gate['order_counts'].values()),
            'signed_capacity_consistent_fills':sum(x['full_size_consistent'] for x in final),
            'quote_only_and_signed_terminal_inventory':with_gate['open_positions']},
    'inputs_sha256':hashes,
    'model_limit':'A displayed book and signed market prints bound modeled size. Original orders and idle resting matches during cancellation are unresolved. No terminal liquidation was added.'}
(folder/'round130-4426-close-boundary.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('Verified both replay links, 33 supported modeled fills and open terminal inventory')
