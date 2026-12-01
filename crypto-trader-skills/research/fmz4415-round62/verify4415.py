"""Audit both original grids, the modeled transport, and all dated execution witnesses."""

import gzip
import hashlib
import heapq
import json
import math
from collections import Counter, deque
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import parse_qsl

from stage4415 import FILES, source

ROOT=Path(__file__).resolve().parent
CASH=D(10_000)
Q=D(100_000)
FEE={'maker':D('.0002'),'taker':D('.0005')}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def utc(us):
    return datetime.fromtimestamp(us/1_000_000,UTC).isoformat()


def near(x,y):
    assert math.isclose(float(x),float(y),rel_tol=1e-11,abs_tol=1e-8),(x,y)


def truncated(value,n):
    return int(D(str(value))*10**n)/10**n


def audit(data,run):
    def channel(rows,k):
        for i,r in enumerate(rows):
            yield r[0],k,i,r

    tape=heapq.merge(*(channel(data[key],i) for i,key in enumerate(('marks','book','quotes','trades'))))
    event=next(tape,None)
    cash=CASH
    gross=tax=D(0)
    open_orders={}
    position=None
    fills=deque()
    closing=[]
    clip_by_id={}
    cohort=0
    mark=book=quote=last=None
    latest_depth=None
    spent=Counter()
    events=Counter()
    max_gross=max_net=CASH
    gross_dd=net_dd=D(0)
    whole_lower=D(str(min(r[3] for r in data['marks'])))
    whole_upper=D(str(max(r[3] for r in data['marks'])))
    maintenance_excess=CASH
    anchor_price=decision_price=decision_qty=request=None

    def upl(mid):
        return D(position['signed'])*(mid*100-position['ave'])/Q if position else D(0)

    def ledger_risk(at):
        nonlocal max_gross,max_net,gross_dd,net_dd,maintenance_excess
        if not mark or at<data['begin']:
            return
        p=D(str(mark[3]))
        bare=CASH+gross+upl(p)
        paid=cash+upl(p)
        max_gross,max_net=max(max_gross,bare),max(max_net,paid)
        gross_dd,net_dd=max(gross_dd,max_gross-bare),max(net_dd,max_net-paid)
        open_notional=sum(D(o[1]*o[2])/Q for o in open_orders.values())
        exposure=abs(position['signed'])*whole_upper/1000 if position else D(0)
        lower=cash+min(upl(whole_lower),upl(whole_upper))-exposure-open_notional*(1+FEE['taker'])
        maintenance_excess=min(maintenance_excess,lower)
        assert lower>0

    def account_fill(oid,amount,price,role,witness,at):
        nonlocal cash,gross,tax,cohort,position
        side,limit,left,placed=open_orders.pop(oid)
        assert 0<amount<=left and side*(price-limit)<=0
        tx=D(amount*price)/Q*FEE[role]
        opened=amount
        change=D(0)
        if position and position['signed']*side<0:
            held=abs(position['signed'])
            closing_piece=min(held,amount)
            opened=amount-closing_piece
            change=-side*(price-position['ave'])*closing_piece/Q
            close_cost=tx*closing_piece/amount
            entry_cost=position['unassigned_feecost']*closing_piece/held
            row=clip_by_id.setdefault(oid,{'order':oid,'out':0,'gross':D(0),'fees':D(0),'last_fill':at})
            row['out']+=closing_piece
            row['gross']+=change
            row['fees']+=close_cost+entry_cost
            row['last_fill']=at
            position['signed']+=side*closing_piece
            position['out']+=closing_piece
            position['realized']+=change
            position['feecost']+=close_cost
            position['unassigned_feecost']-=entry_cost
            if not position['signed']:
                closing.append({'id':position['id'],'side':-side,'size':0,'price':position['ave'],
                                'total_in':position['in'],'total_out':position['out'],'gross':position['realized'],
                                'fees':position['feecost'],'remaining_entry_fees':position['unassigned_feecost'],
                                'opened_at':position['opened_at'],'closed_at':at})
                position=None
        if opened:
            coefficient=tx*opened/amount
            if position:
                old=abs(position['signed'])
                position['ave']=(position['ave']*old+price*opened)/(old+opened)
                position['signed']+=side*opened
                position['in']+=opened
                position['feecost']+=coefficient
                position['unassigned_feecost']+=coefficient
            else:
                cohort+=1
                position={'id':cohort,'signed':side*opened,'ave':D(price),'in':opened,'out':0,
                          'realized':D(0),'feecost':coefficient,'unassigned_feecost':coefficient,'opened_at':at}
        if left>amount:
            open_orders[oid]=(side,limit,left-amount,placed)
        cash+=change-tx
        gross+=change
        tax+=tx
        ledger_risk(at)
        fills.append((at,oid,side,price,amount,role,witness,change,tx))

    def advance(to):
        nonlocal event,mark,book,quote,last
        while event and event[0]<=to:
            at,k,_,row=event
            event=next(tape,None)
            if k==0:
                mark=row
                if position or open_orders:
                    ledger_risk(at)
            elif k==1:
                book=row
            elif k==2:
                quote=row
            else:
                last=row
                assert at==max(row[1:3])
                side=-1 if row[4] else 1
                vol=row[6]
                for oid,(orientation,limit,left,placed) in sorted(open_orders.items(),key=lambda row:(-side*row[1][1],row[0])):
                    if orientation==side and row[1]>placed and side*(row[5]-limit)<0:
                        size=min(vol,left)
                        account_fill(oid,size,limit,'maker',row,at)
                        vol-=size
                        if not vol:
                            break

    last_at=data['begin']
    for tag,at,*x in run['events']:
        assert last_at<=at<data['end']
        last_at=at
        advance(at)
        events[tag]+=1
        if tag=='fill':
            implied=fills.popleft()
            assert (at,*x[:6])==implied[:7]
            near(x[6],implied[7]); near(x[7],implied[8]); events[x[4]]+=1
            continue
        assert not fills
        if tag=='account':
            near(cash,x[0]); near(upl(D(str(mark[3]))),x[1])
        elif tag=='position':
            decision_qty=x[0]/1000
            assert x[0]==(position['signed'] if position else 0)
            near(x[1],position['ave']/100 if position else 0)
        elif tag=='ticker':
            assert x==[last]
            decision_price=last[5]/100
            if anchor_price is None:
                anchor_price=decision_price
        elif tag=='orders':
            assert len(open_orders)==len(x[0]) and set(x[0])==set(open_orders)
        elif tag=='cancel':
            oid,yes=x
            assert (open_orders.pop(oid,None) is not None)==yes
            ledger_risk(at)
        elif tag=='public_fixture':
            assert x==['exchangeInfo']
        elif tag=='request':
            assert request is None and run['strategy_id']==4415
            p=dict(parse_qsl(x[0],strict_parsing=True))
            assert p['symbol']=='BTCUSDT' and p['type']=='LIMIT' and p['timeInForce']=='GTC'
            position_target=(1-decision_price/anchor_price)/.01*150/decision_price
            denominator=(150/.01)/anchor_price+decision_qty
            lo=(150/.01-150)/denominator
            hi=(150/.01+150)/denominator
            allowed={('BUY',truncated(lo,1),truncated(150/lo,3)),('SELL',truncated(hi,1),truncated(150/hi,3))}
            d=position_target-decision_qty
            if abs(d)>truncated(150/decision_price,3) and position_target!=0:
                allowed.add(('BUY' if d>0 else 'SELL',round(decision_price,1),abs(round(d,3))))
            assert (p['side'],float(p['price']),float(p['quantity'])) in allowed,(p,allowed)
            assert abs(D(p['timestamp'])-D(at)/1000)<D('.01')
            request=(p,at)
        elif tag=='reject':
            side,p,q,reason,stamp=x
            saved,origin=request
            assert at==origin+run['delay'] and saved['timestamp']==stamp
            assert 'timestamp_not_integer'==reason and not stamp.isdigit()
            assert D(p)==D(saved['price'])*100 and D(q)==D(saved['quantity'])*1000
            assert side==(1 if saved['side']=='BUY' else -1)
            request=None
        elif tag=='order':
            oid,side,p,q,witness,stamp=x
            saved,origin=request
            assert at==origin+run['delay'] and stamp==origin//1000 and not saved['timestamp'].isdigit()
            assert D(p)==D(saved['price'])*100 and p%10==0 and D(q)==D(saved['quantity'])*1000
            assert q>0 and side==(1 if saved['side']=='BUY' else -1)
            request=None
            choice=book if book[0]>=quote[0] else quote
            assert witness==choice[:3] and witness[0]==max(witness[1:])<=at
            if witness!=latest_depth:
                latest_depth=witness
                spent.clear()
            open_orders[oid]=(side,p,q,at)
            for i in range(3 if side==1 else 5,len(choice),4):
                price,size=choice[i:i+2]
                if oid not in open_orders or side*(price-p)>0:
                    break
                assert at-witness[1]<=2_000_000
                used=spent[side,price]
                qty=min(open_orders[oid][2],size-used)
                if qty>0:
                    spent[side,price]+=qty
                    account_fill(oid,qty,price,'taker',[*witness,i,used],at)
            ledger_risk(at)
        else:
            raise ValueError(tag)
    terminal=run['terminal']
    advance(terminal['at'])
    assert not fills and terminal['mark']==mark
    assert len(closing)==len(terminal['closed']) and len(clip_by_id)==len(terminal['reductions'])
    for verified,reported in zip(closing,terminal['closed']):
        assert verified.keys()==reported.keys()
        for field in verified: near(verified[field],reported[field])
    for verified,reported in zip(clip_by_id.values(),terminal['reductions']):
        assert verified.keys()==reported.keys()
        for field in verified: near(verified[field],reported[field])
    if position:
        assert terminal['position']['side']==(1 if position['signed']>0 else -1)
        near(terminal['position']['size'],abs(position['signed']))
        near(terminal['position']['price'],position['ave'])
    else:
        assert terminal['position'] is None
    assert len(open_orders)==len(terminal['pending'])
    for order in terminal['pending']:
        assert open_orders[order['id']]==(order['side'],order['limit'],order['left'],order['at'])
    for key,amount in [('wallet',cash),('realized_gross',gross),('realized_net',cash-CASH),('fees',tax),
                       ('marked_gross',gross+upl(D(str(mark[3])))),('marked_net',cash-CASH+upl(D(str(mark[3])))),
                       ('dd_gross',gross_dd),('dd_net',net_dd),('margin_excess',maintenance_excess)]:
        near(terminal[key],amount)
    if run['transport']=='literal_timestamp':
        assert events['reject']>0 and events['order']==events['fill']==0 and terminal['at']==data['end']-1
    if run['termination']=='authored_builtin_backtest_disabled':
        assert not events
    if run['termination']=='authored_target_name_error':
        assert run['strategy_id']==4416 and 'target' not in data['scripts']['4416']['args']
        assert events['ticker']==1 and events['request']==events['fill']==0
    gross_closed=sum((c['gross'] for c in closing),D(0))
    fees_closed=sum((c['fees'] for c in closing),D(0))
    return {'strategy_id':run['strategy_id'],'transport':run['transport'],'api_delay_ms':run['delay']//1000,
            'termination':run['termination'],'terminal_utc':utc(terminal['at']),'initial_anchor_usdt':run['anchor'],
            'flat_position_round_trips':len(closing),'gross_wins':sum(c['gross']>0 for c in closing),
            'net_wins':sum(c['gross']>c['fees'] for c in closing),'closed_gross_usdt':gross_closed,
            'closed_fees_usdt':fees_closed,'closed_net_usdt':gross_closed-fees_closed,
            'realized_wallet_gross_usdt':gross,'realized_wallet_net_usdt':cash-CASH,'total_fees_usdt':tax,
            'marked_gross_usdt':D(terminal['marked_gross']),'marked_net_usdt':D(terminal['marked_net']),
            'marked_gross_drawdown_usdt':gross_dd,'marked_net_drawdown_usdt':net_dd,
            'minimum_100_percent_margin_buffer_usdt':maintenance_excess,'terminal_position':terminal['position'],
            'terminal_orders':terminal['pending'],'events_verified':events,'flat_position_ledger':closing,
            'opposing_order_reductions':list(clip_by_id.values())}


if __name__=='__main__':
    payload,receipt=load(ROOT/'input4415.json.gz'),load(ROOT/'receipt4415.json.gz')
    assert sha(ROOT/'receipt4415.json.gz')==sha(ROOT/'repeat4415.json.gz')
    assert sha(ROOT/'input4415.json.gz')==receipt['input_sha256']
    assert sha(ROOT/'replay4415.py')==receipt['worker_sha256']
    for i in (4415,4416):
        assert payload['scripts'][str(i)]==source(i)
    for name,channel in FILES.items():
        assert sha(ROOT/f'{name}.csv.gz')==payload['provenance'][name]['sha256']
    assert sha(ROOT/'funding.zip')==payload['provenance']['funding']['sha256']
    assert sha(ROOT/'BTCUSDT-May.zip')==payload['provenance']['candle_scope_screen']['sha256']
    output=[audit(payload,run) for run in receipt['results']]
    report={'strategy_id':4415,'name':'Binance Futures Grid 002v','scope':{
        'market':'Binance USD-M BTCUSDT perpetual','start_utc':utc(payload['begin']),'end_exclusive_utc':utc(payload['end']),
        'date_selection':'Checksummed 1m archive screened for >2% movement and recovery around a published 1% grid in a funding-free window.',
        'wallet_usdt':CASH,'leverage':10,'fee_benchmark':FEE,'primary_latency_ms':50,
        'thresholds':{'new_order_price_tick_usdt':'0.1','minimum_qty_btc':'0.001','quantity_step_btc':'0.001'},
        'fmz_signing_docs':'https://www.fmz.com/syntax-guide/fun/io/exchange.ioapi-...',
        'transport_limit':'Source sends floating point milliseconds. One explicit conditional signing fixture replaces them with the integer clock. '
                          'The preserved raw-argument control rejects decimal timestamps. Historical FMZ overwrite behavior was not independently established.',
        'private_state':'Authored live-only guard is tested separately. The active replay exposes only simulated GetAccount, GetRawJSON and private order interfaces. '
                        'No live credentials, independently observed private fills or network order calls. Raw order minimum and precision are enforced.'},
        'provenance':payload['provenance'], 'source_pins':{i:{k:v for k,v in p.items() if k!='body'} for i,p in payload['scripts'].items()},
        'verification':{'journal_sha256':sha(ROOT/'receipt4415.json.gz'),'identical_repeat':True,'input_sha256':receipt['input_sha256'],
                        'worker_sha256':receipt['worker_sha256'],'stage_sha256':sha(ROOT/'stage4415.py'),
                        'independent_verifier_sha256':sha(ROOT/'verify4415.py')},'results':output}
    dest=ROOT/'fmz-native-round62-4415-binance-btc-perp.json'
    dest.write_bytes((json.dumps(report,indent=2,ensure_ascii=False,default=str)+'\n').encode())
    print(dest,sha(dest))
