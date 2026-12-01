"""Audit #2131 fills, source-selected spreads, hedge groups and original runtime exit."""

import gzip
import hashlib
import heapq
import json
import math
from collections import Counter, defaultdict, deque
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

from stage2131 import BINANCE, pinned

ROOT = Path(__file__).resolve().parent
COIN = 100_000_000
UNIT = D(100 * COIN)
CASH = D(25_000)
BASE = 90_000_000
FEES = (D('.001'), D('.002'))


def read(name):
    return (ROOT/name).read_bytes()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def near(x, y):
    assert math.isclose(x, y, abs_tol=1e-8, rel_tol=1e-10), (x, y)


def utc(us):
    return datetime.fromtimestamp(us / 1_000_000, UTC).isoformat()


def replay_audit(inputs, receipt):
    venues = inputs['venues']

    def events(rows, venue, channel):
        for ordinal, row in enumerate(rows):
            yield row[0], venue, channel, ordinal, row

    timeline = heapq.merge(*(events(m[ch], i, k) for i, m in enumerate(venues)
                             for k,ch in enumerate(('quotes','depth','trades'))))
    tick = next(timeline, None)
    quote, depth = [None, None], [None, None]
    cash, btc, taxes = [CASH, CASH], [BASE, BASE], [D(0), D(0)]
    orders = [{}, {}]
    best = [D(0), D(0)]
    max_loss = [D(0), D(0)]
    pending_fills, latest_books = deque(), [None, None]
    book_draw = [Counter(), Counter()]
    fin = defaultdict(lambda: {'orders':{}, 'fills':[]})
    operations = {gi:(at, matrix) for gi,at,matrix in receipt['operations']}
    counts = Counter()

    def equity():
        if not all(quote):
            return [D(0), D(0)]
        net = sum(cash[i] - CASH + D((btc[i]-BASE)*(quote[i][3]+quote[i][5]))/(2*UNIT) for i in range(2))
        return [net+sum(taxes),net]

    def update_risk():
        for i,v in enumerate(equity()):
            best[i] = max(best[i],v)
            max_loss[i] = max(max_loss[i],best[i]-v)

    def complete(i,oid,qty,price,kind,evidence,at):
        side,limit,open_qty,placed,group = orders[i][oid]
        assert side*(price-limit) <= 0 and 0 < qty <= open_qty
        value = D(qty*price)/UNIT
        cost = value*FEES[i]
        taxes[i] += cost
        cash[i] -= side*value+cost
        btc[i] += side*qty
        if qty==open_qty:
            del orders[i][oid]
        else:
            orders[i][oid] = (side,limit,open_qty-qty,placed,group)
        update_risk()
        pending_fills.append((at,i,oid,side,price,qty,kind,evidence,cost,group))
        if group is not None:
            fin[group]['fills'].append((i,oid,side,qty,price,cost,at))

    def stream_to(until):
        nonlocal tick
        while tick and tick[0] <= until:
            at, i, ch, _, row = tick
            tick=next(timeline,None)
            if ch==0:
                quote[i]=row
                if at>=inputs['begin']:
                    update_risk()
            elif ch==1:
                depth[i]=row
            elif orders[i]:
                assert at==max(row[1:3])
                side = -1 if row[4] else 1
                ordered = sorted(orders[i].items(), key=lambda entry:(-side*entry[1][1],entry[0]))
                volume = row[6]
                for oid,(side_order,limit,qty,t,_) in ordered:
                    if side_order==side and side*(row[5]-limit)<0 and row[1]>t:
                        moved=min(volume,qty)
                        complete(i,oid,moved,limit,'maker',row,at)
                        volume-=moved
                        if not volume:
                            break

    def available(i):
        quote_lock = sum(D(q*limit)/UNIT*(1+FEES[i]) for s,limit,q,_,_ in orders[i].values() if s==1)
        base_lock = sum(q for s,_,q,_,_ in orders[i].values() if s==-1)
        assert quote_lock<=cash[i]+D('1e-10') and base_lock<=btc[i]
        return cash[i]-quote_lock,btc[i]-base_lock,quote_lock,base_lock

    last = inputs['begin']
    for tag,at,i,*payload in receipt['ledger']:
        assert at>=last
        last=at
        stream_to(at)
        counts[tag]+=1
        if tag=='fill':
            witness=pending_fills.popleft()
            assert (at,i,*payload[:6])==witness[:8]
            near(payload[6],witness[8])
            assert payload[7]==witness[9]
            counts[payload[4]]+=1
            continue
        assert not pending_fills
        if tag=='depth':
            assert payload==[depth[i]] and depth[i][0]<=at
        elif tag=='poll':
            assert payload==[list(orders[i])]
        elif tag=='account':
            values=available(i)
            for x,y in zip((values[0],D(values[1])/COIN,values[2],D(values[3])/COIN),payload[0].values(),strict=True):
                near(x,y)
        elif tag in ('order','reject'):
            if tag=='order':
                oid,side,limit,qty,proof,group,raw_p,raw_q=payload
            else:
                side,limit,qty,reason,group,raw_p,raw_q=payload
            assert limit==round(raw_p*100) and qty==int(raw_q*100_000+1e-8)*1000
            if group is not None:
                t,m=operations[group]
                assert at>t and raw_q <= .3 + 1e-12 and raw_q >= .1
                high = 0 if m[0][3]>=.51 else 1
                assert m[high][3] >= (.51 if high==0 else .52)
                low=1-high
                assert i==(high if side==-1 else low)
                p = int((D(str(m[high][0]))+D(str(m[low][1])))*50)
                assert limit==p
            spendable, deliverable, _, _=available(i)
            if tag=='reject':
                assert (reason=='insufficient_cash' and side==1 and D(qty*limit)/UNIT*(1+FEES[i]) > spendable or
                        reason=='insufficient_stock' and side==-1 and qty>deliverable or
                        reason=='min_notional' and D(qty*limit)/UNIT < 10)
                continue
            orders[i][oid]=(side,limit,qty,at,group)
            available(i)
            chosen=depth[i] if depth[i][0]>=quote[i][0] else quote[i]
            assert proof==chosen[:3] and at>=max(proof[1:])
            if latest_books[i]!=proof:
                latest_books[i]=proof
                book_draw[i].clear()
            if group is not None:
                fin[group]['orders'][oid]=(i,side,qty)
            for k in range(3 if side==1 else 5,len(chosen),4):
                p,size=chosen[k:k+2]
                if oid not in orders[i] or side*(p-limit)>0:
                    break
                assert at-proof[1]<=2_000_000
                spent=book_draw[i][side,p]
                fill=min(size-spent,orders[i][oid][2])
                if fill>0:
                    book_draw[i][side,p]+=fill
                    complete(i,oid,fill,p,'taker',[*proof,k,spent],at)
        elif tag=='depth_stop':
            oid,left,proof=payload
            assert oid in orders[i] and left==orders[i][oid][2] and proof==latest_books[i]
        else:
            raise ValueError(tag)

    terminal=receipt['terminal']
    stream_to(terminal['at'])
    assert not pending_fills
    cause=receipt['termination']
    if cause=='authored_cancel_index_typeerror':
        assert receipt['ledger'][-1][0]=='poll' and receipt['ledger'][-1][3]
        assert receipt['ledger'][-1][1]==terminal['at']
    elif cause=='insufficient_depth_at_crossing':
        assert receipt['ledger'][-1][0]=='depth_stop'
    else:
        assert cause=='historical_cutoff' and terminal['at']==inputs['end']-1
    for i,state in enumerate(terminal['wallets']):
        near(state['cash'],cash[i]); near(state['fees'],taxes[i]); assert state['btc']==btc[i]
        assert state['quote']==quote[i]
        assert len(state['orders'])==len(orders[i])
        for o in state['orders']:
            assert orders[i][o['id']]==(o['side'],o['limit'],o['left'],o['submitted'],o['group'])
    for x,y in zip(terminal['drawdown'],max_loss,strict=True): near(x,y)
    for x,y in zip(terminal['delta'],equity(),strict=True): near(x,y)

    closed=[]
    for group,info in fin.items():
        if len(info['orders'])!=2:
            continue
        first,second=info['orders'].values()
        if first[0]==second[0] or first[1]==second[1] or first[2]!=second[2]:
            continue
        sizes=Counter()
        for _,oid,_,size,_,_,_ in info['fills']:
            sizes[oid]+=size
        if any(size!=sizes[oid] for oid,(_,_,size) in info['orders'].items()):
            continue
        gross=-sum(D(side*size*price)/UNIT for _,_,side,size,price,_,_ in info['fills'])
        fees=sum(row[5] for row in info['fills'])
        closed.append({'operation':group,'close_us':max(row[-1] for row in info['fills']),'quantity_btc':D(first[2])/COIN,
                       'gross_usdt':gross,'fee_usdt':fees,'net_usdt':gross-fees})
    closed.sort(key=lambda x:(x['close_us'],x['operation']))
    return {'api_delay_ms':receipt['delay']//1000,'termination':cause,'stop_utc':utc(terminal['at']),
            'closed_hedges':len(closed),'gross_wins':sum(r['gross_usdt']>0 for r in closed),
            'net_wins':sum(r['net_usdt']>0 for r in closed),'closed_gross_usdt':sum(r['gross_usdt'] for r in closed),
            'closed_fees_usdt':sum(r['fee_usdt'] for r in closed),'closed_net_usdt':sum(r['net_usdt'] for r in closed),
            'marked_incremental_gross_usdt':equity()[0],'marked_incremental_net_usdt':equity()[1],
            'marked_incremental_gross_dd_usdt':max_loss[0],'marked_incremental_net_dd_usdt':max_loss[1],
            'terminal_inventory_btc':[D(n)/COIN for n in btc],'terminal_cash_usdt':cash,
            'terminal_unfilled_orders':sum(len(r) for r in orders),
            'terminal_pending_orders':terminal['wallets'][0]['orders']+terminal['wallets'][1]['orders'],
            'total_fees_paid_usdt':sum(taxes),'executed_source_events':counts,'closed_ledger':closed}


if __name__=='__main__':
    packed=json.loads(gzip.decompress(read('input2131.json.gz')))
    receipt=json.loads(gzip.decompress(read('receipt2131.json.gz')))
    assert digest(ROOT/'receipt2131.json.gz')==digest(ROOT/'repeat2131.json.gz')
    assert receipt['input_sha256']==digest(ROOT/'input2131.json.gz')
    assert receipt['worker_sha256']==digest(ROOT/'replay2131.cjs')
    assert (packed['source'],packed['arguments'],packed['provenance']['source'])==pinned()
    for venue in ('binance','huobi'):
        for item in packed['provenance'][venue].values():
            channel=item['url'].split('/')[-5]
            path=BINANCE/(channel+'.csv.gz') if venue=='binance' and channel!='book_snapshot_25' else ROOT/(venue+'-'+channel+'.csv.gz')
            assert digest(path)==item['sha256']
    results=[replay_audit(packed,r) for r in receipt['results']]
    report={'strategy_id':2131,'name':'Two-platforms hedging JS','market':'Binance and Huobi BTCUSDT spot',
            'scope':{'start_utc':utc(packed['begin']),'planned_end_exclusive_utc':utc(packed['end']),'arguments':packed['arguments'],
                     'initial_each_venue_cash_usdt':CASH,'initial_each_venue_coin_btc':D(BASE)/COIN,
                     'fees_in_quote_per_leg':{'binance':FEES[0],'huobi':FEES[1]},'primary_latency_ms':50,
                     'notes':'Both markets report BTC_USDT to the unchanged source, which takes its 0.1 BTC general branch. '
                             'No operator commands. Price and amount use common valid cents and 0.00001 BTC order increments. '
                             'Orders use observed causal depth or side-correct strictly through signed prints. '
                             'A hedge counts when both complete equally sized legs from one source opportunity. '
                             'Open inventory is marked relative to the unchanged initial venue balances. '
                             'Source 10 value is compared with milliseconds. Source cancelAll raises actual TypeError if a venue returns resting orders.'},
            'provenance':packed['provenance'],'verification':{'independent_audit_sha256':digest(ROOT/'verify2131.py'),
                          'stage_sha256':digest(ROOT/'stage2131.py'),'input_sha256':receipt['input_sha256'],
                          'worker_sha256':receipt['worker_sha256'],'journal_sha256':digest(ROOT/'receipt2131.json.gz'),
                          'two_byte_identical_runs':True},'results':results}
    path=ROOT/'fmz-native-round60-2131-binance-huobi-spot.json'
    path.write_bytes((json.dumps(report,indent=2,default=str)+'\n').encode())
    print(path,digest(path))
