"""Offline replay of the published BTC/ETH callbacks and two accounting fixes."""
from bisect import bisect_right
from collections import Counter, deque
from contextlib import ExitStack
import csv
from datetime import UTC,datetime
from decimal import Decimal as D
import gzip,hashlib,io,json,sys,time
from pathlib import Path
from types import SimpleNamespace
from urllib.request import urlopen
from zipfile import ZipFile

repo,root,source_data=map(Path,sys.argv[1:4])
use_signed='--signed' in sys.argv[4:]
sys.path.insert(0,str(repo/'research/round74-hedge4426'))
import verify_hedge4426 as prior
published,defaults=prior.source(source_data)
source=next(c.co_filename for c in published.co_consts if hasattr(c,'co_filename'))
assert source=='4426.md:python'
pinned=(source_data/'4426.md').read_text(encoding='utf-8')
body=pinned.split('``` python',1)[1].split('```',1)[0].strip()
assert hashlib.sha256(body.encode()).hexdigest()==prior.CODE_SHA
for n in ('buyNumber','sellNumber'):
    needle=f'WinRateData[symbol].{n}'
    assert body.count(needle)==1
    body=body.replace(needle,f"WinRateData[symbol]['{n}']")
repaired=compile(body,'offline:two-counter-repairs','exec')
rules=json.loads((root/'stage-receipts.json').read_bytes())
instruments=('BTC','ETH')
second=1_000_000
start=prior.START_US
stop=start+86400*second-5*second
route=40_000
maximum_quote_age=500_000
seed=D(1000)
fee_rate=D('.0004')

def iso(us):
    return datetime.fromtimestamp(us/second,UTC).isoformat()
def archive(key):
    r=rules[key]
    raw=(root/r['local_file']).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==r['sha256']
    with ZipFile(io.BytesIO(raw)) as z,z.open(z.namelist()[0]) as f:
        stream=io.TextIOWrapper(f,encoding='ascii')
        if key.endswith('-mark'):
            columns=('open_time','open','high','low','close','volume','close_time','quote_volume',
                     'trades','buyer_base','buyer_quote','ignore')
            yield from csv.DictReader(stream,fieldnames=columns)
        else:
            yield from csv.DictReader(stream)

marks={}
settlements={}
for asset in instruments:
    map_={}
    for row in archive(asset+'-mark'):
        t=int(row['open_time'])*1000
        if start<=t<start+86400*second:
            map_[t]=(D(row['open']),D(row['close']),int(row['close_time'])*1000)
    assert list(map_)==list(range(start,start+86400*second,60*second)), (asset,len(map_))
    marks[asset]=map_
    for row in archive(asset+'-rate'):
        t=int(row['calc_time'])*1000
        if start<=t<=stop:
            settlements.setdefault(t,{})[asset]=D(row['last_funding_rate'])
assert settlements and all(set(row)==set(instruments) for row in settlements.values())
settlement_clocks=sorted(settlements)

class EndOfWindow(Exception):
    pass

class Feed:
    def __init__(self,key,stack):
        self.key=key
        record=rules[key]
        response=stack.enter_context(urlopen(record['url'],timeout=50))
        assert response.headers.get('ETag')==record['etag']
        raw=stack.enter_context(gzip.GzipFile(fileobj=response))
        reader=csv.reader(stack.enter_context(io.TextIOWrapper(raw,encoding='ascii',newline='')))
        assert ','.join(next(reader))==record['header']
        self.reader=reader
        self.latest=None
        self.pending=None
        self.previous=-1
        self.count=0
        self.hash=hashlib.sha256()
        self.read()
    def read(self):
        row=next(self.reader,None)
        if row is None:
            self.pending=None
            return
        assert len(row)==8 and row[:2]==['binance-futures',self.key.split('-')[0]+'USDT']
        t=int(row[3])
        e=int(row[2])
        assert self.previous<=t and e<=t
        self.previous=t
        self.pending=t,e,row
        self.count+=1
        self.hash.update((','.join(row)+'\n').encode())
    def at(self,t):
        while self.pending and self.pending[0]<=t:
            self.latest=self.pending
            self.read()
        assert self.latest and self.pending
        return self.latest
    def receipt(self):
        return {'url':rules[self.key]['url'],'etag':rules[self.key]['etag'],'ordered_rows_read':self.count,
                'decoded_prefix_sha256':self.hash.hexdigest(),'last_receipt_utc':iso(self.previous)}

class SignedTrades:
    def __init__(self,record,stack):
        raw=(root/record['file']).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==record['sha256']
        archive=stack.enter_context(ZipFile(io.BytesIO(raw)))
        stream=stack.enter_context(archive.open(archive.namelist()[0]))
        self.reader=iter(stream)
        self.pending=None
        self.history=deque()
        self.previous=(-1,-1)
        self.read()
    def read(self):
        row=next(self.reader,None)
        while row and not row.split(b',',1)[0].isdigit():
            assert row.startswith(b'agg_trade_id,')
            row=next(self.reader,None)
        if row is None:
            self.pending=None
            return
        data=row.strip().split(b',')
        assert len(data)==7
        t,ident=int(data[5])*1000,int(data[0])
        assert (t,ident)>self.previous
        self.previous=(t,ident)
        self.pending=(t,data[1],data[2],data[6].lower()==b'true')
    def reserve(self,begin,arrival,side,touch,volume):
        while self.pending and self.pending[0]<=arrival:
            if self.pending[0]>=arrival-maximum_quote_age:
                self.history.append(self.pending)
            self.read()
        while self.history and self.history[0][0]<arrival-maximum_quote_age:
            self.history.popleft()
        consumed=D(0)
        for t,raw,qty,seller_aggressor in self.history:
            if t<begin or seller_aggressor!=(side=='sell'):
                continue
            price=D(raw.decode())
            if (side=='buy' and price>touch) or (side=='sell' and price<touch):
                return D(0)
            if price==touch:
                consumed+=D(qty.decode())
        return max(D(0),volume-consumed)

class Model(prior.Runtime):
    def __init__(self,feeds,tape):
        super().__init__(repaired,{**defaults,'Trade_symbols':'BTC,ETH'},alias=True)
        self.feeds=feeds
        self.tape=tape
        self.set_clock(start+5*second)
        self.position={k:D(0) for k in instruments}
        self.average={k:D(0) for k in instruments}
        self.balance=seed
        self.gross=D(0)
        self.fees=D(0)
        self.funding=D(0)
        self.peak=seed
        self.max_dd=D(0)
        self.mark_dd_pct=D(0)
        self.last_settlement=bisect_right(settlement_clocks,self.clock)
        self.fills=[]
        self.funding_events=[]
        self.order_counts=Counter()
        self.timeout_counts=Counter()
        self.first_attempts=[]
        self.polls=0
        self.flat_cycles=[]
        self.closed_lots=0
        self.won_lots=0
        self.scope.update(json=json,GetCommand=lambda:None,SetErrorFilter=lambda _:None,
                          LogProfit=lambda *args:None,LogStatus=lambda *args:None,
                          _D=lambda:datetime.fromtimestamp(self.now,UTC).strftime('%Y-%m-%d %H:%M:%S'),
                          Sleep=self.sleep)
        self.scope['Log']=lambda *args:None
        e=self.scope['exchange']
        e.GetAccount=self.account
        e.GetPosition=lambda:[]
        e.GetRawJSON=self.raw_positions
        e.Buy=lambda *a:self.order('buy',*a)
        e.Sell=lambda *a:self.order('sell',*a)
        e.CancelOrder=self.cancel
        self.pending_ack=None
        self.order_id=0
    def set_clock(self,t):
        self.clock=t
        self.now=t/second
    def allowed_import(self,name,*args,**kwargs):
        if name=='time':
            return SimpleNamespace(time=lambda:self.now,mktime=time.mktime,strptime=time.strptime)
        if name=='_strptime':
            return __import__(name,*args,**kwargs)
        return super().allowed_import(name,*args,**kwargs)
    def mark_prices(self):
        current=self.clock//(60*second)*(60*second)
        return {a:marks[a][current-60*second][1] if current>start else marks[a][start][0]
                for a in instruments}
    def accrue(self):
        while self.last_settlement<len(settlement_clocks):
            t=settlement_clocks[self.last_settlement]
            if t>self.clock:
                return
            flows={}
            for a,r in settlements[t].items():
                price=marks[a][t//(60*second)*(60*second)][0]
                flows[a]=-self.position[a]*price*r
            self.balance+=sum(flows.values())
            self.funding+=sum(flows.values())
            self.funding_events.append({'utc':iso(t),'held_qty':{k:str(v) for k,v in self.position.items()},
                         'signed_funding':{k:str(v) for k,v in flows.items()}})
            self.last_settlement+=1
    def equity(self):
        m=self.mark_prices()
        up={a:self.position[a]*(m[a]-self.average[a]) for a in instruments}
        total=self.balance+sum(up.values())
        self.peak=max(self.peak,total)
        loss=self.peak-total
        self.max_dd=max(self.max_dd,loss)
        self.mark_dd_pct=max(self.mark_dd_pct,loss/self.peak)
        return m,up,total
    def account(self):
        self.accrue()
        m,up,equity=self.equity()
        margin={a:abs(self.position[a])*m[a]/20 for a in instruments}
        maintain={a:abs(self.position[a])*m[a]*D('.004') for a in instruments}
        assert equity>sum(maintain.values()) and equity>seed*D('.8')
        positions=[]
        for a in instruments:
            if self.position[a]:
                positions.append({'symbol':a+'USDT','positionSide':'BOTH','initialMargin':str(margin[a]),
                                 'maintMargin':str(maintain[a]),'unrealizedProfit':str(up[a]),
                                 'positionInitialMargin':str(margin[a]),'leverage':20})
        return {'Info':{'assets':[],'positions':positions,'totalInitialMargin':str(sum(margin.values())),
                        'totalMaintMargin':str(sum(maintain.values())),'totalMarginBalance':str(equity),
                        'totalWalletBalance':str(self.balance),'totalUnrealizedProfit':str(sum(up.values()))}}
    def raw_positions(self):
        marks_,pnl,_=self.equity()
        return json.dumps([{'symbol':a+'USDT','positionSide':'BOTH','entryPrice':str(self.average[a]),
                            'positionAmt':str(self.position[a]),'unRealizedProfit':str(pnl[a]),
                            'liquidationPrice':'0','marginType':'cross'} for a in instruments if self.position[a]])
    def archive_get(self,url):
        if url.endswith('exchangeInfo'):
            # This grid remains an explicitly provisional venue-rule input.
            return SimpleNamespace(json=lambda:{'symbols':[{'baseAsset':a,'filters':
                   [{'tickSize':'0.01'},{'minQty':'0.001','stepSize':'0.001'}]} for a in instruments]})
        assert url.endswith('/ticker/bookTicker') and self.clock<=stop
        if self.polls==0:
            for key in self.feeds:
                self.feeds[key].at(self.clock)
        rows=[]
        for a in instruments:
            received,exch,row=self.feeds[a+'-quotes'].at(self.clock)
            assert received<=self.clock
            rows.append({'symbol':row[1],'bidPrice':row[6],'askPrice':row[5]})
        self.polls+=1
        return SimpleNamespace(json=lambda:rows)
    def sleep(self,ms):
        assert ms==5000
        clock=self.clock+ms*1000
        if clock>stop:
            raise EndOfWindow()
        self.set_clock(clock)
    def order(self,side,limit,quantity,asset):
        assert not self.pending_ack and asset in instruments
        p,q=D(str(limit)),D(str(quantity))
        assert q>=D('.001') and q%D('.001')==0 and p*q<=D(20)
        submitted=self.clock
        arrive=submitted+route
        if arrive+route>stop:
            raise EndOfWindow()
        self.set_clock(arrive)
        self.order_id+=1
        self.order_counts[f'{asset}:{side}']+=1
        self.accrue()
        received,exchange,book=self.feeds[asset+'-book'].at(arrive)
        ask,bid=D(book[5]),D(book[6])
        assert D(0)<bid<=ask and exchange<=received<=arrive
        fill_price,capacity=(ask,D(book[4])) if side=='buy' else (bid,D(book[7]))
        fresh=arrive-exchange<=maximum_quote_age
        crosses=(p>=ask if side=='buy' else p<=bid)
        signed_cap=capacity
        if fresh and crosses and asset in self.tape:
            signed_cap=self.tape[asset].reserve(exchange,arrive,side,fill_price,capacity)
        fills=fresh and crosses and signed_cap>=q
        event={'order':self.order_id,'symbol':asset,'side':side,'submitted_utc':iso(submitted),
               'arrival_utc':iso(arrive),'limit':str(p),'quantity':str(q),'book_utc':iso(received),
               'exchange_utc':iso(exchange),'book_price':str(fill_price),'book_capacity':str(capacity),
               'fresh':fresh,'marketable':crosses,'admissible_capacity':str(signed_cap),'modeled_fill':fills}
        if len(self.first_attempts)<12:
            self.first_attempts.append(event)
        if fills:
            self.apply(asset,side,q,fill_price,event)
        else:
            self.timeout_counts['stale' if not fresh else 'resting' if not crosses else 'signed_depletion' if capacity>=q else 'insufficient']+=1
        self.pending_ack=(self.order_id,arrive,fills)
        return self.order_id
    def apply(self,asset,side,qty,price,event):
        prior_qty=self.position[asset]
        average=self.average[asset]
        delta=qty if side=='buy' else -qty
        after=prior_qty+delta
        closed=D(0)
        realised=D(0)
        if not prior_qty or prior_qty*delta>0:
            self.average[asset]=(abs(prior_qty)*average+qty*price)/abs(after)
        else:
            closed=min(qty,abs(prior_qty))
            realised=closed*(price-average)*(1 if prior_qty>0 else -1)
            self.closed_lots+=1
            if realised>0:
                self.won_lots+=1
            if not after:
                self.average[asset]=D(0)
            elif after*prior_qty<0:
                self.average[asset]=price
        commission=qty*price*fee_rate
        self.position[asset]=after
        self.balance+=realised-commission
        self.gross+=realised
        self.fees+=commission
        self.fills.append({**event,'position_before':str(prior_qty),'position_after':str(after),
                 'filled_quantity':str(qty),'realized_closed_quantity':str(closed),'realized_gross':str(realised),
                 'fee':str(commission)})
        if not any(self.position.values()):
            self.flat_cycles.append({'utc':iso(self.clock),'fills_so_far':len(self.fills),
                                     'net_realized':str(self.balance-seed)})
    def cancel(self,identifier):
        previous,arrive,full=self.pending_ack
        assert identifier==previous and self.clock==arrive
        self.set_clock(arrive+route)
        self.pending_ack=None
    def execute(self):
        self.init()
        try:
            self.call('main')
        except EndOfWindow:
            pass
        else:
            raise AssertionError('Unexpected early loop return')
        self.accrue()
        m,u,v=self.equity()
        ledger_total=seed+self.gross-self.fees+self.funding
        assert abs(self.balance-ledger_total)<D("1e-20"), (self.balance,ledger_total)
        return {'polls':self.polls,'last_modeled_utc':iso(self.clock),
                'order_counts':dict(self.order_counts),'unfilled_at_arrival':dict(self.timeout_counts),
                'first_attempts':self.first_attempts,'fills':self.fills,'funding_events':self.funding_events,
                'flat_portfolio_cycles':self.flat_cycles,'open_positions':{a:str(self.position[a]) for a in instruments},
                'closing_events_at_average_entry':self.closed_lots,
                'gross_positive_closing_lots':self.won_lots,
                'realized_gross_usdt':str(self.gross),'modeled_fees_usdt':str(self.fees),
                'funding_usdt':str(self.funding),'wallet_realized_usdt':str(self.balance),
                'marked_terminal_equity_usdt':str(v),'sampled_equity_max_drawdown_usdt':str(self.max_dd),
                'sampled_equity_max_drawdown_fraction':str(self.mark_dd_pct)}

with ExitStack() as stack:
    feeds={key:Feed(key,stack) for key in rules if key.endswith(('-quotes','-book'))}
    tape={}
    if use_signed:
        manifest=json.loads((root/'official-print-receipts.json').read_bytes())
        tape={r['asset']:SignedTrades(r,stack) for r in manifest}
    model=Model(feeds,tape)
    replay=model.execute()
    receipt={key:f.receipt() for key,f in feeds.items()}
report={'id':4426,'modeled_replay':replay,'feed_receipts':receipt,'results':[],
        'protocol_sha256':hashlib.sha256((root/'protocol.md').read_bytes()).hexdigest(),
        'published_executable_sha256':prior.CODE_SHA,'signed_trade_gate':use_signed,'reading_scope':'Resting matches during cancel not counted. Venue quantity grid provisional.'}
output='round130-4426-signed-replay.json' if use_signed else 'round130-4426-stateful-diagnostic.json'
(root/output).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print({k:v for k,v in replay.items() if k not in ('fills','first_attempts','funding_events')},flush=True)
print('fills',len(replay['fills']),flush=True)



