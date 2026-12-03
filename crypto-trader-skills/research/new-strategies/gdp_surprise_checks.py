"""Audit the scheduled release vintage, pre-release forecast, fit and each native outcome."""
from fractions import Fraction as Q
from collections import defaultdict
from decimal import Decimal as D
import gzip,json,sys
from gdp_surprise_sources import DOC,BARS,SIGNALS,PROTO,read,sha,NY
from gdp_surprise_delta import MKT,OUT,TERMS,CACHE
from fomc_post_checks import COINS,EQ,budget,verify_path,summary,match
from datetime import datetime

def audit(raw):
    releases=read(DOC);records=read(BARS)['records'];signals=read(SIGNALS);native=read(MKT);reports=read(OUT)
    assert releases['protocol']==sha(PROTO.read_bytes()) and signals['docs']==sha(DOC.read_bytes()) and signals['bars']==sha(BARS.read_bytes())
    assert native['terms_sha256']==sha(TERMS.read_bytes()) and native['signals_sha256']==sha(SIGNALS.read_bytes()) and reports['native']==sha(MKT.read_bytes())
    tr=defaultdict(list)
    if raw:
        import openpyxl
        wb=CACHE/'gdp.xlsx';assert sha(wb.read_bytes())==releases['workbook_sha256']
        book=openpyxl.load_workbook(wb,read_only=True,data_only=True)
        for r in list(book['TrackingArchives'].values)[1:]:
            if isinstance(r[0],datetime) and isinstance(r[1],datetime) and isinstance(r[27],(float,int)):tr[r[1].date().isoformat()].append((r[0].date().isoformat(),r[27]))
    points={}
    for r in releases['release']:
        assert r['state']=='verified';n=r['original'];dt=datetime.fromtimestamp(n['event'],NY);assert dt.date().isoformat()==r['day'] and r['last_forecast_day']<r['day'] and r['t']==n['event']+60
        assert str(n['actual']).lstrip('-') in n['headline'] and '8:30' in n['clock'] and dt.hour==8 and dt.minute==30
        prior=round(D(r['archive_forecast']),1);assert prior==round(D(r['track_forecast']),1) and round(D(r['track_actual']),1)==D(n['actual'])
        assert Q(r['x'])==Q(n['actual'])-Q(prior)
        if raw:
            dated=[z for z in tr[r['quarter']] if z[0]<r['day']];last=max(d[0] for d in dated)
            assert last==r['last_forecast_day'] and any(str(v)==r['archive_forecast'] for day,v in dated if day==last)
            assert sha((CACHE/(sha(n['url'].encode())+'.html')).read_bytes())==n['sha256']
        points[r['day']]=[Q(r['x']),[]]
    for s in records:
        rawspot=s['raw'].encode();assert sha(rawspot)==s['sha256'];bars=json.loads(rawspot)
        assert [r[0] for r in bars]==[s['t']*1000+60000*i for i in range(11)] and all(Q(r[5])>0 for r in bars)
        if raw:assert rawspot==(CACHE/(s['day']+'-'+s['symbol']+'.json')).read_bytes()
        points[s['day']][1].append(Q(bars[-1][1])/Q(bars[0][1])-1)
    assert len(points)==len(signals['events']) and all(len(v)==2 for _,v in points.values())
    train=[(x,sum(y)/2) for day,(x,y) in points.items() if day<'2025'];b=sum(x*y for x,y in train)/sum(x*x for x,y in train)
    assert len(train)==signals['trained'] and abs(float(b)-float(signals['beta']))<1e-15
    for v in signals['events']:
        x,parts=points[v['day']];prediction=b*x;assert (abs(prediction)>Q(267,100000))==v['above_stress'] and ((prediction>0)-(prediction<0))==v['side'] and abs(float(sum(parts)/2)-float(v['y']))<1e-15
    for venue,meta in read(TERMS)['products'].items():
        tape=defaultdict(lambda:defaultdict(dict))
        for p in native['pages']:
            r=p['receipt']
            if r['venue']!=venue:continue
            bytime={a[0]:a for a in p['rows']}
            if raw:
                source=gzip.decompress((CACHE/'delta'/(sha(r['url'].encode())+'.gz')).read_bytes())
                assert sha(source)==r['sha256']
                projected={b['time']:[b[k] for k in ('time','open','high','low','close')]+[b.get('volume')] for b in json.loads(source)['result'] if b['time'] in bytime}
                assert projected==bytime
            tape[r['resolution']][r['symbol']].update(bytime)
        for yr,w in reports['years'].items():
            for name,g in w['groups'].items():
                a=g['venues'][venue];expect=[v for v in signals['events'] if v['day'].startswith(yr) and v['side'] and (name=='direction' or v['above_stress'])]
                assert [(i['t'],i['side']) for i in expect]==[(i['t'],i['side']) for i in a['events']]
                for arm in a['standalone']:
                    scope,policy=arm.split('_');cash=peak=EQ;dd=D(0);suspended=False
                    for e in a['events']:
                        t=e['t'];active={};direction={'candidate':e['side'],'long':1,'reverse':-e['side']}[policy]
                        for symbol in COINS:
                            rows=[tape['5m'][symbol].get(t-60-i*300) for i in range(1,25)];prev=tape['1m'][symbol].get(t-60)
                            if all(rows) and prev and prev[5] and meta[symbol]['state']=='live' and meta[symbol]['trading_status']=='operational':
                                vv=sum(D(str(v[4]))*D(str(v[5]))*D(str(meta[symbol]['contract_value'])) for v in rows)
                                if vv:active[symbol]=(vv,D(str(prev[4])))
                        for mode,equity in [('standalone',EQ),('accounts',cash)]:
                            z=e[mode][arm]
                            if mode=='accounts' and suspended:assert z['status']=='suspended';continue
                            rank,rej,chosen,lev,parts,decision=budget(active,meta,equity,D(0),COINS if scope=='five' else COINS[:4])
                            assert rank==z['ranked'] and rej==set(z['rejected']) and decision==z['planner']
                            if chosen:verify_path(t,direction,chosen,lev,parts,meta,tape['1m'],equity,D(0),z)
                            else:assert z['status']==decision
                            if mode=='accounts' and z['status']=='unknown_exit':suspended=True
                            if mode=='accounts' and z['status']=='settled':cash+=D(str(z['net']));peak=max(peak,cash);dd=max(dd,peak-cash)
                    for mode in ('standalone','accounts'):summary([e[mode][arm] for e in a['events']],a[mode][arm])
                    match(None if suspended else float(cash-EQ),a['accounts'][arm]['terminal_net']);match(None if suspended else float(dd),a['accounts'][arm]['terminal_drawdown'])
    print('verified',len(points),'official releases',len(records),'spot receipts',len(native['pages']),'Delta pages; all controls and running balances')
if __name__=='__main__':audit('--raw' in sys.argv)
