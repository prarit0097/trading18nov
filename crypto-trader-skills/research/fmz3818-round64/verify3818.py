"""Independently replay authored grid decisions and validate fills against the original tapes."""
import csv,gzip,hashlib,json,math
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path
from sys import argv
root=Path(__file__).parent
receipt=root/argv[1]
document=json.load(gzip.open(receipt,'rt'))
start,stop=document['start_ms'],document['stop_ms']
date=datetime.fromtimestamp(start/1000,tz=timezone.utc).strftime('%Y-%m-%d')
input_dir=root if date=='2021-08-01' else root/date
wallet=D(str(document['initial_wallet']))
fee=D(str(document['fee_rate']))
coinnames=['BTC','ETH','TRX','LTC']
contracts={r['instId']:D(r['ctVal']) for r in document['instruments']}

def close(a,b,atol=1e-9):
    assert math.isclose(float(a),float(b),rel_tol=0,abs_tol=atol),(a,b)

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def check_inputs():
    queries=defaultdict(set)
    for replay in document['results']:
        for poll in replay['decisions']:
            for row in poll[3]: queries[row['instId']].add(poll[1]*1000)
        for f in replay['fills']: queries[f['instId']].add(f['at_ms']*1000)
        for at,_,notional in replay['marks']:
            if notional:
                for s in contracts: queries[s].add(at*1000)
    tables={}
    streams={}
    for s, clocks in queries.items():
        needed=iter(sorted(clocks))
        threshold=next(needed,None)
        previous=None
        actual_count=0
        prices={}
        src=input_dir/f'{s}-quotes.csv.gz'
        expected_venue='okex-swap' if s.endswith('-SWAP') else 'okex-futures'
        with gzip.open(src,'rt',newline='') as fh:
            for r in csv.DictReader(fh):
                assert r['symbol']==s and r['exchange']==expected_venue
                if any(not r[k] for k in ('ask_price','bid_price','ask_amount','bid_amount')): continue
                ex=int(r['timestamp']); ts=max(ex,int(r['local_timestamp']))
                if previous: assert previous[0]<=ts
                while threshold is not None and threshold<ts:
                    assert previous is not None
                    prices[threshold]=previous
                    threshold=next(needed,None)
                if threshold is None: break
                previous=(ts,ex,D(r['ask_price']),D(r['bid_price']),D(r['ask_amount']),D(r['bid_amount']))
                actual_count+=1
        if threshold is not None:
            assert previous is not None
            prices[threshold]=previous
            for t in needed: prices[t]=previous
        assert set(prices)==clocks
        tables[s]=prices
        streams[s]={'venue':expected_venue,'raw_quote_sha256':sha(src),'queried_clocks':len(clocks),'original_rows_processed':actual_count}
        print('Raw BBO verified',s,len(prices),flush=True)
    return tables,streams

def check_funding():
    result={}
    dual=set(row['at_ms'] for r in document['results'] for row in r['funding'])
    if not dual: return result
    for s in contracts:
        if not s.endswith('-SWAP'): continue
        selected=defaultdict(dict)
        p=input_dir/f'{s}-funding.csv.gz'
        digest=sha(p)
        with gzip.open(p,'rt',newline='') as fh:
            for r in csv.DictReader(fh):
                assert r['symbol']==s and r['exchange']=='okex-swap'
                at=max(int(r['timestamp']),int(r['local_timestamp']))
                for t in dual:
                    if at>t*1000: continue
                    if r['mark_price'] and at>=selected[t].get('mark_visible_us',0):
                        selected[t].update(mark_price=r['mark_price'],mark_visible_us=at)
                    if r['funding_timestamp']==str(t*1000) and r['funding_rate'] and at>=selected[t].get('rate_visible_us',0):
                        selected[t].update(funding_rate=r['funding_rate'],rate_visible_us=at)
        for t in dual: result[(s,t)]={**selected[t],'archive_sha256':digest}
    return result

def run(original, sourcequotes, sourcefunding):
    delay=original['delay']
    previous_clock=None
    book={}
    expected=[]
    all_polls=original['decisions']
    for i in range(0,len(all_polls),2):
        tick,seen,phase,near=all_polls[i]
        a,b,farphase,far=all_polls[i+1]
        assert (tick,seen,phase,farphase)==(a,b,'SWAP','FUTURES') and seen==tick+delay
        if previous_clock is not None: assert tick==previous_clock
        assert [s['instId'].split('-')[0] for s in near]==coinnames
        assert [s['instId'].split('-')[0] for s in far]==coinnames
        last_action=seen+(delay if i==0 else 0)
        for n,f in zip(near,far):
            for row in (n,f):
                s=row['instId']
                proof=sourcequotes[s][seen*1000]
                assert proof[:2]==(row['visible'],row['ex'])
                for observed, measured in zip(proof[2:],(row['ask'],row['bid'],row['askQty'],row['bidQty'])):
                    close(observed,measured)
                assert proof[0]<=seen*1000 and seen*1000-proof[0]<=document['quote_max_age_us']
            coin=n['instId'].split('-')[0]
            spread=f['bid']-n['ask']
            if coin not in book:
                step=.005*((f['bid']+n['ask'])/2)
                levels=[[spread-step/2-j*step,False] for j in (2,1,0) if spread-step/2-j*step>0]
                levels.extend([spread+step/2+j*step,False] for j in (0,1,2))
                book[coin]=(step,spread,levels)
            if not spread: continue
            step,prev,levels=book[coin]
            while spread>=levels[-1][0]: levels.append([levels[-1][0]+step,False])
            while spread<=levels[0][0] and levels[0][0]-step>0: levels.insert(0,[levels[0][0]-step,False])
            for ix in range(len(levels)-1):
                below,above=levels[ix:ix+2]
                if prev<=below[0]<spread and not below[1]:
                    below[1]=True
                    expected.append((last_action,coin,True))
                    last_action+=delay
                elif prev>=below[0]>spread and above[1]:
                    above[1]=False
                    expected.append((last_action,coin,False))
                    last_action+=delay
            book[coin]=(step,spread,levels)
        previous_clock=last_action+8000
    for coin,(_,_,levels) in book.items():
        other=original['grid'][coin+'_USDT']
        assert len(other)==len(levels)
        for (px,flag),row in zip(levels,other):
            assert flag==row['sell']
            close(px,row['price'])
    fills=original['fills']; requests=original['requests']
    assert len(fills)==len(requests)==len(expected)*2
    for i,(sent,coin,opening) in enumerate(expected):
        pair=fills[2*i:2*i+2]
        orders=requests[2*i:2*i+2]
        assert [r['side'] for r in pair] == (['buy','sell'] if opening else ['sell','buy'])
        assert [r['instId'] for r in pair] == [coin+'-USDT-SWAP',coin+'-USDT-210924']
        for row,order in zip(pair,orders):
            assert all(v==row[k] for k,v in order.items())
            assert row['submitted_ms']==sent and row['at_ms']==sent+delay and row['sz']=='1'
            assert row['group']==i+1 and row['opening']==opening
    by_side=defaultdict(int)
    realized=D(0); all_fees=D(0); all_funding=D(0)
    lots=defaultdict(lambda: [0,D(0)])
    commons=defaultdict(lambda: [0,D(0),D(0)])
    gross_curve=D(0); net_curve=D(0); high=wallet; closed_dd=D(0)
    cycles=[]
    seq=0
    max_age=0
    mark_buffer=wallet
    margin_used=D(0)
    def check_mark(at,out_eq,out_notional):
        nonlocal mark_buffer, margin_used
        net=wallet+realized-all_fees+all_funding
        nom=D(0)
        for s,(qty,entry) in lots.items():
            if qty:
                q=sourcequotes[s][at*1000]
                px=(q[2]+q[3])/2
                net+=qty*(px-entry)*contracts[s]
                nom+=abs(qty)*px*contracts[s]
        close(net,out_eq); close(nom,out_notional)
        mark_buffer=min(mark_buffer,net-nom/D(str(document['leverage'])))
        margin_used=max(margin_used,nom/D(str(document['leverage'])))
        return net
    timed=defaultdict(lambda:[[],[],[]])
    for r in fills: timed[r['at_ms']][0].append(r)
    for r in original['funding']: timed[r['at_ms']][1].append(r)
    for r in original['marks']: timed[r[0]][2].append(r)
    marked_peak=wallet; marked_dd=D(0); final=wallet
    for at,(order_rows,funding_rows,marks) in sorted(timed.items()):
        for f in funding_rows:
            s=f['symbol']
            expected_fields=sourcefunding[(s,at)]
            assert all(f[k]==v for k,v in expected_fields.items())
            assert f['quantity']==lots[s][0] and not order_rows
            payout=-lots[s][0]*contracts[s]*D(f['mark_price'])*D(f['funding_rate'])
            close(payout,f['cash'])
            all_funding+=payout
            commons[s.split('-')[0]][2]+=payout
        pair=[]
        for idx,(a,s) in enumerate(zip(order_rows,[r['instId'] for r in order_rows])):
            ask=a['side']=='buy'; direction=1 if a['posSide']=='long' else -1
            q=sourcequotes[s][at*1000]
            capacity=q[4] if ask else q[5]
            px=q[2] if ask else q[3]
            assert (a['quote_us'],a['exchange_us'])==q[:2]
            assert max(0,a['at_ms']*1000-q[0])<=document['quote_max_age_us']
            max_age=max(max_age,at*1000-q[0])
            close(capacity,a['cap']); close(px,a['price'])
            by_side[(s,ask,*q[:2])]+=1
            assert by_side[(s,ask,*q[:2])]<=capacity
            qty,entry=lots[s]
            this_fee=px*contracts[s]*fee
            this_pnl=D(0)
            if a['opening']:
                entry=(abs(qty)*entry+px)/(abs(qty)+1)
            else:
                assert abs(qty)>=1
                this_pnl=direction*(px-entry)*contracts[s]
            qty+=1 if ask else -1
            assert qty==a['quantity_after']
            lots[s]=[qty,entry if qty else D(0)]
            close(this_fee,a['fee']); close(this_pnl,a['realized'])
            realized+=this_pnl; all_fees+=this_fee
            pair.append((this_pnl,this_fee))
            assert len(marks)>idx
            final=check_mark(*marks[idx])
            marked_peak=max(marked_peak,final)
            marked_dd=max(marked_dd,(marked_peak-final)/marked_peak)
            if len(pair)==2:
                net_qty,entry_fees,carry=commons[s.split('-')[0]]
                fees=sum(p[1] for p in pair)
                pnl=sum(p[0] for p in pair)
                if a['opening']:
                    commons[s.split('-')[0]]=[net_qty+1,entry_fees+fees,carry]
                else:
                    assert net_qty>0
                    trade_fees=entry_fees/net_qty+fees
                    funding=carry/net_qty
                    net=pnl-trade_fees+funding
                    commons[s.split('-')[0]]=[net_qty-1,entry_fees-entry_fees/net_qty,carry-funding]
                    cycles.append((pnl,net,trade_fees,funding))
                    gross_curve+=pnl; net_curve+=net
                    high=max(high,wallet+net_curve)
                    closed_dd=max(closed_dd,(high-wallet-net_curve)/high)
                pair=[]
        assert not pair
        for markrow in marks[len(order_rows):]:
            final=check_mark(*markrow)
            marked_peak=max(marked_peak,final)
            marked_dd=max(marked_dd,(marked_peak-final)/marked_peak)
    assert len(cycles)==len(original['cycles']) and len(cycles)==original['metrics']['trades']
    for own,other in zip(cycles,original['cycles']):
        for a,b in zip(own,[other['gross'],other['net'],other['fees'],other['funding']]):
            close(a,b)
    for s,(qty,entry) in lots.items():
        assert qty==original['finalPositions'][s]['qty']
        close(entry,original['finalPositions'][s]['price'])
    for needed,x in [
      ('gross_pnl',gross_curve),('net_pnl',net_curve),('max_drawdown',closed_dd),
      ('marked_dd_ratio',marked_dd),('total_fees',all_fees),('total_funding',all_funding),
      ('closed_funding',sum(c[-1] for c in cycles)),('marked_net',final-wallet),
      ('margin_min_headroom',mark_buffer),('margin_max_used',margin_used)]:
        close(original['metrics'][needed],x)
    assert original['metrics']['wins']==sum(c[1]>0 for c in cycles)
    assert original['metrics']['open_pairs']==sum(p[0] for p in commons.values())
    print('Independent clock/grid/ledger verified',delay,len(all_polls)//2,len(fills),len(cycles),'max execution quote age us',max_age,flush=True)
    return {'latency_ms':delay,'verified_polls':len(all_polls)//2,'verified_fills':len(fills),
            'verified_paired_closures':len(cycles),'max_execution_quote_age_us':max_age}

if __name__=='__main__':
    assert sha(root/'3818.md')==document['source_sha256']
    assert sha(root/'template-276298.md')==document['official_helper_sha256']
    q,streams=check_inputs()
    f=check_funding()
    checked=[run(d,q,f) for d in document['results']]
    report={'receipt_sha256':sha(receipt),'streams':streams,'verified':checked,'date':date}
    (root/(receipt.name+'.verified.json')).write_text(json.dumps(report,indent=2)+'\n',encoding="utf8",newline="\n")
