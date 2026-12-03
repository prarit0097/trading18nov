"""Printed-price envelopes for the seven fully modeled native #4828 shorts."""
from collections import Counter
from decimal import Decimal as D, ROUND_FLOOR, ROUND_CEILING
from hashlib import sha256
from pathlib import Path
from basket_replay import levels
from grid_release import load, seal
from reversal_price import BLOCKS, archives, COINS
from reversal_transfer_price import unpack

HERE=Path(__file__).resolve().parent
COST=D('.00089')
STRESS=D('.001335')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def source():
    product=load(HERE/'openlot_802_market.json.gz')['products']['demo']
    out={}
    for prefix, name in (('reversal_price','original'),('reversal_transfer','transfer')):
        prices=HERE/(prefix+'_results.json.gz');src=HERE/(prefix+'_source.json.gz')
        history=load(prices)['blocks'];signals=load(src)['blocks']
        transfer=unpack(load(HERE/'reversal_transfer_inputs.json.gz')) if name=='transfer' else None
        for block,b in history.items():
            market=transfer[block][0] if transfer else archives(block,BLOCKS[block][1])[0]
            dirs={e['t']:next(iter(e['anchors'].values()))['side'] for e in signals[block]['events']}
            dates=[]
            for e in b['venues']['demo']['arms']['candidate']['events']:
                t=e['t'];m=e['standalone']
                if m['status']!='modeled':continue
                assert dirs[t]==-1
                assets={}
                for s in COINS:
                    tr=market['demo','1m',s];mark=market['demo','1m','MARK:'+s]
                    def pick(data,keys,grid):
                        return {str(u):[data[u][k] for k in keys] for u in grid if u in data}
                    assets[s]=dict(prior=tr[t-60]['close'],tick=product[s]['tick_size'],quantity=str(3*D(product[s]['contract_value'])),
                         trade=pick(tr,('open','high','low','volume'),range(t,t+601,60)),
                         mark=pick(mark,('open','high','low'),range(t,t+600,60)))
                dates.append(dict(t=t,old_net=m['net'],old_stress=m['stress'],assets=assets))
            out[name+'_'+block]=dict(offers=len(dirs),data=dates,price_source=digest(prices),signal_source=digest(src))
    return out


def leg(t,asset,*,concession_bp=D(0)):
    q,tick=D(asset['quantity']),D(asset['tick'])
    trade={int(k):[D(str(i)) for i in r] for k,r in asset['trade'].items()}
    mark={int(k):[D(str(i)) for i in r] for k,r in asset['mark'].items()}
    op,hi,lo,volume=trade[t]
    assert volume>=3
    idx=lambda price,up:int((price/tick).to_integral_value(rounding=ROUND_CEILING if up else ROUND_FLOOR))
    floor=idx(D(str(asset['prior']))*(1-concession_bp/10000),True)*tick
    def exits(x):
        stop,target=levels(x,tick,-1)
        ending=t+600;trigger='deadline'
        for u in range(t,t+600,60):
            if u not in mark:return
            first,high,low=mark[u]
            if high<stop and low>target:continue
            ending=u+60;trigger='stop' if first>=stop or (first>target and high>=stop) else 'target'
            break
        bar=trade.get(ending)
        if not bar or bar[3]<3:return
        return [max(y,target) if trigger=='target' else y for y in (bar[2],bar[1],bar[0])]
    def pnl(x,y,c):return q*((x-y)-c*(x+y))
    p=exits(op);assert p
    answer=dict(floor_price=str(floor),open_pass=op>=floor,any_print=hi>=floor,all_prints=lo>=floor,base_open=float(pnl(op,p[2],COST)),stress_open=float(pnl(op,p[2],STRESS)))
    for label,minimum in (('all',lo),('floor',max(lo,floor))):
        span=range(idx(minimum,True),idx(hi,False)+1);bounds={};missing=0
        for j in span:
            x=tick*j;pair=exits(x)
            if not pair:missing+=1;continue
            for cost,c in (('net',COST),('stress',STRESS)):
                worst,best=pnl(x,pair[1],c),pnl(x,pair[0],c)
                if cost not in bounds:bounds[cost]=[worst,best]
                else:bounds[cost]=[min(worst,bounds[cost][0]),max(best,bounds[cost][1])]
        answer[label]=dict(ticks=len(span),missing=missing,bounds={k:list(map(float,b)) for k,b in bounds.items()})
    return answer


def outcome(pack,*,concession_bp=D(0)):
    out={}
    for key,b in pack.items():
        events=[]
        for rec in b['data']:
            legs={s:leg(rec['t'],a,concession_bp=concession_bp) for s,a in rec['assets'].items()}
            for earlier,fld in (('old_net','base_open'),('old_stress','stress_open')):
                assert abs(rec[earlier]-sum(a[fld] for a in legs.values()))<1e-8
            event=dict(t=rec['t'],legs=legs,old_net=rec['old_net'],old_stress=rec['old_stress'])
            for cond in ('open_pass','any_print','all_prints'):event[cond]=all(v[cond] for v in legs.values())
            for label in ('all','floor'):
                ok=all(v[label]['ticks'] and not v[label]['missing'] for v in legs.values())
                event[label]={k:[sum(v[label]['bounds'][k][i] for v in legs.values()) for i in (0,1)] for k in ('net','stress')} if ok else None
            events.append(event)
        out[key]=dict(offers=b['offers'],events=events)
    return out


def main():
    import sys
    data=HERE/'printed_floor_inputs.json.gz';result=HERE/'printed_floor_results.json.gz'
    if '--build' in sys.argv or '--raw' in sys.argv:
        packs=source()
        if '--build' in sys.argv:seal(data,packs)
        else:assert packs==load(data)
    scored=dict(blocks=outcome(load(data)),source_sha256=digest(data),
                protocol_sha256=sha256((HERE/'printed_floor_protocol.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest())
    if '--build' in sys.argv:seal(result,scored)
    assert scored==load(result)
    for label,b in scored['blocks'].items():
        for e in b['events']:print(label,e['t'],round(e['old_stress'],5),e['open_pass'],e['any_print'],e['all_prints'],e['all'],e['floor'])


if __name__=='__main__':main()
