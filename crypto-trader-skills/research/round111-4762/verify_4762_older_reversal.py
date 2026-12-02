from argparse import ArgumentParser
from datetime import datetime, timezone
from decimal import Decimal as D, ROUND_FLOOR
from hashlib import sha256
from pathlib import Path
import json
from bs4 import BeautifulSoup
parser=ArgumentParser()
parser.add_argument("--archive-root", type=Path, required=True)
parser.add_argument("--research", type=Path, required=True)
parser.add_argument("--output", type=Path, required=True)
args=parser.parse_args()
root=args.archive_root
repo=args.research
older=(root/'round108/legacy4762/original-pinned.raw').read_bytes()
latest=(root/'round65/weekly4762/4762.md').read_bytes()
tape=(root/'round65/weekly4762/trades-20140829.txt').read_bytes()
book=(root/'round107/legacy4762/lang-cn.raw').read_bytes()
hashes=[sha256(body).hexdigest() for body in (older,latest,tape,book)]
assert hashes == [
    '86202ea66f06b498a8092fb09c288bd20cb493d83aafaadaa10fb0da2c2d38a1',
    'fc2225faba6f0edda82124c2553d88f1fb0521e9c49f5232c5524b35f19938b3',
    '451553110ef8a943cc425de94d3157a7e8c2cd0d39fb870e766c7f1493b99225',
    '4387e288eff4cda9601729e5e4e0353f5a62201e9177ed7c43c7c4c3c9876d97',
]
old=older.decode('utf-8')
assert 'exchange.GetName().indexOf("796") == -1' in old
assert 'only support' not in old
assert 'OpAmount     0.1' in old
assert 'e.Sell(ticker.Buy, positions[i].Amount)' in old
assert 'var reverseAmount = _N(coverAmount * ReverseRate, 4)' in old
assert 'StopLoss     0.1' in old and 'StopProfit   0.2' in old and 'ReverseRate  2' in old

pinned="./round107-4762/fmz-native-round107-4762-796-overlap.json"
prior=json.loads((repo/pinned).read_bytes())
early=prior['earlier_book']
entry=D(early['best_ask_usd'])
assert entry==D('509.11') and D(early['displayed_btc_within_limit'])==D('0.11')
assert early['buy_limit_usd']=='509.21'
soup=BeautifulSoup(book,'html.parser')
asks=[[cell.get_text(strip=True) for cell in row.select('td')] for row in soup.select('#sell_consign tr')[1:]]
remaining=D('0.10')
filled_quote=D('0')
levels=[]
for price, quantity, _ in asks:
    if D(price)>D('509.21') or remaining<=0:
        break
    executed=min(remaining,D(quantity))
    remaining-=executed
    filled_quote+=D(price)*executed
    levels.append([price,str(executed)])
assert remaining==0
display_sweep_average=filled_quote/D('0.10')
assert display_sweep_average==D('509.155')
time=datetime.fromisoformat(early['capture_utc'].replace('Z','+00:00'))
trades=sorted(json.loads(tape),key=lambda t:int(t['tid']))
assert [int(t['tid']) for t in trades] == list(range(464418,464518))
assert all(datetime.fromtimestamp(t['date'], timezone.utc)>time for t in trades)
q=lambda v:v.quantize(D('.0001'),rounding=ROUND_FLOOR)
def witness(row):
    return row|{'utc':datetime.fromtimestamp(row['date'],timezone.utc).isoformat()}
tests=[]
for cost in (entry,display_sweep_average,D(early['buy_limit_usd'])):
    stop=q(cost*D('.999'))
    target=q(cost*D('1.002'))
    adverse=next(t for t in trades if D(t['price'])<stop)
    cutoff=next((t for t in trades if t['type']=='buy' and D(t['price'])>target),None)
    classification='stop_before_strict_signed_target' if cutoff is None or int(adverse['tid']) < int(cutoff['tid']) else 'strict_signed_target_before_stop'
    tests.append({'modeled_initial_price_usd':str(cost),'stop':str(stop),'target':str(target),
        'earliest_available_stop_candidate':witness(adverse),
        'earliest_available_stop_after_snapshot_seconds':adverse['date']-int(time.timestamp()),
        'strict_signed_target_print':witness(cutoff) if cutoff else None,'signed_print_order':classification,
        'signed_buy_through_volume_at_first_target_second_btc':str(sum(D(t['amount']) for t in trades
            if cutoff is not None and t['date']==cutoff['date'] and t['type']=='buy' and D(t['price'])>target))})
evidence={'strategy_id':4762,'status':'Pending · native 796 reversal and close unverified',
    'venue_gate':'The earliest pinned script explicitly throws unless exchange.GetName() contains 796. FMZ describes Binance coin margin as an analogy.',
    'older_source_0_1_btc_vs_later_1_btc':'The earlier book displays 0.11 BTC within 509.21, enough total displayed size for the older 0.1 BTC default and below the later 1 BTC default. Actual arrival and average entry are unavailable.',
    'test_boundary':'Observed prints identify a retrospective price candidate beginning 32m37s after the snapshot in the signed feed. A trade print is not bid availability at the stop or a native cover report. The source waits for position removal and doubles only the reported covered amount. Its first reversal would be 0.2 BTC only if the whole 0.1 BTC position closed.',
    'hypothetical_displayed_book_sweep':{'average':str(display_sweep_average),'levels':levels},'conditional_entry_prices':tests, 'source_evidence_hashes':dict(zip(('older_source','latest_source','signed_tape','older_book'),hashes)),
    'publisher':'https://www.fmz.com/strategy/3648','annotation':'https://www.fmz.com/digest-topic/6215','results':[]}
out=args.output
out.write_text(json.dumps(evidence,indent=2)+'\n',encoding='utf-8')
print(json.dumps(tests,indent=2))
print(sha256(out.read_bytes()).hexdigest())
