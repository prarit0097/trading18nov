import csv
import hashlib
import io
import json
import re
import zipfile
from datetime import datetime, timezone
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARCHIVED = 'https://github.com/fmzquant/strategies/blob/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E8%B6%8B%E5%8A%BF%E9%A9%AC%E4%B8%81%E7%BD%91%E6%A0%BCver100%E7%AD%96%E7%95%A5%E4%BB%85%E4%BE%9B%E5%AD%A6%E4%B9%A0%E5%8F%82%E8%80%83.md'
MIRROR = 'https://api.github.com/repos/hyxxsfwy/FMZ-Strategies/git/blobs/e2a9a1c0ee68d7af3b52ea8083443c6599f263e7'
REASON = ('A separately archived February revision of FMZ publication 345080 completes offline BTC and ETH cycles using '
          'native FMZ market order methods. The catalogued July version instead references an undefined lowercase uuid before '
          'its first Binance order. Its exact deployment helper, original configuration and settled account evidence remain unavailable.')
STATUS = 'Pending - July first-order helper missing, older publisher revision verified'
REPORT = HERE / 'fmz-native-round86-5462-revision-attribution.json'


def sha(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()


def load(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'))


def parse_document(name):
    raw = (HERE / name).read_bytes()
    document = raw.decode('utf-8')
    source = re.search(r'^``` javascript\r?\n([\s\S]+?)^```', document, re.M)[1]
    defaults = dict(re.findall(r'^\|(\w+)\|(true|false|-?\d+(?:\.\d+)?)\|', document, re.M | re.ASCII))
    assert 'https://www.fmz.com/strategy/345080' in document and len(defaults) == 24
    return source, defaults


early, feb_params = parse_document('early.md')
late, july_params = parse_document('late.md')
assert feb_params == july_params
archive = {
    'February': {'document_sha256': sha(HERE/'early.md'), 'source_sha256': hashlib.sha256(early.encode()).hexdigest(),
                 'git_blob': hashlib.sha1(f'blob {len(early_md := (HERE/"early.md").read_bytes())}\0'.encode()+early_md).hexdigest(),
                 'updated_label':'2022-02-26 23:17:12', 'mirror_commit':'05ebc4f0458d061de047782e37c8504c366b702a',
                 'mirror_commit_date_utc':'2022-03-09T08:09:19Z', 'mirror_blob_api':MIRROR},
    'July': {'document_sha256': sha(HERE/'late.md'), 'source_sha256': hashlib.sha256(late.encode()).hexdigest(),
             'updated_label':'2022-07-17 11:40:13', 'github':ARCHIVED},
}
assert archive['February']['git_blob'] == 'e2a9a1c0ee68d7af3b52ea8083443c6599f263e7'
assert archive['July']['document_sha256'] == '39c29783036482360dccb096040c988c976e4c92ee83bc63d0a0bd413256fdda'
assert 'exchanges[ir].Buy(-1, acc[ir])' in early and 'exchanges[ir].Sell(-1, position1[0].Amount)' in early
assert not re.search(r'\buuid\b', early)
assert late.count('uuid(16)') == 4 and not re.search(r'function\s+uuid\b|\b(?:var|const|let)\s+uuid\b', late)
assert 'Buy(_currencys, acc[ir])' in late and 'brokerId' in late


def utc(microseconds):
    return datetime.fromtimestamp(microseconds / 1_000_000, timezone.utc).isoformat(timespec='microseconds')


inputs = load('inputs.json')
funding_checks = {}
for symbol in ('BTCUSDT','ETHUSDT'):
    file = f'{symbol}-funding-api.json'
    rows = {(str(r['fundingTime']),D(r['fundingRate'])) for r in load(file)}
    values = {(r['calc_time'],D(r['last_funding_rate'])) for r in inputs['funding'][symbol]['rows']}
    assert rows == values and len(rows) == 4 and not any(r['markPrice'] for r in load(file))
    funding_checks[symbol] = {'official_perpetual_history_sha256':sha(HERE/file), 'matching_public_time_and_rates':len(rows),
                              'official_2022_settlement_mark_fields':'empty'}


def verified_run(name, prior=None):
    row = load(name)
    assert row['executable_sha256'] == archive['February']['source_sha256']
    assert row['markdown_sha256'] == archive['February']['document_sha256']
    assert row['exitReason'] == 'source-defined full flat' and row['position'] == 0 and not row['unrealized']
    assert not row['hostError'] and not row['errors'] and not row['candleReads']
    assert all(call[2]=='GET' for call in row['io'])
    o = row['orders']
    assert o[0]['intent_us'] == row['start_us'] + (0 if prior else 1_200_000)
    assert o[-1]['direction']=='closebuy' and o[-1]['position_after']==0
    w = name.removesuffix('.json')+'-witness.json'
    witness = load(w)
    assert witness['signed_prior_trade_coverage'] == witness['l5_within_one_second'] == len(o)
    fees = sum(D(str(f['price'])) * D(str(f['quantity'])) for f in o) * D('0.0004')
    gross = sum(D(str(f['price'])) * D(str(f['quantity'])) * (1 if f['direction']=='closebuy' else -1) for f in o)
    funding = sum((D(str(f['mark'][4])) * D(str(f['quantity'])) * -D(str(f['rate'])) for f in row['funding']),D(0))
    net = gross - fees + funding
    assert abs(net-D(str(row['net']))) < D('0.0000000001')
    assert abs(fees-D(str(row['fees']))) < D('0.0000000001')
    assert len([f for f in o if f['direction']=='closebuy']) == 1
    p = o[-1]
    assert D(str(p['position_upnl_before'])) > D('0.01') * D(str(p['previous_print'][3])) * D(str(p['quantity']))
    assert D(str(p['position_upnl_before'])) < D('0.92') * D(str(p['wave_max_upnl']))
    return {'symbol':row['symbol'], 'host_profile':row.get('profile','cache'), 'source_call_count':len(o),
            'closed_cycles':1, 'wins':int(net>0), 'gross_usdt':str(gross.normalize()), 'taker_fees_usdt':str(fees.normalize()),
            'funding_credit_usdt':str(funding.normalize()), 'net_usdt':str(net.normalize()),
            'closed_equity_drawdown_usdt':'0', 'marked_drawdown_usdt':format(row['marked_drawdown'],'.12f'),
            'max_initial_margin_usdt':row['max_initial_margin'], 'min_available_margin_usdt':row['min_available_margin'],
            'start_utc':utc(row['start_us']), 'flat_utc':utc(row['last_us']), 'zero_position':True,
            'receipt':name, 'receipt_sha256':sha(HERE/name), 'witness':w, 'witness_sha256':sha(HERE/w)}


baseline = load('early-eth.json')
repeat = load('early-eth-repeat.json')
assert repeat.pop('profile') == 'cache' and repeat == baseline
cases = [verified_run('early-eth.json', prior=True), verified_run('early-eth-remote.json'),
         verified_run('early-btc-remote.json')]
btc_time = load('early-btc.json')
assert 'Script execution timed out' in btc_time['hostError'] and btc_time['position'] > 0
for t in load('early-btc-remote.json')['funding']:
    p = HERE/'BTCUSDT-1m-2022-08-01.zip'
    assert sha(p) == (HERE/(p.name+'.CHECKSUM')).read_text().split()[0]
    with zipfile.ZipFile(p) as pack:
        rows = list(csv.reader(io.TextIOWrapper(pack.open(pack.namelist()[0]))))
    minute_start = int(t['time_us'] // 60_000_000) * 60_000
    previous = next(row for row in rows if row[0] == str(minute_start - 60_000))
    at = next(row for row in rows if row[0] == str(minute_start))
    chosen_mark = D(str(t['mark'][4]))
    assert D(previous[3]) <= chosen_mark <= D(previous[2])
    funding_checks['BTCUSDT'].update({'preceding_minute':previous,'next_minute':at,
                                     'causal_mark_used_usdt':str(chosen_mark),'official_1m_mark_zip_sha256':sha(p)})

result = {
    'schema_version':1, 'strategy_id':5462, 'status': STATUS, 'reason': REASON,
    'source_attribution':archive, 'source_permalink':'https://www.fmz.com/strategy/345080',
    'coverage':[{'id':5462,'status':STATUS,'reason':REASON}], 'results':[],
    'predeclared_scope': (HERE/'scope.txt').read_text(encoding='utf-8').strip(),
    'shared_defaults':{key:json.loads(value) for key,value in feb_params.items()},
    'prior_revision_diagnostics':cases,
    'out_of_score_reason':'The February version uses different order functions and was archived under a different display author. Both documents link publisher strategy 345080. No February statistics are attributed to the July catalogued source.',
    'timing':'Cache profile advances source 60 ms plus 100 ms minimum order latency. Delayed profile additionally advances 200 ms GetAccount, 200 ms per GetPosition and 100 ms GetTicker. These timings are explicit sensitivity assumptions, never measured original host settings.',
    'input_feeds':inputs, 'funding_validation':funding_checks,
    'computed_funding_limit':'The direct USD-M history matches official Binance archive rate and assessment timestamp. The 2022 response lacks settlement mark. The modeled BTC funding uses the last causal recorded mark, available before the public assessment timestamp, and is independently bounded by the official prior minute bar.',
    'btc_cache_incomplete':{'host_error':'Ran out of isolated VM computation time before archive scope completed. No outcome or residual valuation used as a closed trade.',
                            'last_utc':utc(btc_time['last_us']),'open_units':btc_time['position'], 'receipt_sha256':sha(HERE/'early-btc.json')},
    'repeat':{'identical_derived_fields_after_profile_metadata':True,'repeat_receipt_sha256':sha(HERE/'early-eth-repeat.json')},
    'references':['https://gitee.com/zhx0817/FMZ-strategies/blob/master/README.md',
                  'https://www.fmz.com/bbs-topic/5447',
                  'https://www.fmz.com/syntax-guide/fun/trade/exchange.buy',
                  'https://www.fmz.com/syntax-guide/fun/futures/exchange.setdirection',
                  'https://www.binance.com/en/support/announcement/detail/360037673592',
                  'https://www.binance.com/en/support/announcement/detail/bdecf435a8be4d98a5f66c07ee51150b',
                  'https://docs.tardis.dev/historical-data-details/binance-futures'],
}
REPORT.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(REPORT.name,sha(REPORT))
