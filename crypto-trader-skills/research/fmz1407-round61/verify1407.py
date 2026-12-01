"""Independently reconstruct FMZ #1407 decisions, fills, accounting and margin bounds."""

import gzip
import hashlib
import heapq
import json
import math
from collections import Counter, deque
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path

from stage1407 import PREVIOUS, source

ROOT = Path(__file__).resolve().parent
START = D(1000)
V = D(10_000)
FEES = {'maker':D('.0002'),'taker':D('.0005')}


def load(name):
    return json.loads(gzip.decompress((ROOT/name).read_bytes()),parse_float=D)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def near(a,b):
    assert math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-8), (a,b)


def match_state(expected, actual):
    if expected is None or actual is None:
        assert (expected,actual)==(None,None)
    else:
        assert expected.keys()==actual.keys()
        for key,val in expected.items():
            near(val,actual[key])


def utc(timestamp):
    return datetime.fromtimestamp(timestamp/1_000_000,UTC).isoformat()


def audit(data,receipt):
    market_streams=[data[name] for name in ('marks','books','quotes','trades')]

    def samples(events, tag):
        for ordinal,e in enumerate(events):
            yield e[0],tag,ordinal,e

    ticks=heapq.merge(*(samples(rows,i) for i,rows in enumerate(market_streams)))
    tick=next(ticks,None)
    mark_min=min(r[3] for r in data['marks'])
    mark_max=max(r[3] for r in data['marks'])
    fee=gross=D(0)
    wallet=START
    active,orders={},{}
    mark=quote=book=last_trade=minute=day=position=direction=None
    closing=[]
    trade_count=0
    expected=deque()
    gross_peak=net_peak=START
    gross_dd=net_dd=D(0)
    max_notional=max_locked=D(0)
    min_equity=min_maintenance_excess=START
    active_snapshot=None
    used=Counter()
    counts=Counter()
    last_daily_records=None

    def unrealized(mid):
        return (mid*10-position['price'])*position['side']*position['size']/V if position else D(0)

    def health(at):
        nonlocal gross_peak,net_peak,gross_dd,net_dd,max_notional,max_locked,min_equity,min_maintenance_excess
        if not mark or at<data['begin']:
            return
        p=mark[3]
        g=START+gross+unrealized(p)
        n=wallet+unrealized(p)
        gross_peak,net_peak=max(gross_peak,g),max(net_peak,n)
        gross_dd,net_dd=max(gross_dd,gross_peak-g),max(net_dd,net_peak-n)
        opening=sum((o['limit'] or mark_max*10)*o['remaining']/V for o in active.values() if not o['reduce'])
        held_quote = mark_max*position['size']/1000 if position else D(0)
        notional = held_quote+opening
        bounded_equity = wallet+min(unrealized(mark_min),unrealized(mark_max))
        min_equity = min(min_equity,bounded_equity)
        max_notional=max(max_notional,notional)
        min_maintenance_excess=min(min_maintenance_excess,bounded_equity-notional-opening*FEES['taker'])
        actual_locked=((p*position['size']/1000 if position else D(0))+opening)/100 + opening*FEES['taker']
        max_locked=max(max_locked,actual_locked)
        assert min_maintenance_excess>0

    def fill(oid,q,p,kind,proof,at):
        nonlocal position,trade_count,fee,gross,wallet
        o=active[oid]
        side,reduce=o['side'],o['reduce']
        assert 0<q<=o['remaining'] and (not o['limit'] or side*(p-o['limit'])<=0)
        commission=D(p*q)/V*FEES[kind]
        profit=D(0)
        if reduce:
            assert position and position['side']==-side and position['size']>=q
            profit=(p-position['price'])*position['side']*q/V
            position['size']-=q
            position['out']+=q
            position['pnl']+=profit
            position['fees']+=commission
        elif position:
            assert position['side']==side
            position['price']=(position['price']*position['size']+p*q)/(position['size']+q)
            position['size']+=q
            position['in']+=q
            position['fees']+=commission
        else:
            trade_count+=1
            position={'id':trade_count,'side':side,'size':q,'price':D(p),'in':q,'out':0,'pnl':D(0),
                      'fees':commission,'opened_at':at}
        o['remaining']-=q
        o['matched']+=q
        o['cost']+=p*q
        if not o['remaining']:
            o['status']=1
            del active[oid]
        wallet+=profit-commission
        gross+=profit
        fee+=commission
        expected.append((at,oid,side,reduce,p,q,kind,proof,commission,profit,position['id']))
        if not position['size']:
            closing.append({**position,'closed_at':at})
            position=None
        health(at)

    def market(until):
        nonlocal tick,mark,book,quote,last_trade,minute,day
        while tick and tick[0]<=until:
            at,ch,_,row=tick
            tick=next(ticks,None)
            if ch==0:
                mark=row
                health(at)
            elif ch==1:
                book=row
            elif ch==2:
                quote=row
            else:
                last_trade=row
                assert at==max(row[1],row[2])
                p=row[5]
                minute_start=row[1]//60_000_000*60_000_000
                if not minute or minute[0]!=minute_start:
                    minute=[minute_start,p,p]
                else:
                    minute[1:]=[max(p,minute[1]),min(p,minute[2])]
                day=[data['day'],p,p] if day is None else [day[0],max(p,day[1]),min(p,day[2])]
                side=-1 if row[4] else 1
                left=row[6]
                waiting=sorted(active.values(),key=lambda o:(-side*o['limit'],o['id']))
                for o in waiting:
                    if o['side']!=side or row[1]<=o['posted'] or side*(p-o['limit'])>=0:
                        continue
                    size=min(left,o['remaining'])
                    fill(o['id'],size,o['limit'],'maker',row,at)
                    left-=size
                    if not left:
                        break

    latest=data['begin']
    for kind,at,*payload in receipt['journal']:
        assert latest<=at<data['end']
        latest=at
        market(at)
        counts[kind]+=1
        if kind=='fill':
            wanted=expected.popleft()
            assert (at,*payload[:7])==wanted[:8] and payload[9]==wanted[-1]
            near(payload[7],wanted[8]); near(payload[8],wanted[9])
            counts[payload[5]]+=1
            continue
        assert not expected
        if kind=='position':
            match_state(position,payload[0])
        elif kind=='records':
            period,level=payload
            assert (minute if period==60 else day)==level
            if period==86400:
                last_daily_records=level
        elif kind=='ticker':
            assert payload==[last_trade]
        elif kind=='direction':
            (direction,)=payload
        elif kind=='account':
            available, balance, sampled=payload
            assert mark==sampled
            near(wallet,balance)
            p=mark[3]
            held=p*position['size']/1000 if position else D(0)
            prospective=sum(D(o['limit']*o['remaining'])/V for o in active.values() if not o['reduce'])
            near(available,wallet+unrealized(p)-(held+prospective)/100-prospective*FEES['taker'])
        elif kind in ('order','reject'):
            if kind=='reject':
                side,reduce,raw_p,raw_q,cents,qty,reason=payload
                assert cents==int(raw_p*100+D('1e-8')) and qty==int(raw_q*1000+D('1e-8'))
                assert cents%10 and reason=='off_exchange_tick_after_fmz_precision'
                continue
            oid,side,reduce,limit,qty,witness,raw_p,raw_q=payload
            assert side==(1 if direction in ('buy','closesell') else -1)
            assert reduce==int(direction.startswith('close')) and qty==int(raw_q*1000+D('1e-8'))
            assert limit==(0 if raw_p==-1 else int(raw_p*100+D('1e-8'))/10)
            if not limit and not reduce:
                assert last_daily_records is not None and position is None and qty==2
                assert side==(1 if last_daily_records[1]-last_daily_records[2]>200 else -1)
            chosen=book if book[0]>=quote[0] else quote
            assert chosen[:3]==witness and max(witness[1:])==witness[0]<=at
            if witness!=active_snapshot:
                used.clear()
                active_snapshot=witness
            o={'id':oid,'side':side,'reduce':reduce,'limit':limit,'remaining':qty,'posted':at,'matched':0,'cost':0,'status':0}
            active[oid]=orders[oid]=o
            for k in range(0 if side==1 else 2,len(chosen[3]),4):
                price,total=chosen[3][k:k+2]
                price//=10
                if oid not in active or limit and side*(price-limit)>0:
                    break
                assert at-witness[1]<=2_000_000
                spent=used[side,price]
                moved=min(o['remaining'],total-spent)
                if moved>0:
                    used[side,price]+=moved
                    fill(oid,moved,price,'taker',[*witness,k,spent],at)
            health(at)
        elif kind=='status':
            oid,known=payload
            if oid not in orders:
                assert known is None
            else:
                o=orders[oid]
                assert known['Status']==o['status']
                near(known['AvgPrice'], D(o['cost'])/o['matched']/10 if o['matched'] else 0)
        elif kind=='cancel':
            oid,did_cancel=payload
            removed=active.pop(oid,None)
            assert did_cancel==(removed is not None)
            if removed:
                removed['status']=2
        elif kind=='source_error':
            assert payload==["Cannot read properties of null (reading 'Status')"]
        else:
            raise ValueError(kind)

    end=receipt['terminal']
    market(end['at'])
    assert not expected and end['mark']==mark
    assert receipt['termination']=='authored_null_order_dereference'
    assert receipt['journal'][-1][0]=='source_error' and receipt['journal'][-2]==['status',end['at'],None,None]
    assert counts['reject']==1
    for a,b in zip(closing,receipt['closed'],strict=True):
        match_state(a,b)
    match_state(position,end['position'])
    assert list(active.values())==end['open']
    assert end['margin']['markLimits']==[mark_min,mark_max]
    for a,b in [(wallet,end['cash']),(gross,end['gross']),(fee,end['fees']),(gross+unrealized(mark[3]),end['marked_gross']),
                (gross-fee+unrealized(mark[3]),end['marked_net']),(gross_dd,end['marked_gross_dd']),(net_dd,end['marked_net_dd']),
                (max_notional,end['margin']['investedPeak']),(min_equity,end['margin']['navLower']),
                (min_maintenance_excess,end['margin']['excessLower']),(max_locked,end['margin']['actualReservePeak'])]:
        near(a,b)
    closed_gross=sum(p['pnl'] for p in closing)
    closed_fees=sum(p['fees'] for p in closing)
    return {'api_delay_ms':receipt['delay']//1000,'terminal_utc':utc(end['at']),'termination':receipt['termination'],
            'closed_round_trips':len(closing),'gross_wins':sum(p['pnl']>0 for p in closing),
            'net_wins':sum(p['pnl']>p['fees'] for p in closing),'closed_gross_usdt':closed_gross,
            'closed_fees_usdt':closed_fees,'closed_net_usdt':closed_gross-closed_fees,
            'account_total_paid_fees_usdt':fee,'marked_gross_usdt':gross+unrealized(mark[3]),
            'marked_net_usdt':gross-fee+unrealized(mark[3]),'marked_gross_drawdown_usdt':gross_dd,
            'marked_net_drawdown_usdt':net_dd,'terminal_position':position,'terminal_orders':list(active.values()),
            'absolute_position_units':'milli-BTC','price_integer_units':'deci-USDT',
            'risk_proof':{'worst_observed_mark_notional_usdt':max_notional,'min_equity_usdt':min_equity,
                          'min_excess_at_100pct_margin_usdt':min_maintenance_excess,'peak_selected_100x_reserve_usdt':max_locked},
            'events_verified':counts,'closed_ledger':closing}


if __name__=='__main__':
    packed,receipt=load('input1407.json.gz'),load('receipt1407.json.gz')
    assert sha(ROOT/'receipt1407.json.gz')==sha(ROOT/'repeat1407.json.gz')
    assert receipt['worker_sha256']==sha(ROOT/'replay1407.cjs')
    assert receipt['input_sha256']==sha(ROOT/'input1407.json.gz')
    doc,args,provenance=source()
    assert doc==packed['source'] and dict(a=D('.002'),k=11,g2=100,xx=0,pc=50)==packed['arguments']
    assert provenance==packed['provenance']['source'] and args['g2']==100
    for channel in ('trades','book_snapshot_5','quotes','derivative_ticker'):
        assert sha(PREVIOUS/f'BTCUSDT-{channel}.csv.gz')==packed['provenance'][channel]['sha256']
    assert sha(PREVIOUS/'funding.zip')==packed['provenance']['funding']['sha256']
    assert sha(ROOT/'minute20221201.zip')==packed['provenance']['official_minutes']['sha256']
    assert sha(ROOT/'daily202211.zip')==packed['provenance']['official_days']['sha256']
    results=[audit(packed,record) for record in receipt['results']]
    report={'strategy_id':1407,'name':'割庄神器','venue':'Binance USD-M BTCUSDT perpetual',
            'scope':{'start_utc':utc(packed['begin']),'planned_cutoff_utc':utc(packed['end']),'primary_latency_ms':50,
                     'arguments':packed['arguments'],'starting_wallet_usdt':START,'margin_mode':'Hypothetical single-symbol cross margin',
                     'fee_rates':FEES,'prior_binance_btcusdt_tier_reference':'https://www.binance.com/en/support/announcement/detail/f55d25695ca8453ab4c132c1fd4dc36a',
                     'notes':'100x is the original leverage setting in a hypothetical eligible isolated research host. '
                             'To avoid importing uncertain real $ collateral or precise historical tier boundaries, the '
                             'assumed cross wallet is tested against a 100% notional upper bound across all observed marks. '
                             'Marketable orders use visible causal depth and passive orders use signed strict-through trades. '
                             'The host truncates to authored decimal precision before applying the observed 0.1 USDT tick filter. '
                             'Venue-rejected commands return null and preserve the source crash. Assets[1] in the modeled host '
                             'is USDT for LogProfit; the actual requester’s private account ordering is unavailable. '
                             'The public strategy poster’s 2020 account anecdote has no reproducible trade ledger.'},
            'provenance':packed['provenance'],'verification':{'independent_audit_sha256':sha(ROOT/'verify1407.py'),
                         'stage_sha256':sha(ROOT/'stage1407.py'),'worker_sha256':receipt['worker_sha256'],
                         'input_sha256':receipt['input_sha256'],'journal_sha256':sha(ROOT/'receipt1407.json.gz'),
                         'two_byte_identical_runs':True},'results':results}
    path=ROOT/'fmz-native-round61-1407-binance-btc-perp.json'
    path.write_bytes((json.dumps(report,ensure_ascii=False,indent=2,default=str)+'\n').encode())
    print(path,sha(path))
