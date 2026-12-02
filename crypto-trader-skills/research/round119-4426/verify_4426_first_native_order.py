"""Replay the original #4426 loop through its first June 2020 order attempt."""
from argparse import ArgumentParser
from bisect import bisect_right
from datetime import datetime,timezone
from decimal import Decimal as D
from gzip import decompress
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import csv
import io
import json
import sys
import time

DECISION=1590969660000
ROUTE=40


def check(raw, expected):
    assert sha256(raw).hexdigest()==expected
    return raw


def source_books(folder, prior):
    raw=check((folder/'archive-quotes-manifest.json').read_bytes(),prior.MANIFEST_SHA)
    manifest=json.loads(raw)
    clocks={}
    quotes={}
    for symbol in prior.SYMBOLS:
        captured=check((folder/(symbol+'.csv')).read_bytes(),manifest[symbol]['bounded_slice_sha256'])
        result=[r for r in csv.DictReader(io.StringIO(captured.decode())) if int(r['local_timestamp'])<=(DECISION+10)*1000]
        clocks[symbol]=[int(r['local_timestamp']) for r in result]
        assert clocks[symbol]==sorted(clocks[symbol]) and clocks[symbol][0]<=prior.START_US+5_000_000
        quotes[symbol]=result
    return clocks,quotes


def native_window(scratch):
    receipt_raw=(scratch/'vet-native-receipt.json').read_bytes()
    receipt=json.loads(receipt_raw)
    body=check((scratch/receipt['file']).read_bytes(),receipt['compressed_sha256'])
    assert len(body)==receipt['compressed_bytes']
    raw=check(decompress(body),receipt['uncompressed_sha256'])
    rows=[]
    for line in raw.splitlines():
        assert line,'Unexpected collector disconnect'
        stamp,event=line.split(b' ',1)
        e=json.loads(event)
        market,channel=e['stream'].split('@',1)
        assert market=='vetusdt'
        head,frac=stamp.decode().split('.')
        received=int(datetime.fromisoformat(head+'+00:00').timestamp())*10_000_000+int(frac[:-1].ljust(7,'0'))
        rows.append((received,channel,e['data']))
    assert all(a[0]<=b[0] for a,b in zip(rows,rows[1:]))

    def quote(now):
        items=[(t,r) for t,kind,r in rows if kind=='bookTicker' and r['T']<=now]
        results=[]
        for mode,candidates in (('collector',(p for p in items if p[0]<=now*10000)),('venue',items)):
            received,r=max(candidates,key=lambda entry:entry[1]['u'])
            results.append({'clock':mode,'received_100ns':received,'exchange_ms':r['T'],'update_id':r['u'],
                            'ask':r['a'],'ask_quantity':r['A'],'bid':r['b'],'bid_quantity':r['B']})
        return results

    def depth(now,clock):
        asks={}
        bids={}
        sequence=applied=0
        buffered=[]
        latest=None

        def apply(r):
            nonlocal sequence,applied
            for side,book in (('a',asks),('b',bids)):
                for price,quantity in r[side]:
                    p,q=D(price),D(quantity)
                    if q:
                        book[p]=q
                    else:
                        book.pop(p,None)
            sequence=r['u']
            applied+=1

        for stamp,kind,r in rows:
            if clock=='collector' and stamp>now*10000:
                break
            if r['T']>now:
                continue
            if kind=='depthSnapshot':
                assert not sequence
                sequence=r['lastUpdateId']
                asks={D(p):D(q) for p,q in r['asks']}
                bids={D(p):D(q) for p,q in r['bids']}
                bridge=[b for b in buffered if b['u']>=sequence]
                assert bridge and bridge[0]['U']<=sequence<=bridge[0]['u']
                for index,b in enumerate(bridge):
                    assert not index or b['pu']==sequence
                    apply(b)
                continue
            if kind!='depth@0ms':
                continue
            if not sequence:
                buffered.append(r)
                continue
            if r['u']<=sequence:
                continue
            assert r['pu']==sequence and r['T']<=now
            apply(r)
            latest={'exchange_ms':r['T'],'received_100ns':stamp,'update_id':r['u']}
        return {'applied_depth_updates':applied,'last_update_id':sequence,'best_ask':[min(asks),asks[min(asks)]],
                'best_bid':[max(bids),bids[max(bids)]],'last_native_update':latest}

    during_cancel=[{'price':r['p'],'amount':r['q'],'trade_id':r['t'],'buyer_was_maker':r['m'],
                    'exchange_ms':r['T'],'received_100ns':stamp}
                   for stamp,kind,r in rows if kind=='trade' and DECISION+ROUTE<=r['T']<DECISION+2*ROUTE]
    return receipt,sha256(receipt_raw).hexdigest(),quote,depth,during_cancel


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,required=True)
    parser.add_argument('--folder',type=Path,required=True,help='Round 74 reproducibility data')
    parser.add_argument('--venue-info',type=Path,help='Optional issuer exchangeInfo body with VETUSDT filters')
    args=parser.parse_args()
    sys.dont_write_bytecode=True
    sys.path.insert(0,str(args.repo/'research/round74-hedge4426'))
    import verify_hedge4426 as prior
    code,defaults=prior.source(args.folder)
    checks,quotes=source_books(args.folder,prior)
    tape,receipt_digest,quote,depth,during_cancel=native_window(Path(__file__).resolve().parent)
    rules={'status':'conditional integer VET rule, dated June 2020 minimum and step still absent',
           'source_tick':'0.000001','source_quantity_step':'1','source_min_qty':'1'}
    catalogue=[]
    if args.venue_info:
        raw=args.venue_info.read_bytes()
        body=json.loads(decompress(raw) if raw.startswith(b'\x1f\x8b') else raw)
        catalogue=body['symbols']
        vet=next(r for r in catalogue if r.get('symbol')=='VETUSDT')
        assert vet['filters'][0]['filterType']=='PRICE_FILTER' and vet['filters'][1]['filterType']=='LOT_SIZE'
        rules={'status':'observed issuer snapshot','sha256':sha256(raw).hexdigest(),'server_time_ms':body['serverTime'],
               'vet_row':vet,'source_tick':vet['filters'][0]['tickSize'],
               'source_quantity_step':vet['filters'][1]['stepSize'],'source_min_qty':vet['filters'][1]['minQty']}

    class OriginalLoop(prior.Runtime):
        def __init__(self,ack):
            super().__init__(code,defaults,alias=True)
            self.ack=ack
            self.polls=[]
            self.completed_status=0
            self.host_order_count=0
            account={'Info':{'assets':[],'positions':[],'totalInitialMargin':'0','totalMaintMargin':'0',
                     'totalMarginBalance':'1000','totalWalletBalance':'1000','totalUnrealizedProfit':'0'}}
            self.scope.update(json=json,_D=lambda:datetime.fromtimestamp(self.now,timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),
                              GetCommand=lambda:None,SetErrorFilter=lambda _:None,LogProfit=lambda *_:None,
                              LogStatus=self.status,Sleep=self.sleep)
            self.scope['exchange'].GetAccount=lambda:account
            self.scope['exchange'].GetPosition=lambda:[]
            self.scope['exchange'].GetRawJSON=lambda:'[]'
            self.scope['exchange'].Buy=self.buy
            self.scope['exchange'].Sell=lambda *_:(_ for _ in ()).throw(AssertionError('Unexpected first sell'))
            self.scope['exchange'].CancelOrder=self.cancel

        def allowed_import(self,name,*args,**kwargs):
            if name=='time':
                return SimpleNamespace(time=lambda:self.now,mktime=time.mktime,strptime=time.strptime)
            if name=='_strptime':
                return __import__(name,*args,**kwargs)
            return super().allowed_import(name,*args,**kwargs)

        def status(self,_):
            self.completed_status+=1

        def sleep(self,ms):
            assert ms==5000
            self.now+=5
            assert round(self.now*1000)<=DECISION+5000

        def buy(self,price,qty,symbol):
            self.host_order_count+=1
            self.capture('Buy',price,qty,symbol,round(self.now*1000))
            assert self.host_order_count==1 and symbol=='VET'
            self.now+=ROUTE/1000
            return 701 if self.ack else None

        def cancel(self,number):
            self.capture('CancelOrder',number,round(self.now*1000))
            self.now+=ROUTE/1000

        def archive_get(self,url):
            if url.endswith('/exchangeInfo'):
                starter=[row for row in catalogue if row.get('baseAsset') in prior.SYMBOLS and row.get('quoteAsset')=='USDT']
                loaded={row['baseAsset'] for row in starter}
                for symbol in prior.SYMBOLS:
                    if symbol in loaded:
                        continue
                    vet_rule=symbol=='VET'
                    starter.append({'baseAsset':symbol,'filters':[{'tickSize':rules['source_tick'] if vet_rule else '0.000001'},
                                         {'minQty':rules['source_min_qty'] if vet_rule else '1',
                                          'stepSize':rules['source_quantity_step'] if vet_rule else '1'}]})
                return SimpleNamespace(json=lambda:{'symbols':starter})
            assert url.endswith('/ticker/bookTicker')
            cutoff=round(self.now*1_000_000)
            self.polls.append(cutoff)
            results=[]
            for symbol in prior.SYMBOLS:
                i=bisect_right(checks[symbol],cutoff)-1
                assert i>=0
                r=quotes[symbol][i]
                assert int(r['timestamp'])<=cutoff
                results.append({'symbol':r['symbol'],'askPrice':r['ask_price'],'bidPrice':r['bid_price']})
            return SimpleNamespace(json=lambda:results)

    scenarios=[]
    for acknowledged in (True,False):
        loop=OriginalLoop(acknowledged)
        loop.init()
        loop.now+=5
        error=prior.capture_error(AttributeError,lambda:loop.call('main'))
        assert error.name=='buyNumber' and loop.completed_status==11
        assert len(loop.polls)==12 and loop.polls[-1]==DECISION*1000
        assert loop.state['tradeNumber']==1 and loop.state['buyNumber']==1
        assert type(loop.scope['WinRateData']['VET']) is dict
        assert [row[0] for row in loop.calls]==['IO','SetContractType','SetDirection','Buy']+(['CancelOrder'] if acknowledged else [])
        assert loop.calls[3][1]==.006192 and loop.calls[3][-1]==DECISION
        scenarios.append({'fixture_returns_order_id':acknowledged,'terminal_error':str(error),
                          'completed_5s_polls_before_terminal':loop.completed_status,'calls_in_source_order':loop.calls,
                          'last_source_poll_ms':loop.polls[-1]//1000,'next_5s_poll_reached':False,
                          'actual_counter_trades':loop.state['tradeNumber'],'bookkeeping_type':'built-in Python dict'})
    bbo=quote(DECISION+ROUTE)
    shelf=min(D(x['ask_quantity']) for x in bbo)
    maximum_source_qty=D('20')/D('0.006192')
    assert {x['ask'] for x in bbo}=={'0.006192'} and shelf>maximum_source_qty
    dip=depth(DECISION+ROUTE,'collector')
    venue=depth(DECISION+ROUTE,'venue')
    assert dip['best_ask']==[D('0.006194'),D(15677)]
    assert venue['best_ask']==[D('0.006192'),D(21352)] and venue['last_update_id']==34656395030
    assert venue['last_native_update']['exchange_ms']==DECISION+36
    report={'strategy_id':4426,'results':[],'coverage':[[4426,'Pending · first native VET request and unhandled exit verified',
             'The unchanged source running on a deterministic offline host reaches its first VET buy at the published basket settings. Native displayed size covers the capped request at a fixed modeled arrival. The source raises during first-order bookkeeping with or without an order ID, leaving no subsequent cycle.']],
            'source_sha256':prior.CODE_SHA,'trade_symbols':defaults['Trade_symbols'].split(','),'benchmark':'BTCUSDT',
            'published_parameters':defaults,'compiled_original_native_backtest_disabled':True,
            'host_fixture':'Literal false and json supplied so the unchanged live-source branch can be inspected offline. Fresh one-way shape, 1000 USDT wallet, zero positions, no user commands. Other assets use inert metadata to initialize their prices. No network or trading methods called by source.',
            'venue_symbol_rules':rules,'native_tape':tape,'native_manifest_sha256':receipt_digest,
            'frozen_scenario':{'start_utc':'2020-06-01 00:00:00','first_poll_after_ms':5000,'declared_route_ms':ROUTE,
                               'initial_ask_both_clocks':quote(DECISION),'arrival_bbo':bbo,'arrival_depth_collector':dip,
                               'arrival_depth_exchange':venue,'native_prints_during_modeled_order_cancel_interval':during_cancel,
                               'maximum_source_qty_base':maximum_source_qty,'arrival_minimum_displayed_qty':shelf,
                               'conditional_marketability':'Both top quote clocks and the linked exchange-time depth show ask 0.006192 above the full size requirement. The receipt-time depth remains at 0.006194. The delayed 0.006192 depth packet describes exchange state before the predeclared arrival. Valid modeled admission and routing are explicit dependencies. Venue prints do not identify a fill of the strategy request.'},
            'original_main_results':scenarios,'terminal_boundary':'No second order/exit callback after the first fresh-start trade attempt. An order ID and cancel request alone do not establish order admission, fill or flattening. A separately attributed original release or host behavior is needed to extend this source faithfully.',
            'public_references':['https://www.fmz.com/strategy/201963',
              'https://www.binance.com/en/support/announcement/detail/360039757391',
              'https://www.binance.com/en/support/announcement/detail/790cd97ae5d54cd6897ad4fc81ab477b',
              'https://docs.tardis.dev/historical-data-details/binance-futures']}
    payload=(json.dumps(report,default=str,ensure_ascii=False,indent=2)+'\n').encode()
    target=Path(__file__).with_name('round119-4426-first-native-order-boundary.json')
    target.write_bytes(payload)
    print(target.name,sha256(payload).hexdigest(),scenarios[0]['calls_in_source_order'],shelf,dip)


if __name__=='__main__':
    main()
