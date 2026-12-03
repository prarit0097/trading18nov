"""Independent original-press and fractional slope audit, millisecond native execution checks."""
import json,gzip,re,sys
from collections import defaultdict,Counter
from fractions import Fraction as Q
from decimal import Decimal as D
from datetime import datetime
from urllib.parse import urlparse,parse_qs
from claims_move_sources import ROOT,CACHE,DOCS,BARS,SIGNALS,sha,read
from claims_move_delta import MKT,OUT,TERMS
from fomc_post_checks import COINS,EQ,budget,verify_path,summary,match

def sources(raw):
    releases,spot,registered=map(read,(DOCS,BARS,SIGNALS));yy={};xx={}
    assert registered['docs']==sha(DOCS.read_bytes()) and registered['bars']==sha(BARS.read_bytes())
    for y,idx in zip((2024,2025,2026),releases['indexes']):
        assert [r['day'] for r in releases['release'] if r['day'][:4]==str(y)]==[k for k,h in idx['dates']]
        if raw:
            doc=(CACHE/f'index-{y}.html').read_bytes();assert sha(doc)==idx['source_sha256']
            hrefs=re.findall(rb'/press/\d{4}/(\d{6})\.pdf',doc,re.I)
            dates=[datetime.strptime(f.decode(),'%m%d%y').date().isoformat() for f in hrefs]
            assert [d for d in dates if d<='2026-11-30']==[d for d,_ in idx['dates']]
    for r in releases['release']:
        day=r['day'];assert r['state']=='verified'
        if raw:assert sha((CACHE/(day+'.pdf')).read_bytes())==r['sha256']
        s=r['first_page'];prefix=s[s.lower().index('advance figure for seasonally adjusted initial claims'):].split('4-week moving average')[0]
        # Value and reported comparison from the contemporaneous first paragraph; not a revised time-series download.
        values=[int(n.replace(',','')) for n in re.findall(r'\b\d+(?:,\d{3})+\b',prefix)]
        assert values and values[0]==r['new']
        if r['change']:
            direction=1 if 'increase of' in prefix.split('from the previous')[0] else -1
            assert direction*values[1]==r['change'] and r['new']-r['change']==r['prior']
        else:assert 'unchanged' in prefix.lower() and r['new']==r['prior']
        # Prior explicitly printed for revised and unrevised comparisons when present.
        explicit= re.search(r"from the previous week's unrevised level of\s*([\d,]+)",prefix,re.I)
        revision= re.search(r"previous week's level was revised (?:up|down).*?from [\d,]+ to ([\d,]+)",prefix,re.I)
        if explicit or revision:assert int((explicit or revision)[1].replace(',',''))==r['prior']
        from zoneinfo import ZoneInfo
        daylocal=datetime.fromtimestamp(r['event'],ZoneInfo('America/New_York'));assert daylocal.strftime('%F %H:%M:%S')==day+' 08:30:00' and re.search(r'8\s*:\s*30\s*A\.?\s*M\.?',s,re.I) and r['t']==r['event']+60
        xx[day]=Q(r['change'],r['prior'])
    for q in spot['records']:
        assert q['state']=='verified';src=q['raw'].encode();assert sha(src)==q['sha256']
        if raw:assert src==(CACHE/(q['day']+'-'+q['symbol']+'.json')).read_bytes()
        candles=json.loads(src);u=q['t'];assert len(candles)==11 and [r[0] for r in candles]==list(range(u*1000,(u+660)*1000,60000))
        url=urlparse(q['url']);query=parse_qs(url.query)
        assert url.hostname=='api.binance.com' and query['symbol']==[q['symbol']+'USDT'] and int(query['startTime'][0])==u*1000 and int(query['endTime'][0])==(u+660)*1000-1
        for r in candles:assert r[6]-r[0]==59999 and Q(r[5])>0 and Q(r[7])>0
        rr=(Q(candles[-1][1])-Q(candles[0][1]))/Q(candles[0][1]);assert abs(float(rr)-float(q['change']))<1e-14
        yy[q['day'],q['symbol']]=rr
    y={k:(yy[k,'BTC']+yy[k,'ETH'])/2 for k in xx};tt=[k for k in xx if k.startswith('2024')]
    coeff=sum(xx[k]*y[k] for k in tt)/sum(xx[k]**2 for k in tt)
    assert len(tt)==registered['trained']==52 and abs(float(coeff)-float(registered['beta']))<1e-15
    first=set();all_events={}
    for q in registered['events']:
        key=q['day'];month=key[:7];assert q['monthly_first']==(month not in first);first.add(month)
        f=coeff*xx[key];assert abs(float(f)-float(q['prediction']))<1e-15
        assert q['side']==(f>0)-(f<0) and q['above_stress']==(abs(f)>Q(267,100000))
        assert abs(float(y[key])-float(q['y']))<1e-15;all_events[key]=q
    return all_events

def audit(raw):
    events=sources(raw);o=read(OUT);pack=read(MKT);terms=read(TERMS)['products']
    assert o['market_sha256']==sha(MKT.read_bytes()) and o['signals_sha256']==sha(SIGNALS.read_bytes()) and pack['meta']==sha(TERMS.read_bytes())
    offers=[q for q in events.values() if q['day'][:4]!='2024' and q['side'] and (q['monthly_first'] or q['above_stress'])]
    for venue,meta in terms.items():
        tape={'1m':defaultdict(dict),'5m':defaultdict(dict)}
        for page in pack['pages']:
            v=page['receipt']
            if v['venue']!=venue:continue
            s,k=v['symbol'],v['resolution'];url=urlparse(v['url']);args=parse_qs(url.query)
            assert url.hostname==('cdn-ind.testnet.deltaex.org' if venue=='demo' else 'api.india.delta.exchange') and url.path=='/v2/history/candles'
            lo,hi=map(int,(args['start'][0],args['end'][0]));requested={uu for offer in offers for t in [offer['t']] for uu in (range(t-7260,t-60,300) if k=='5m' else range(t,t+600,60) if s.startswith('MARK:') else range(t-60,t+601,60)) if lo<=uu<=hi}
            assert len(requested)==v['requested_count'];received={a[0]:a for a in page['rows']};assert set(received)<=requested and len(received)==v['returned_count']
            if raw:
                original=gzip.decompress((CACHE/'delta'/(sha(v['url'].encode())+'.gz')).read_bytes());assert sha(original)==v['sha256']
                rr=json.loads(original)['result'];assert len(rr)==v['raw_count'] and received=={z['time']:[z[x] for x in ('time','open','high','low','close')]+[z.get('volume')] for z in rr if z['time'] in requested}
            tape[k][s].update(received)
        for year,yr in o['years'].items():
            for name,g in yr['groups'].items():
                report=g['venues'][venue];calls=[q for q in offers if q['day'].startswith(year) and (q['monthly_first'] if name=='first_month' else q['above_stress'])]
                assert [(q['day'],q['side'],q['t']) for q in calls]==[(q['event'],q['side'],q['t']) for q in report['events']]
                tracked={}
                for e in report['events']:
                    t=e['t'];active={}
                    for s in COINS:
                        data=[tape['5m'][s].get(t-60-i*300) for i in range(1,25)];prev=tape['1m'][s].get(t-60);rows=[x for x in data if x]
                        val=sum(D(str(q[4]))*D(str(q[5]))*D(str(meta[s]['contract_value'])) for q in rows)
                        cov=e['coverage'][s];assert cov['five_rows']==len(rows)
                        if len(rows)==24:assert D(cov['turnover_usd'])==val
                        if len(rows)==24 and val and prev and prev[5] and meta[s]['state']=='live' and meta[s]['trading_status']=='operational':active[s]=(val,D(str(prev[4])))
                    for mode in ('standalone','accounts'):
                        for arm,out in e[mode].items():
                            scope,policy=arm.split('_');side={'candidate':e['side'],'long':1,'reverse':-e['side']}[policy]
                            state=tracked.setdefault(arm,[EQ,EQ,D(0),defaultdict(D),False])
                            if mode=='accounts' and state[4]:assert out['status']=='suspended';continue
                            cash,loss=(state[0],state[3][(t+19800)//86400]) if mode=='accounts' else (EQ,D(0))
                            ranking,rejected,chosen,lev,parts,decision=budget(active,meta,cash,loss,COINS if scope=='five' else COINS[:4])
                            assert decision==out['planner'] and ranking==out['ranked'] and rejected==set(out['rejected'])
                            if chosen:verify_path(t,side,chosen,lev,parts,meta,tape['1m'],cash,loss,out)
                            else:assert decision==out['status']
                            if mode=='accounts':
                                if out['status']=='unknown_exit':state[4]=True
                                if out['status']=='settled':
                                    state[0]+=D(str(out['net']));state[1]=max(state[:2]);state[2]=max(state[2],state[1]-state[0])
                                    for leg in out['legs'].values():state[3][(leg['exit_evidence_clock']+19800)//86400]+=max(D(0),-D(str(leg['net'])))
                for arm in report['standalone']:
                    for mode in ('standalone','accounts'):summary([e[mode][arm] for e in report['events']],report[mode][arm])
                    state=tracked.get(arm,[EQ,EQ,D(0),{},False])
                    match(None if state[4] else float(state[0]-EQ),report['accounts'][arm]['terminal_net'])
                    match(None if state[4] else float(state[2]),report['accounts'][arm]['terminal_drawdown'])
    return dict(releases=len(events),spot_receipts=2*len(events),delta_pages=len(pack['pages']),verified_market_groups=8)
if __name__=='__main__':print(audit('--raw' in sys.argv))
