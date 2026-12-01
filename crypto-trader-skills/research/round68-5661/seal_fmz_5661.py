from ast import parse,dump
from hashlib import sha256
from html import unescape
from pathlib import Path
import json,re

def file_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def load(path):
    return json.loads(Path(path).read_bytes())

filename='5661.md'
pinned_doc_sha='e307a45a73eb6d86b29c69c00161a9961068133405bb0dfacf40942184dc1559'
code_sha='d08a1886a3f7ef568d1e8a1ad575cb9bfcf8079e0846139602102fb1b484cb06'
assert file_hash(filename)==pinned_doc_sha
text=Path(filename).read_text(encoding='utf-8')
source=text.split('``` python\n',1)[1].split('\n```',1)[0]
source += '\n'
assert sha256(source.encode()).hexdigest()==code_sha

publisher='https://www.fmz.com/strategy/207155'
timestamps={'publisher-2020.html':'20200805195147','publisher-2020nov.html':'20201101020416','publisher-2021.html':'20210123114710'}
archive=[]
for file,ts in timestamps.items():
    page=Path(file).read_text(encoding='utf-8')
    code=unescape(re.search(r'<pre[^>]*>(.*?)</pre>',page,re.S)[1])
    assert sha256(code.encode()).hexdigest()==code_sha
    assert code==source and dump(parse(code))==dump(parse(source))
    assert '15f35e56ef95b1f550644.png' in page
    archive.append({'exact_python_match':True,'same_published_chart':True,'capture':ts,'page_url':'https://web.archive.org/web/'+ts+'id_/'+publisher,'page_sha256':file_hash(file)})

primary=load('kucoin-kline-probes.json')
secondary=load('kucoin-kline-extra-probes.json')
narrow=load('kucoin-kline-narrow-probes.json')
selected=frozenset({'XBTUSDM','XBTUSDTM'})
assert all(p['count']==0 and p['code']=='200000' and int(p['status'])==200 for p in primary+secondary if p['symbol'] in selected and p['bar_minutes']<=240)
assert all(p['count']==0 and p['code']=='200000' and p['http_status']==200 for p in narrow)
futures_native={}
for s in sorted(selected):
    futures_native[s]={}
    for g,n in [(480,22),(720,15),(1440,8)]:
        file=f'kucoin-{s}-{g}.json'
        data=load(file)['data']
        assert len(data)==n
        assert all((y[0]-x[0])==g*60*1000 for x,y in zip(data,data[1:]))
        url=next(q['url'] for q in primary+secondary if q['symbol']==s and q['bar_minutes']==g)
        futures_native[s][str(g)]={'url':url,'rows':n,'sha256':file_hash(file),'first_open_ms':data[0][0],'last_open_ms':data[-1][0]}
assert not load('kucoin-ETHUSDTM-1440.json')['data']
assert load('legacy-kitchen-cdx.json')==[]
provider=load('kucoin-tardis.json')
assert provider['availableSince']=='2024-01-25T00:00:00.000Z'
chart=load('chart-raster-receipt.json')
archive_stats=chart['window_comparisons_8h_utc']['summary']
assert len(chart['window_comparisons_8h_utc']['windows'])==20
assert archive_stats['XBTUSDM']['absolute_mean_error_high']<min(x['absolute_mean_error_high'] for s,x in archive_stats.items() if s!='XBTUSDM')
best = lambda trials:min(trials,key=lambda x:x['mean_abs_midwick_diff_usd'])
assert all(best(s)['bar_minutes']==5 for s in chart['minute_tape_candidates'].values())
apr13=next(x for x in chart['window_comparisons_8h_utc']['windows'] if x['window_start_utc']=='2020-04-13T00:00:00+00:00')
assert apr13['markets']['XBTUSDM']['low_error']>25

source_review=[
('Config','The source requires symbol, resolution, valve, leverage, size and sandbox from an external file. None of the three exact contemporaneous code captures publish these numeric values.'),
('Clock','The legacy T/V response is required. The driver acts only when its wall-clock second equals the final t. Modern public futures bars expose bucket opening times and the original archived hostname failed DNS in this environment. Moving the finalized close to its opening timestamp leaks future data.'),
('Order lifecycle','The source emits GTC limit orders at an integer candle close through its classic SDK and has no resting-order reconciliation. Short-close passes the signed negative position quantity. Close-long and a new sell can be emitted in the same iteration. Positive order-size validation and exact historical fill evidence from the intended venue matter before closed ledgers are computed.'),
]
receipt={
 'archive_strategy_id':5661,
 'publisher_strategy_id':207155,
 'source':{'document_sha256':pinned_doc_sha,'python_sha256':code_sha,'archive_version':'7853bb2bf262c4567ac238d3552d97f0e50cb801','publisher_page':publisher,'matching_contemporaneous_captures':archive,'review':{k:v for k,v in source_review}},
 'chart':{
    'source_url':'https://www.fmz.com/upload/asset/15f35e56ef95b1f550644.png','file_sha256':file_hash('chart.png'),'dimensions_px':[2848,1366],
    'reported_markers':'The image has multiple colored signal spans and perPrf labels but publishes no contract/venue, exposure, fee/funding adjustment, or venue order IDs. Markers were not promoted into verified closes.',
    'early_outlier':apr13,
    'best_fits_of_the_fine_candidate_tapes':{v:best(c) for v,c in chart['minute_tape_candidates'].items()},
    'eight_hour_comparison':archive_stats,
    'number_of_complete_windows':20,
    'interpretation':'The inverse KuCoin candidate is closest on tested extrema. Its disagreement at some levels and public archive granularity prevent precise venue attribution. Five minutes is only the best fit among the tested tape models.'
 },
 'public_market_evidence':{
     'native_futures_bars':futures_native,
     'narrow_intraday_checks':narrow,
     'wide_intraday_checks':primary+secondary,
     'kucoin_spot_minute_rows':sum(x['rows'] for x in chart['kucoin_spot_archive']),
     'kucoin_spot_manifest':chart['kucoin_spot_archive'],
     'binance_archives':chart['archive'],
     'tardis_native_futures_coverage_start':provider['availableSince'],
     'missing_legacy_public_tape':'Direct legacy kline hostname did not resolve. Wayback CDX wildcard returned no matching legacy kline responses.',
 },
 'prior_driver_control':'Independent Round 18 controls already reproduce exact same-tick duplicate sell intent, negative-size serialization and published configuration dependency.',
 'remaining_dependency':'Require the author’s contemporaneous config and execution venue, original legacy kline response at account query time, and a signed order/fill ledger or exact historical book/tape with queue and fee inputs. Recovered coarse bars and spot/futures proxy tapes establish source and price provenance only.',
 'references':[
     publisher,
     'https://www.fmz.com/upload/asset/15f35e56ef95b1f550644.png',
     'https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-klines',
     'https://www.kucoin.com/docs-new/rest/spot-trading/market-data/get-klines',
     'https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-trade-history',
     'https://api.tardis.dev/v1/exchanges/kucoin-futures',
     'https://github.com/binance/binance-public-data',
 ],
 'artifacts_sha256':{f:file_hash(f) for f in ['compare_chart.py','get_kucoin_spot.py','kucoin-spot-manifest.json','chart-raster-receipt.json','kucoin-kline-probes.json','kucoin-kline-extra-probes.json','kucoin-kline-narrow-probes.json','kucoin-tardis.json','legacy-kitchen-cdx.json']},
 'metrics':{'closed_trades':None,'win_rate':None,'gross_pnl':None,'after_fees_pnl':None,'drawdown':None},
 'coverage':[[5661,'Pending · original KuMEX settings, event clock and limit fills','The exact pinned driver and published chart were present in three contemporary captures. Inspected native KuCoin 8h/12h/1d BTC futures, native KuCoin spot and Binance minute data for the pictured week. Inverse KuCoin fits coarse chart extremes best, but differs materially at some prices. Original settings, exact intraday legacy timestamps and independent order/fill evidence remain unavailable.']],
 'results':[],
}
path=Path('fmz-round68-5661-kumex-source-tape-evidence.json')
path.write_bytes((json.dumps(receipt,ensure_ascii=False,indent=2)+'\n').encode())
print(json.dumps({'file':str(path.absolute()),'sha256':file_hash(path),'coverage':len(receipt['coverage']),'results':len(receipt['results'])}))
