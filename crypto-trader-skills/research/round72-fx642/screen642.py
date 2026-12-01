from datetime import datetime,timezone
from pathlib import Path
from zipfile import ZipFile
from hashlib import file_digest
import csv,gzip,io,json
import numpy as np

root=Path(__file__).resolve().parent
shared=root.parent.parent
r65=shared/'round65'/'642'
r69=shared/'round69'/'weekly635'
read=lambda path:json.loads(path.read_bytes())
utc=timezone.utc
ms=lambda y,m,d,h=0:int(datetime(y,m,d,h,tzinfo=utc).timestamp()*1000)
iso=lambda t:datetime.fromtimestamp(int(t)/1000,utc).isoformat()
def digest(path):
    with path.open('rb') as f:return file_digest(f,'sha256').hexdigest()
def tardis(name):
    path=r65/name
    rows=[]
    with gzip.open(path,'rt',newline='') as f:
        for r in csv.DictReader(f):
            visible=max(int(r['timestamp']),int(r['local_timestamp']))
            rows.append((visible//1000,float(r['price'])))
    rows=np.array(sorted(rows,key=lambda x:x[0]))
    return rows,{'file':name,'sha256':digest(path),'rows':len(rows),'first':iso(rows[0,0]),'last':iso(rows[-1,0])}
def okx(files,product):
    rows=[]
    manifest=[]
    for path in files:
        with ZipFile(path) as z:
            assert z.testzip() is None
            with z.open(z.namelist()[0]) as f:
                batch=[(int(r['created_time']),int(r['trade_id']),float(r['price']))
                  for r in csv.DictReader(io.TextIOWrapper(f)) if r['instrument_name']==product]
        batch.sort()
        assert len(batch)>0
        assert batch[-1][0]>batch[0][0]
        rows.extend(batch)
        manifest.append({'file':path.name,'sha256':digest(path),'rows':len(batch),
          'first':iso(batch[0][0]),'last':iso(batch[-1][0]),'product':product})
    assert all(b[0]>=a[0] for a,b in zip(rows,rows[1:]))
    assert len(set(r[1] for r in rows))==len(rows)
    return np.array([(t,p) for t,_,p in rows]),manifest
def fx(file):
    values=read(root/file)
    assert all(b[1]>=a[1] for a,b in zip(values,values[1:]))
    assert len({row[0] for row in values})==len(values)
    return np.array([(t,p) for _,t,_,p in values]),{'file':file,'sha256':digest(root/file),'rows':len(values),
       'first_observed_utc':iso(values[0][1]),'end_observed_utc':iso(values[-1][1]),
       'signed_rows':sum(x[2]!=0 for x in values),'min':min(x[3] for x in values),'max':max(x[3] for x in values)}

f11,m11=fx('bitfinex-tUSTUSD-20190801.json')
f25,m25=fx('bitfinex-2025-chrono.json')
cmc={}
for f in ('cmc-ohlcv-legacy.json','cmc-ohlcv-modern.json'):
    for item in read(root/f)['data']['quotes']:
        k=datetime.fromisoformat(item['timeOpen'].replace('Z','+00:00'))
        y=int(k.timestamp()*1000)
        cmc[y]={x:item['quote'][x] for x in ('open','high','low','close')}
        cmc[y]['timeHigh']=item['timeHigh']
        cmc[y]['timeLow']=item['timeLow']
        cmc[y]['timeOpen']=item['timeOpen']
        cmc[y]['timeClose']=item['timeClose']
archives=[m11,m25]
phases=[]
for base_asset in ('BTC','ETH'):
    a,pr_a=tardis(base_asset+'-USDT-trades.gz')
    b,pr_b=tardis(base_asset+'-USD-190802-trades.gz')
    starts=ms(2019,8,1)
    archives.extend((pr_a,pr_b))
    phases.append((base_asset+' 2019-08-01',a,b,f11,starts,starts+86_400_000,True))
a,px_a=okx([root/'eth-usdt-2025-03-10.zip',root/'eth-usdt-2025-03-11.zip'],'ETH-USDT')
b,px_b=okx([r69/'trade10.zip',r69/'trade11.zip'],'ETH-USD-250314')
archives.extend([*px_a,*px_b])
phases.append(('ETH 2025-03-10/11',a,b,f25,ms(2025,3,10),ms(2025,3,11,16),False))

def asof(series,polls,lag):
    seen=series[:,0]+lag
    ix=np.searchsorted(seen,polls,side='right')-1
    values=np.asarray(series[ix,1])
    ages=polls-seen[ix]
    return ix>=0,values,ages,seen[ix]
def summarize(name,A,B,F,st,en,tardis_mode):
    polls=np.arange(st,en,3000,dtype='int64')
    # Work uses a fresh price per iteration and the model assumes the initial account is ready.
    aok,S,sa,stampsA=asof(A,polls,0 if tardis_mode else 50)
    bok,T,ta,stampsB=asof(B,polls,0 if tardis_mode else 50)
    fok,R,ra,stampsFX=asof(F,polls,50)
    both=aok&bok&(S>0)&(T>0)
    source_ready=both&fok
    near=source_ready&(sa<=30_000)&(ta<=30_000)&(ra<=120_000)
    tight_market=both&(sa<=30_000)&(ta<=30_000)
    basis=T/(S*R)-1
    left=T/(S*1.015)
    right=T/(S*0.985)
    low=np.array([cmc[int(p//86_400_000*86_400_000)]['low'] for p in polls])
    high=np.array([cmc[int(p//86_400_000*86_400_000)]['high'] for p in polls])
    mustShort=left>high
    mustLong=right<low
    canShort=left>low # short futures
    canLong=right<high # long futures
    low_close=T/(S*1.001)
    high_close=T/(S*.999)
    robust_exit=(low_close<=low)&(high_close>=high)
    hypothetical_exit=np.abs(basis)<=.001
    def observed(k):
        return {'time_utc':iso(polls[k]),'spot_last':float(S[k]),'futures_last':float(T[k]),
           'ages_ms_spot_future_fx':[float(sa[k]),float(ta[k]),float(ra[k])],
           'prices_seen_at_utc':[iso(s[k]) for s in (stampsA,stampsB,stampsFX)],
           'bitfinex_fx':float(R[k]),'source_signed_basis_with_bitfinex':float(basis[k]),
           'premium_requires_actual_fx_strictly_below':float(left[k]),
           'discount_requires_actual_fx_strictly_above':float(right[k]),
           'close_fx_interval_inclusive':[float(low_close[k]),float(high_close[k])],
           'historical_provider_day_extrema':[float(low[k]),float(high[k])]}
    lanes={}
    for tag,v in [('causal_no_age_cap',source_ready),('fresh_sensitivity',near)]:
        inds=np.flatnonzero(v)
        assert len(inds)>0
        shorts=np.flatnonzero(v&(basis>.015))
        longs=np.flatnonzero(v&(basis<(-.015)))
        entries=np.sort(np.r_[shorts,longs])
        ex=np.flatnonzero(v&hypothetical_exit)
        f=observed(inds[basis[inds].argmax()])
        d=observed(inds[basis[inds].argmin()])
        sizes=[int(z) for z in (len(inds),len(shorts),len(longs),len(ex))]
        slot={'usable_polls':sizes[0],'futures_short_opportunities':sizes[1],'futures_long_opportunities':sizes[2],'hypothetical_convergence_polls':sizes[3],
            'widest_premium':f,'widest_discount':d,'first_futures_long_if_any':observed(longs[0]) if len(longs) else None,
            'first_futures_short_if_any':observed(shorts[0]) if len(shorts) else None,
            'conversion_outside_provider_later_extrema':int((v&((R<low)|(R>high))).sum())}
        eligible_closes=ex[ex>entries[0]] if len(entries) else []
        if len(eligible_closes):slot['first_convergence_after_first_opportunity']=observed(eligible_closes[0])
        lanes[tag]=slot
    robust_longs=np.flatnonzero(tight_market&mustLong)
    robust_shorts=np.flatnonzero(tight_market&mustShort)
    robust_closes=np.flatnonzero(tight_market&robust_exit)
    broad_entries=source_ready&(np.abs(basis)>.015)
    entry_age_diagnostics={
        'all_bitfinex_proxy_signal_polls':int(broad_entries.sum()),
        'futures_last_older_than_30s':int((broad_entries&(ta>30_000)).sum()),
        'spot_last_older_than_30s':int((broad_entries&(sa>30_000)).sum()),
        'bitfinex_last_older_than_120s':int((broad_entries&(ra>120_000)).sum()),
        'futures_last_age_min_seconds':float(ta[broad_entries].min()/1000) if broad_entries.any() else None,
        'futures_last_age_max_seconds':float(ta[broad_entries].max()/1000) if broad_entries.any() else None,
    }
    analysis={
        'date':name,'actual_raw_poll_count':len(polls),'bitfinex_proxy_screen':lanes,
        'bitfinex_signal_poll_age_diagnostics':entry_age_diagnostics,
        'coinmarketcap_daily_extrema_as_ex_post_sensitivity_only':{
          'market_ages_le_30s_polls':int(tight_market.sum()),
          'possible_long_within_fx_day_range':int((tight_market&canLong).sum()),
          'possible_short_within_fx_day_range':int((tight_market&canShort).sum()),
          'robust_long_across_fx_day_range':len(robust_longs),'robust_short_across_fx_day_range':len(robust_shorts),
          'robust_convergence_across_fx_day_range':len(robust_closes),
          'first_robust_discount':observed(robust_longs[0]) if len(robust_longs) else None,
          'first_robust_premium':observed(robust_shorts[0]) if len(robust_shorts) else None,
          'first_robust_close':observed(robust_closes[0]) if len(robust_closes) else None,
        }
    }
    print(name,{a:(q['futures_long_opportunities'],q['futures_short_opportunities'],q['hypothetical_convergence_polls'])
       for a,q in lanes.items()},analysis['coinmarketcap_daily_extrema_as_ex_post_sensitivity_only'],flush=True)
    return analysis

report={'old_fx':m11,'modern_fx':m25,'calc':'The authored source uses spot last times fx, futures last, 1.5% divergence and 0.1% convergence. Alternative direct receipt records are visible only after native timestamps plus a stated 50 ms. Legacy venue rows use actual capture latency. Market freshness 30 s and FX 120 s are sensitivity ceilings.',
       'source_fx_boundary':'CoinMarketCap later OHLC daily extrema are sensitivity constraints only. No alternative Bitfinex rate or current chart payload was passed to a live or scored source replay.',
       'archives':archives,'cmc_exact_reported_high_low_events_retrospective':cmc,
       'analysis':[summarize(*x) for x in phases]}
(root/'fx-gate-screen642.json').write_bytes((json.dumps(report,indent=2)+'\n').encode())
