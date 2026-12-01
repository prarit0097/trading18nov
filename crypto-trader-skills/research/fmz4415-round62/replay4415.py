"""Run the pinned FMZ strategies with a non-networked Binance Futures adapter."""

import ast
import builtins
import gzip
import hashlib
import heapq
import json
import math
import sys
import time
import traceback
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace as NS
from urllib.parse import parse_qsl

START=D(10_000)
FACTOR=D(100_000)
FEES={'maker':D('.0002'),'taker':D('.0005')}


class EndOfTape(BaseException):
    pass


class VirtualExit(BaseException):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Futures:
    def __init__(self,data,delay,transport):
        self.begin=self.at=data['begin']
        self.end=data['end']
        self.delay=delay
        self.transport=transport
        self.tape=heapq.merge(*(self.channel(data[name],i) for i,name in enumerate(('marks','book','quotes','trades'))))
        self.tick=next(self.tape,None)
        self.mark=self.book=self.quote=self.last=None
        self.wallet=START
        self.fees=self.gross=D(0)
        self.position=None
        self.pending={}
        self.history={}
        self.closed=[]
        self.reductions={}
        self.cohort=0
        self.next_id=0
        self.api=Counter()
        self.events=[]
        self.pnl_log=[]
        self.leverage=10
        self.last_raw=None
        self.last_seen_book=None
        self.consumed=Counter()
        self.peak=[START,START]
        self.dd=[D(0),D(0)]
        self.margin_excess=START
        self.observed_mark_range=(min(D(str(r[3])) for r in data['marks']),max(D(str(r[3])) for r in data['marks']))
        self.advance(self.begin)

    @staticmethod
    def channel(rows,tag):
        for i,r in enumerate(rows):
            yield r[0],tag,i,r

    def unrealized(self,mid):
        pos=self.position
        return pos['side']*pos['size']*(mid*100-pos['price'])/FACTOR if pos else D(0)

    def risk(self):
        if self.at<self.begin or not self.mark:
            return
        p=D(str(self.mark[3])); h=self.position
        gross=START+self.gross+self.unrealized(p)
        net=self.wallet+self.unrealized(p)
        for i,value in enumerate((gross,net)):
            self.peak[i]=max(self.peak[i],value)
            self.dd[i]=max(self.dd[i],self.peak[i]-value)
        lo,hi=self.observed_mark_range
        held=hi*h['size']/1000 if h else D(0)
        pending=sum(D(o['left']*o['limit'])/FACTOR for o in self.pending.values())
        conservative=self.wallet+min(self.unrealized(lo),self.unrealized(hi))-held-pending*(1+FEES['taker'])
        self.margin_excess=min(self.margin_excess,conservative)
        assert conservative>0,'Cross margin upper-bound failure'

    def fill(self,o,p,q,role,proof):
        side=o['side']
        assert 0<q<=o['left'] and side*(p-o['limit'])<=0
        fee=D(q*p)/FACTOR*FEES[role]
        gross=D(0)
        pos=self.position
        add=q
        if pos and pos['side']!=side:
            close=min(pos['size'],q)
            add-=close
            closefee=fee*close/q
            gross=(p-pos['price'])*pos['side']*close/FACTOR
            entry_fee=pos['remaining_entry_fees']*close/pos['size']
            clip=self.reductions.setdefault(o['id'],{'order':o['id'],'out':0,'gross':D(0),'fees':D(0),'last_fill':self.at})
            clip['out']+=close
            clip['gross']+=gross
            clip['fees']+=entry_fee+closefee
            clip['last_fill']=self.at
            pos['remaining_entry_fees']-=entry_fee
            pos['size']-=close
            pos['total_out']+=close
            pos['gross']+=gross
            pos['fees']+=closefee
            if not pos['size']:
                self.closed.append({**pos,'closed_at':self.at})
                self.position=None
        if add:
            addfee=fee*add/q
            if self.position:
                assert self.position['side']==side
                new=self.position
                new['price']=(new['price']*new['size']+p*add)/(new['size']+add)
                new['size']+=add
                new['total_in']+=add
                new['fees']+=addfee
                new['remaining_entry_fees']+=addfee
            else:
                self.cohort+=1
                self.position={'id':self.cohort,'side':side,'size':add,'price':D(p),'total_in':add,'total_out':0,
                               'gross':D(0),'fees':addfee,'remaining_entry_fees':addfee,'opened_at':self.at}
        self.wallet+=gross-fee
        self.gross+=gross
        self.fees+=fee
        o['left']-=q
        if not o['left']:
            del self.pending[o['id']]
        self.events.append(['fill',self.at,o['id'],side,p,q,role,proof,gross,fee])
        self.risk()

    def on_trade(self,row):
        self.last=row
        if not self.pending:
            return
        side=-1 if row[4] else 1
        candidates=[o for o in self.pending.values() if o['side']==side and row[1]>o['at'] and side*(row[5]-o['limit'])<0]
        space=row[6]
        for order in sorted(candidates,key=lambda o:(-side*o['limit'],o['id'])):
            qty=min(order['left'],space)
            self.fill(order,order['limit'],qty,'maker',row)
            space-=qty
            if not space:
                break

    def advance(self,target):
        until=min(target,self.end-1)
        while self.tick and self.tick[0]<=until:
            self.at,channel,_,row=self.tick
            self.tick=next(self.tape,None)
            if channel==0:
                self.mark=row
                if self.pending or self.position:
                    self.risk()
            elif channel==1:
                self.book=row
            elif channel==2:
                self.quote=row
            else:
                self.on_trade(row)
        self.at=until
        if target>=self.end:
            raise EndOfTape

    def receive(self,name):
        self.api[name]+=1
        self.advance(self.at+self.delay)

    def GetName(self):
        return 'Futures_Binance'

    def GetLabel(self):
        return 'USD-M BTCUSDT offline'

    def GetCurrency(self):
        return 'BTC_USDT'

    def SetContractType(self,kind):
        assert kind=='swap'

    def SetMarginLevel(self,num):
        assert num==10
        self.receive('SetMarginLevel')
        self.leverage=num

    def GetOrders(self):
        self.receive('GetOrders')
        self.events.append(['orders',self.at,list(self.pending)])
        return [{'Id':key,'Info':{'symbol':'BTCUSDT'}} for key in self.pending]

    def CancelOrder(self,oid):
        self.receive('CancelOrder')
        ok=self.pending.pop(oid,None) is not None
        self.events.append(['cancel',self.at,oid,ok])
        self.risk()
        return ok

    def _position_values(self):
        mid=D(str(self.mark[3])); p=self.position
        pos_notional=mid*p['size']/1000 if p else D(0)
        upl=self.unrealized(mid)
        initial=pos_notional/self.leverage
        maintenance=pos_notional*D('.004')
        return upl,initial,maintenance

    def GetAccount(self):
        self.receive('GetAccount')
        upl,initial,maintenance=self._position_values()
        order_initial=sum(D(o['limit']*o['left'])/FACTOR/self.leverage for o in self.pending.values())
        info={'assets':[{'asset':'USDT','walletBalance':str(self.wallet)}],
              'positions':[{'symbol':'BTCUSDT','initialMargin':str(initial+order_initial),'maintMargin':str(maintenance),
                            'unrealizedProfit':str(upl),'positionInitialMargin':str(initial),'leverage':self.leverage}],
              'totalInitialMargin':str(initial+order_initial),'totalMaintMargin':str(maintenance),
              'totalMarginBalance':str(self.wallet+upl),'totalWalletBalance':str(self.wallet)}
        self.events.append(['account',self.at,self.wallet,upl])
        return {'Balance':float(self.wallet+upl-initial-order_initial),'Stocks':0,'Info':info}

    def GetPosition(self):
        self.receive('GetPosition')
        p=self.position
        q=p['size']*p['side'] if p else 0
        entry=D(p['price'])/100 if p else D(0)
        upl=self._position_values()[0]
        # In the modeled well-funded single-symbol cross portfolio liquidation is outside the observed marks.
        self.last_raw=[{'symbol':'BTCUSDT','positionAmt':str(D(q)/1000),'entryPrice':str(entry),
                        'unRealizedProfit':str(upl),'liquidationPrice':'0','marginType':'cross'}]
        self.events.append(['position',self.at,q,entry])
        return [NS(Type=int(q<0),Price=float(entry),Amount=abs(q)/1000)] if q else []

    def GetRawJSON(self):
        assert self.last_raw is not None
        return json.dumps(self.last_raw)

    def GetTicker(self):
        self.receive('GetTicker')
        self.events.append(['ticker',self.at,self.last])
        return NS(Last=self.last[5]/100)

    def get(self,url):
        if url=='https://fapi.binance.com/fapi/v1/exchangeInfo':
            self.receive('offline_exchange_info')
            self.events.append(['public_fixture',self.at,'exchangeInfo'])
            value={'symbols':[{'symbol':'BTCUSDT','filters':[{'filterType':'PRICE_FILTER','tickSize':'0.1'},
                                                            {'filterType':'LOT_SIZE','stepSize':'0.001','minQty':'0.001'}]}]}
        elif url=='https://fapi.binance.com/fapi/v1/ticker/price?symbol=BTCUSDT':
            self.receive('offline_ticker_price')
            self.events.append(['ticker',self.at,self.last])
            value={'symbol':'BTCUSDT','price':str(D(self.last[5])/100)}
        else:
            raise AssertionError(f'Unapproved fixture request {url!r}')
        return NS(json=lambda:value)

    def Go(self,*segments):
        assert segments[:4]==('IO','api','POST','/fapi/v1/order') and len(segments)==5
        raw=segments[4]
        parsed=parse_qsl(raw,strict_parsing=True)
        assert len(parsed)==7 and len(dict(parsed))==7
        params=dict(parsed)
        assert (params['symbol'],params['type'],params['timeInForce'])==('BTCUSDT','LIMIT','GTC')
        assert params['side'] in ('BUY','SELL')
        assert abs(D(params['timestamp'])-D(self.at)/1000)<D('.01')
        self.events.append(['request',self.at,raw])
        return NS(wait=lambda:self.submit(params))

    def submit(self,params):
        posted=self.at
        self.receive('offline_signed_order')
        q,p=D(params['quantity'])*1000,D(params['price'])*100
        side=1 if params['side']=='BUY' else -1
        if self.transport=='literal_timestamp' and not (params['timestamp'].isascii() and params['timestamp'].isdigit()):
            self.events.append(['reject',self.at,side,p,q,'timestamp_not_integer',params['timestamp']])
            return None
        assert self.transport=='integer_signed_timestamp'
        assert q==int(q) and p==int(p) and p%10==0 and q>=1 and p*q/FACTOR>=5
        # The signed-runtime scenario replaces the user-supplied float with the integer clock.
        repaired_timestamp=posted//1000
        self.next_id+=1
        o={'id':self.next_id,'side':side,'limit':int(p),'left':int(q),'at':self.at}
        self.pending[o['id']]=self.history[o['id']]=o
        b=self.book if self.book[0]>=self.quote[0] else self.quote
        proof=b[:3]
        if proof!=self.last_seen_book:
            self.last_seen_book=proof
            self.consumed.clear()
        self.events.append(['order',self.at,o['id'],side,int(p),int(q),proof,repaired_timestamp])
        depth=0
        start=3 if side==1 else 5
        for k in range(start,len(b),4):
            price,volume=b[k:k+2]
            if not o['left'] or side*(price-p)>0:
                break
            assert self.at-proof[1]<=2_000_000,'Stale crossing book'
            depth+=1
            used=self.consumed[side,price]
            fill=min(o['left'],volume-used)
            if fill>0:
                self.consumed[side,price]+=fill
                self.fill(o,price,fill,'taker',[*proof,k,used])
        assert not o['left'] or depth<(len(b)-3)//4,'Unknown additional depth'
        self.risk()
        return {'orderId':o['id'],'symbol':'BTCUSDT','side':params['side'],'price':params['price'],
                'status':'NEW' if o['left']==int(q) else 'PARTIALLY_FILLED' if o['left'] else 'FILLED'}

    @staticmethod
    def Log(kind,p,q,symbol):
        assert kind in (0,1) and symbol=='BTCUSDT'

    def date(self):
        return datetime.fromtimestamp(self.at/1_000_000,UTC).strftime('%Y-%m-%d %H:%M:%S')

    def sleep(self,ms):
        assert ms==2000
        self.advance(self.at+int(ms)*1000)


def execute(data,strategy,delay,transport,virtual=False):
    host=Futures(data,delay,transport)
    plan=data['scripts'][str(strategy)]
    app_globals={}

    def persistent(key,*update):
        assert key in ('InitPrice','StartTime','symbol','initialAccount_USD-M BTCUSDT offline')
        if update:
            app_globals[key]=update[0]
        return app_globals.get(key)

    imports={'time':NS(time=lambda:host.at/1_000_000,strptime=lambda stamp, fmt:time.strptime(stamp,fmt),mktime=time.mktime),
             'requests':NS(get=host.get),'math':math,'pandas':NS()}
    def import_offline(name,*args,**kwargs):
        return imports[name]

    allow={k:getattr(builtins,k) for k in ('float','int','str','range','len','list','round','abs','type')}
    allow['__import__']=import_offline
    env={'__name__':'fmz_pinned_strategy','__builtins__':allow,**plan['args'],
         'exchange':host,'IsVirtual':lambda:virtual,'exit':lambda:(_ for _ in ()).throw(VirtualExit()),
         'json':json,'Log':lambda *a:None,'LogStatus':lambda *a:None,'Sleep':host.sleep,'_D':host.date,
         '_C':lambda fn,*args:fn(*args),'_G':persistent,'SetErrorFilter':lambda *a:None,'LOG_TYPE_SELL':1,'LOG_TYPE_BUY':0,
         '_N':lambda v,n=4:int(D(str(v))*10**n)/10**n,'LogProfit':lambda v:host.pnl_log.append([host.at,v])}
    assert sha(plan['body'].encode())==plan['body_sha256']
    try:
        exec(compile(ast.parse(plan['body']),f'pinned-fmz-{strategy}.py','exec'),env)
        env['init']()
        env['main']()
    except EndOfTape:
        reason='historical_cutoff'
    except VirtualExit:
        assert virtual
        reason='authored_builtin_backtest_disabled'
    except NameError as err:
        assert strategy==4416 and err.name=='target'
        reason='authored_target_name_error'
    else:
        raise AssertionError('Unexpected return from original loop')
    gross,net=host.gross,host.wallet-START
    mark=D(str(host.mark[3]))
    residual=host.unrealized(mark)
    return {'strategy_id':strategy,'delay':delay,'transport':transport,'termination':reason,'api':host.api,
            'anchor':app_globals.get('InitPrice'),'events':host.events,'source_wallet_log':host.pnl_log,
            'terminal':{'at':host.at,'wallet':host.wallet,'realized_gross':gross,'realized_net':net,'fees':host.fees,
                        'marked_gross':gross+residual,'marked_net':net+residual,'dd_gross':host.dd[0],'dd_net':host.dd[1],
                        'margin_excess':host.margin_excess,'position':host.position,'pending':list(host.pending.values()),
                        'closed':host.closed,'reductions':list(host.reductions.values()),'mark':host.mark}}


def main():
    raw=Path('input4415.json.gz').read_bytes()
    inputs=json.loads(gzip.decompress(raw))
    runs=[(4415,d,'integer_signed_timestamp',False) for d in (50_000,100_000,200_000)]+[
        (4415,50_000,'literal_timestamp',False),(4415,50_000,'integer_signed_timestamp',True),
        (4416,50_000,'integer_signed_timestamp',False)]
    output={'input_sha256':sha(raw),'worker_sha256':sha(Path(__file__).read_bytes()),
            'results':[execute(inputs,*r) for r in runs]}
    dest=Path(sys.argv[1] if len(sys.argv)>1 else 'receipt4415.json.gz')
    dest.write_bytes(gzip.compress(json.dumps(output,default=str,separators=(',',':')).encode(),mtime=0))


if __name__=='__main__':
    try:
        main()
    except BaseException:
        Path('error4415.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise
