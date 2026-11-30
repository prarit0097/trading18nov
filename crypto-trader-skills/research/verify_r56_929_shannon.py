"""Independently reconcile Shannon's Demon recorded-market signals and modeled fills."""
import argparse
from bisect import bisect_right
from collections import defaultdict, deque
from decimal import Decimal as D
import gzip
import json
from pathlib import Path

from fmz_native_round20_880_capture import sha
from verify_r45_5094_spot import BTC, DENOM, ZERO, check_official, close, curve, get_mark_time, relative_pnl

CASH=D(10_000)
FEE=D('.001')


def rsi14(values):
    changes=[b-a for a,b in zip(values,values[1:])]
    gains=sum(max(x,0) for x in changes[:14])/14
    losses=sum(max(-x,0) for x in changes[:14])/14
    for delta in changes[14:]:
        gains=(13*gains+max(delta,0))/14
        losses=(13*losses+max(-delta,0))/14
    return 100*gains/(gains+losses) if gains+losses else 0


def decisions(run,feed,settings):
    candles={}
    i=0
    j=0
    n=0
    tape=feed['tape']
    books=feed['book']
    clocks=[r[1] for r in books]
    trace=run['trace']
    requests=[r for r in trace if r[0]=='order']
    cash=CASH
    units=round(run['style']['base']*BTC)
    obligations={}
    for now,bucket,reported_close,reported_rsi in run['closedBarAndRSI']:
        while i<len(tape) and tape[i][0]<=now:
            trade=tape[i]
            candles[(trade[1]//60_000_000)*60_000]=trade[5]/100
            i+=1
        selected=sorted(candles)[-1000:]
        assert selected[-1]==bucket and candles[bucket]==reported_close
        actual=rsi14([candles[k] for k in selected])
        assert abs(actual-reported_rsi)<1e-9
        account_clock=now-400_000
        while j<len(trace) and trace[j][1]<=account_clock:
            action,_,oid,side,*details=trace[j]
            if action=='order':
                limit,q,_,_=details
                reserve=D(q*limit)/DENOM*(1+FEE) if side else q
                obligations[oid]=(side,reserve)
            else:
                assert action=='fill'
                q,price,_,_,fee=details
                del obligations[oid]
                cash+=(D(q*price)/DENOM if not side else -D(q*price)/DENOM)-D(str(fee))
                units+=q if side else -q
            j+=1
        free_cash=cash-sum(v for side,v in obligations.values() if side)
        free_units=units-sum(v for side,v in obligations.values() if not side)
        book=books[bisect_right(clocks,now-200_000)-1]
        quote=book[4]
        ask=D(quote[4])/100
        bid=D(quote[6])/100
        assert ask>bid>0
        stock=D(free_units)/BTC*ask
        half=(free_cash+stock)/2
        sell=stock/half>D(str(settings['DS'])) and reported_rsi>settings['RSIS']
        buy=half/stock>D(str(settings['DB'])) and reported_rsi<settings['RSIB']
        assert not (sell and buy)
        if buy or sell:
            row=requests[n]
            assert row[1]==now+200_000 and row[3]==int(buy)
            assert D(str(row[6]))==(bid if buy else ask)
            amount=abs(stock-free_cash)/2/(bid if buy else ask)
            close(row[7],amount)
            n+=1
    assert n==len(requests)
    assert run['counts']['GetRecords']==run['counts']['GetDepth']==len(run['closedBarAndRSI'])
    return len(run['closedBarAndRSI'])


def settle(run,feed,witnesses):
    seed_qty=round(run['style']['base']*BTC)
    seed_book=feed['book'][bisect_right([x[1] for x in feed['book']],run['start'])-1]
    assert seed_book[4][2]==run['startMark']
    seed_basis=D(seed_qty*run['startMark'])/DENOM
    seed=CASH+seed_basis
    close(run['initial'],seed)
    holdings=seed_qty
    cash=CASH
    lots=deque([(seed_qty,seed_basis,ZERO)])
    awaiting={}
    allocations=defaultdict(int)
    executions=[];closed=[]
    for event in run['trace']:
        kind,t,oid,side,*values=event
        assert run['start']<=t<run['end']
        if kind=='order':
            cents,q,_,wanted=values
            assert q==round(wanted*BTC/1000)*1000
            assert 5<=D(cents*q)/DENOM
            awaiting[oid]=(t,side,cents,q)
            continue
        q,cents,style,proof,recorded_fee=values
        assert kind=='fill' and style=='maker'
        issued,wanted_side,limit,wanted_q=awaiting.pop(oid)
        assert (wanted_side,limit,wanted_q)==(side,cents,q)
        assert sum(v for _,v in proof)==q
        for ident,capacity in proof:
            trade=witnesses[ident]
            assert issued<trade[0]<=t and trade[0]==max(trade[1],trade[2])
            assert trade[4]==1-side
            assert trade[5]<cents if side else trade[5]>cents
            allocations[ident]+=capacity
            assert 0<capacity<=allocations[ident]<=trade[6]
        assert max(witnesses[i][0] for i,_ in proof)==t
        notional=D(q*cents)/DENOM
        fee=notional*FEE
        close(recorded_fee,fee)
        executions.append((t,side,q,notional,fee))
        holdings+=q if side else -q
        cash+=(notional if not side else -notional)-fee
        assert cash>=0 and holdings>=0
        if side:
            lots.append((q,notional,fee))
            continue
        remaining=q
        gross=notional
        costs=fee
        while remaining:
            size,basis,entry_fee=lots.popleft()
            reduced=min(remaining,size)
            fraction=D(reduced)/size
            gross-=basis*fraction
            costs+=entry_fee*fraction
            remaining-=reduced
            if reduced<size:
                lots.appendleft((size-reduced,basis*(1-fraction),entry_fee*(1-fraction)))
        closed.append((gross,costs))
    assert not awaiting and not run['pending'] and not run['lockedBTC']
    close(run['lockedCash'],ZERO)
    assert holdings==run['inventory']==sum(x[0] for x in lots)
    close(cash,run['cash'])
    tail_bid=feed['book'][-1][4][2]
    assert tail_bid==run['bidCents']
    unsettled_market=D(holdings*tail_bid)/DENOM
    close(cash+unsettled_market,run['marked'])
    marked=get_mark_time(run['markChanges'],executions,feed['book'],seed_qty,CASH)
    md,mp=curve(seed,marked)
    close(mp,run['markedDrawdownRatio'])
    opened=sum(x[2] for x in lots)
    fees=sum(x[1] for x in closed)
    allfees=sum(x[-1] for x in executions)
    close(fees+opened,allfees)
    gross=[x[0] for x in closed]
    net=[g-c for g,c in closed]
    nominal=unsettled_market-sum(x[1] for x in lots)
    marked_pnl=cash+unsettled_market-seed
    close(marked_pnl,sum(net)+nominal-opened)
    gd,gp=curve(seed,relative_pnl(seed,gross))
    nd,np=curve(seed,relative_pnl(seed,net))
    row={'id':929,'name':"Shannon's Demon", 'market':'Binance spot BTCUSDT','period':'2019-09-01 01:00–22:00 UTC',
         'group':'Recorded depth / '+run['style']['name'],'interval':'1m causal candles, 30s loop plus source delays',
         'exit':'FIFO reductions of BTC including valued starting inventory. Terminal holdings marked at recorded bid.',
         'currency':'USDT','quote_currency':'USDT','currency_decimal_places':8,'starting_equity':seed,
         'gross':sum(gross),'fees':fees,'after_fees':sum(net),'net':sum(net),'funding':ZERO,'execution':ZERO,
         'gross_dd':gd,'gross_dd_pct':gp,'fee_dd':nd,'fee_dd_pct':np,'net_dd':nd,'net_dd_pct':np,
         'gross_wins':sum(x>0 for x in gross),'fee_wins':sum(x>0 for x in net),'net_wins':sum(x>0 for x in net),
         'trades':len(closed),'unsettled':int(holdings>0),'remaining_unrealized':nominal,
         'mark_to_market_net':marked_pnl,'marked_dd':md,'marked_dd_pct':mp,'all_fees':allfees}
    receipt={'wallet':run['style'],'terminal_USDT_cash':cash,'terminal_BTC':D(holdings)/BTC,
             'closed_reductions':len(closed),'modeled_maker_fills':len(executions),'signed_witness_ids':sorted(allocations),
             'open_cost_fees':opened,'reconciled_marks':len(marked)}
    return row,receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('input','recorded','first','repeat','stage','worker','output'):
        p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args()
    raw=a.first.read_bytes()
    assert raw==a.repeat.read_bytes()
    r=json.loads(gzip.decompress(raw))
    source=json.loads(a.input.read_bytes())
    compressed=a.recorded.read_bytes()
    assert sha(compressed)==r['recorded_sha256']==source['tape_sha256']
    assert r['input_sha256']==sha(a.input.read_bytes()) and r['worker_sha256']==sha(a.worker.read_bytes())
    assert r['engine_sha256']=='10759660cb8d8979176908703326e8e2a83d9f25edc31e11e0b22330f7d3b483'
    assert sha(source['source'].encode())==source['source_sha256']
    feed=json.loads(gzip.decompress(compressed))
    ids={t for run in r['results'] for row in run['trace'] if row[0]=='fill' for t,_ in row[7]}
    witnesses={v[3]:v for v in feed['tape'] if v[3] in ids}
    assert ids==witnesses.keys()
    bindings=check_official(witnesses)
    outcomes=[];diagnostics=[]
    for run in r['results']:
        count=decisions(run,feed,source['params'])
        result,diagnostic=settle(run,feed,witnesses)
        result['source']=source['source_url']
        outcomes.append(result)
        diagnostics.append({**diagnostic,'independent_signals':count})
    assert [r['trades'] for r in outcomes]==[1,1,0]
    report={'coverage':[[929,'Tested \u00b7 recorded BTC depth Shannon rebalance',
                         'The unchanged strategy completed three independent starting-allocation cases on the same recorded spot BTC day. Recorded second depth prices and 14-bar RSI were independently checked at every signal.']],
            'results':outcomes,'diagnostics':diagnostics,'official_witness_binding':bindings,'market_data':feed['data'],
            'source':{k:source[k] for k in ('archive_sha256','source_url','source_sha256','publisher_url','publisher_snapshot_sha256','params')},
            'proof':{'repeated_receipt_sha256':sha(raw),'input_sha256':sha(a.input.read_bytes()),
                     'recorded_market_input_sha256':sha(compressed),'worker_sha256':r['worker_sha256'],
                     'stage_sha256':sha(a.stage.read_bytes()),'verifier_sha256':sha(Path(__file__).read_bytes()),
                     'official_FMZ_WASM_binding_sha256':r['engine_sha256']},
            'scope':{'calendar':'The archive omits exchange, wallet and dates. This bounded BTCUSDT study uses 2019-09-01 from 01:00 through 22:00 UTC, with one hour of observed warm-up prints. All three cases start with 10,000 USDT and the displayed BTC seeds (1.62, 0.64, 1.04).',
                     'strategy':'The original signal uses the active one-minute candle. Trades enter that candle only after recorded exchange and receipt timestamps. The second price level is read from the historical depth snapshot already available at each source timestamp.',
                     'execution':'Fee model is 0.1% per side in quote equivalent. All executed orders are resting in the model. Assign equal size only against strictly through-limit aggressor prints received after order placement. Historical queue position and actual counterfactual fills are unknown.',
                     'settlement':'Each sell counts as one FIFO reduction, including a reduction of starting BTC valued at the opening recorded bid. The balanced case places no orders, so win rate is undefined. Marked equity changes also reflect starting inventory price moves.'}}
    a.output.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=float)+'\n',encoding='utf-8',newline='\n')
    print([(x['trades'],x['gross'],x['fees'],x['net'],x['mark_to_market_net'],x['marked_dd_pct']) for x in outcomes],
          sha(a.output.read_bytes()),flush=True)


if __name__=='__main__':main()
