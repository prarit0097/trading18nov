from collections import Counter
from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import sys, gzip, json
from reversal_price import BLOCKS, archives, COINS
from reversal_transfer_extract import raw
from grid_release import load,seal
ROOT=Path(__file__).resolve().parent
VENUES=('demo','production')
ARMS=('candidate','reversed')


def sources():
    terms=load(ROOT/'openlot_802_market.json.gz')['products']
    alternate,conflicts=raw();assert conflicts==0
    out={}
    for family,prefix in [('original','reversal_price'),('transfer','reversal_transfer')]:
        sp=ROOT/(prefix+'_source.json.gz');rp=ROOT/(prefix+'_results.json.gz')
        src=load(sp);ret=load(rp)
        for k,b in src['blocks'].items():
            m,h=alternate[k] if family=='transfer' else archives(k,BLOCKS[k][1])
            if family=='original' or k=='august':
                # Portable seasonal inputs omit t-120 by design. Retrieve the same hashed
                # raw response behind every registered traded series before declaring a gap.
                season=BLOCKS[k][1] if family=='original' else 'seasonal_room_08_production.json.gz'
                for page in load(ROOT/season):
                    s=page['symbol']
                    if s not in COINS:continue
                    url=page['url']
                    body=Path('F:/Trade-research-scratch/seasonal-room/production')/(sha256(url.encode()).hexdigest()+'.gz')
                    raw_bytes=gzip.decompress(body.read_bytes())
                    assert sha256(raw_bytes).hexdigest()==page['response_sha256']
                    h[url]=page['response_sha256']
                    series=m['production','1m',s]
                    for rec in json.loads(raw_bytes)['result']:
                        t=rec['time']
                        if t in series:
                            assert all(series[t][n]==rec[n] for n in ('close','volume'))
                        else:series[t]=rec
            orig=ret['blocks'][k]
            indices={(v,arm):{x['t']:x['standalone'] for x in orig['venues'][v]['arms'][arm]['events']} for v in VENUES for arm in ARMS}
            rows=[]
            for e in b['events']:
                t=e['t'];side=next(iter(e['anchors'].values()))['side'];prior={};returns={}
                for v in VENUES:
                    prior[v]={}
                    for s in COINS:
                        candles=m[v,'1m',s];prior[v][s]=[str(3*D(terms[v][s]['contract_value']))]
                        for ts in (t-120,t-60):
                            bar=candles.get(ts)
                            prior[v][s].append(None if bar is None else [bar['time'],bar['close'],bar['volume']])
                    returns[v]={}
                    for a in ARMS:
                        z=indices[v,a][t]
                        returns[v][a]={k:z.get(k) for k in ('status','gross','fee','drag','net','stress')}
                        if z['status']=='modeled':
                            agg=sum(D(str(l['gross']))-D('1.5')*(D(str(l['drag']))+D(str(l['fee']))) for l in z['legs'].values())
                            assert abs(agg-D(str(z['stress'])))<D('0.00000001')
                rows.append(dict(t=t,side=side,prior=prior,returns=returns))
            out[family+'_'+k]=dict(rows=rows,market_sources=h,source_sha=sha256(sp.read_bytes()).hexdigest(),result_sha=sha256(rp.read_bytes()).hexdigest())
    return out


def verdict(row):
    money={}
    for v,coins in row['prior'].items():
        pnl=D(0);valid=True
        for s,(quantity,early,late) in coins.items():
            if not early or not late or min(early[2],late[2])<3:
                valid=False;continue
            assert [early[0],late[0]]==[row['t']-120,row['t']-60]
            p1,p2=D(str(early[1])),D(str(late[1]))
            pnl+=D(quantity)*(row['side']*(p2-p1)-D('.001335')*(p1+p2))
        money[v]=float(pnl) if valid else None
    return ('unknown' if None in money.values() else 'confirmed' if min(money.values())>0 else 'declined'),money


def score(pack):
    results={}
    for k,b in pack.items():
        rows=[];count=Counter()
        for r in b['rows']:
            state,net=verdict(r);count[state]+=1
            rows.append(dict(t=r['t'],side=r['side'],status=state,prior_stress=net,returns=r['returns']))
        results[k]=dict(rows=rows,counts=dict(count))
    return results


def main():
    p=ROOT/'prior_echo_data.json.gz'
    if '--build' in sys.argv:seal(p,sources())
    if '--raw' in sys.argv:assert load(p)==sources()
    return score(load(p))


if __name__=='__main__':
    for k,g in main().items():
        print(k,g['counts'])
        for r in g['rows']:
            if r['returns']['demo']['candidate']['status']=='modeled':
                print(r['t'],r['status'],r['prior_stress'],[(v,r['returns'][v]['candidate']['status'],r['returns'][v]['candidate']['stress'],r['returns'][v]['reversed']['stress']) for v in VENUES])
