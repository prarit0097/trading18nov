"""Independent canonical-UTC schedule, OHLC offsets, full funding-clear directions, and training barrier."""
from datetime import date,timedelta
from fractions import Fraction as Q
import json,sys,statistics
from expiry_gap import DOC,OUT,P,CACHE,read,sha
def audit(raw):
    doc,out=read(DOC),read(OUT);res=out['development']
    assert doc['registration']==sha(P.read_bytes()) and out['source']==sha(DOC.read_bytes())
    day=date(2020,1,1);last=date(2024,12,31);wanted=[]
    while day<=last:
        if day.weekday()==4 and (day+timedelta(days=7)).month!=day.month:wanted.append(day.isoformat())
        day+=timedelta(days=1)
    assert doc['days']==wanted==[d['day'] for d in res['events']] and max(doc['days'])<'2025'
    anchors={}
    for coin in ('BTC','ETH'):
        bydate={}
        for q in doc['fixes'][coin]['receipts']:
            assert q['url'].startswith('https://www.deribit.com/api/v2/public/get_delivery_prices?index_name='+coin.lower()+'_usd')
            if raw:
                src=(CACHE/(sha(q['url'].encode())+'.raw')).read_bytes();assert sha(src)==q['sha256']
                orig=json.loads(src)['result']['data'];assert len(orig)==q['n'] and {z['date']:str(z['delivery_price']) for z in orig if z['date'] in wanted}==q['selected']
            assert not (set(bydate)&set(q['selected']));bydate.update(q['selected'])
        assert bydate==doc['fixes'][coin]['prices'];anchors[coin]=bydate
    k={(v['day'],v['symbol']):v for v in doc['spot']};assert len(k)==2*len(wanted)
    signed=[];base=[];stress=[];ranges=[];usable=0
    for d,r in zip(wanted,res['events']):
        quote=[];ret=[]
        for coin in ('BTC','ETH'):
            q=k[d,coin];assert q['url'].startswith('https://api.exchange.coinbase.com/products/'+coin+'-USD/candles?')
            if raw and 'sha256' in q:
                source=(CACHE/(sha(q['url'].encode())+'.raw')).read_bytes();assert sha(source)==q['sha256'] and json.loads(source)==q['raw']
            if q['state']!='verified' or d not in anchors[coin]:continue
            bars={v[0]:v for v in q['raw']};t=r['entry'];assert all(m in bars and bars[m][5]>0 for m in range(t-120,t+601,60))
            quote.append(Q(anchors[coin][d])/Q(str(bars[t-120][4]))-1);ret.append(Q(str(bars[t+600][3]))/Q(str(bars[t][3]))-1)
        if len(quote)<2:assert r['state']=='unknown';continue
        usable+=1;direction=1 if min(quote)>Q(267,100000) else -1 if max(quote)<-Q(267,100000) else 0;assert r['state']=='verified' and r['side']==direction
        if not direction:continue
        y=sum(ret)/2;cost=(2+y)*Q(89,100000);signed.append(direction*y);base.append(direction*y-cost);stress.append(direction*y-Q(3,2)*cost);ranges.append(abs(y))
        assert abs(float(stress[-1])-float(r['stress']))<1e-15
    n=len(signed);med=statistics.median(ranges) if n else None;avg=sum(stress)/n if n else None
    assert usable==res['usable'] and n==res['n'] and res['wins']==dict(signed=sum(x>0 for x in signed),net=sum(x>0 for x in base),stress=sum(x>0 for x in stress))
    assert bool(usable>=48 and n>=5 and med>Q(267,100000) and avg>0)==res['admit']
    return dict(dates=len(wanted),two_asset_complete=usable,qualified=n,development_median_absolute_bp=float(med*10000) if med is not None else None,mean_stressed_signed_bp=float(avg*10000) if avg is not None else None,holdout_opened=bool(res['admit']))
if __name__=='__main__':print(audit('--raw' in sys.argv))
