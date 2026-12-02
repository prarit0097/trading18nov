from decimal import Decimal as D
from hashlib import sha256
from pathlib import Path
import json
import sys

root=Path(__file__).parent
original=Path(sys.argv[1])
prior=Path(sys.argv[2])
def load(p):
    return json.loads(p.read_bytes(),parse_float=D)
def body(name):
    return load(root/name)
def sha(path):
    return sha256(path.read_bytes()).hexdigest()

recent=body('current-primary-probes.json')
align=body('frontend-and-alignment-receipts.json')
one=body('arrival-time-controls.json')['classic-1m-control']
warm=body('classic-35bar-warmup-receipt.json')
earlier=load(prior/'later-xbt-alias-5m.json')
doc=original.read_bytes()
assert sha(original)=='e307a45a73eb6d86b29c69c00161a9961068133405bb0dfacf40942184dc1559'
assert b"if time_to != data['t'][-1]:" in doc and b"int(data['c'][-1])" in doc
assert sha(prior/'later-xbt-alias-5m.json')=='623d193fb644add716c5f58c0c826fbed341318480b676f7b68993f974fd3ea5'
def classic(rows):
    return [[r[0],*map(D,r[1:5]),D(r[5])] for r in rows]
def fmz(rows):
    return [[r[0],*[D(v)/10 for v in r[1:5]],D(r[5])] for r in rows]
old_fmz=fmz(earlier['data'])
new_fmz=fmz(align['FMZ-longer-to']['response']['data'])
ku=classic(recent['classic-trade-bars']['response']['data'])
small=classic(one['response']['data'])
uta=sorted([[r[0]*1000,*map(D,r[1:6])] for r in recent['pro-uta-trade-bars']['response']['data']['list']])
assert len(ku)==len(old_fmz)==len(uta)==4
assert old_fmz[:3]==ku[:3] and new_fmz[:4]==ku
assert all(a[:-1]==b[:-1] and a[-1]*2==b[-1] for a,b in zip(ku,uta))
assert old_fmz[-1]==small[0] and old_fmz[-1][-2]!=ku[-1][-2]
assert warm['prior_contiguous_count']==35 and warm['rows']==36
warm_rows=classic(body('classic-35bar-warmup.body')['data'])
assert warm_rows[-4:]==ku
proof={
 'round':139,'id':5661,
 'coverage':[[5661,'Pending · FMZ terminal bar carries later KuCoin data',
  'KuCoin returned 35 contiguous prior XBTUSDM five-minute bars. The FMZ query ending at 02:15:00 labels its terminal row 02:15:00 while matching the full following one-minute candle. Extending the end restores the full five-minute candle. This confirms retrospective data equivalence for four complete bars, while the beginning-of-second Kitchen observation, authored settings and matched order lifecycle remain unverified.']],
 'results':[],
 'source':'https://www.fmz.com/strategy/207155','pinned_source_sha256':sha(original),
 'authored_requirements':{'prod':'https://kitchen.kumex.com/kumex-kline/history','response':'Direct Kitchen s=ok, t/c/h/l arrays',
  'poll_gate':'Requires time_to == data[t][-1] exactly in seconds; only then uses integer latest close and preceding 30 highs/lows.',
  'configuration':'The published source reads omitted external config.json, with symbol, resolution, valve, leverage and size.'},
 'primary_docs':{'kucoin_classic':'https://www.kucoin.com/docs-new/rest/futures-trading/market-data/get-klines',
  'kucoin_uta_v2':'https://www.kucoin.com/docs-new/v2/rest/ua/get-klines',
  'kucoin_modern_ws_candle_fields':'https://www.kucoin.com/docs-new/3470356w0',
  'fmz_history':'https://www.fmz.com/user-guide/backtesting-system/backtest-modes-and-order-matching'},
 'recovery_comparison':{'instrument':'XBTUSDM','fmz_alias':'XBT_USD.swap','interval_minutes':5,
  'requested_terminal_second_utc':'2026-12-01T02:15:00Z','requested_terminal_second':1796091300,
  'prior_fmz_to_bar_open':old_fmz[-1],'issuer_following_one_minute_bar':small[0],
  'issuer_full_five_minute_bar':ku[-1],'fmz_extended_to_next_bar':new_fmz[3],
  'source_integer_close_from_fmz_short_request':int(old_fmz[-1][-2]),'source_integer_close_from_full_issuer_bar':int(ku[-1][-2]),
  'complete_prior_match_count_before_extension':3,
  'extended_complete_classic_match_count':4,
  'uta_classic_ohlc_match_count':4,'observed_uta_to_classic_volume_ratio':2,
  'interpretation':'The timestamp is a bucket start. The first query labels a bucket at the authored comparison second while obtaining the next completed one-minute aggregation. That retrospective match cannot set what was published during the first second.'},
 'receipts':{
   'prior_fmz_original':{'url':'https://q.fmz.com/data/history?detail=true&round=true&feeder=local&event=feed&eid=Futures_KuCoin&depth=3&trades=0&custom=0&period=300000&symbol=XBT_USD.swap&from=1796090400&to=1796091300','sha256':sha(prior/'later-xbt-alias-5m.json')},
   'fmz_extended':align['FMZ-longer-to'],
   'issuer_classic_5m':recent['classic-trade-bars'],
   'issuer_uta_v2_5m':recent['pro-uta-trade-bars'],
   'issuer_classic_1m':one,'issuer_classic_source_sized_lookback':warm,
 },
 'coverage_boundary':'No legacy endpoint requests, no substituted feed, no account access, no orders or profitability results. The current public browser trade route and bounded entry chunks did not identify an exact Kitchen replacement.',
 'script_sha256':sha(Path(__file__)),
}
out=root/'round139-5661-point-in-time-candle-boundary.json'
out.write_text(json.dumps(proof,indent=2,ensure_ascii=True,default=str)+'\n',encoding='utf8')
print(out,sha(out))
