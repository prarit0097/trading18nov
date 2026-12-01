import hashlib
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINNED_JS = '0df47dfba0dfa4a120f23e5a76ddf1a2d63d8cd8846e2fca904361264f7bd47f'
STATUS = 'Pending - original botvs_tools package and BTC/ETH deployment preset'
REASON = ('The July 2019 publisher source and an August 2019 mirror have the same executable and only a BSV/USD sizing '
          'dictionary. The official local runtime preserved NaN in all 2,915 BTC/ETH entry branches observed in six '
          'causal poll scenarios. The public publisher metadata provided no template binding, and no original helper '
          'archive or author BTC/ETH configuration was recovered. No closed BTC/ETH results were measured.')


def sha(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()


def load(name):
    return json.loads((HERE / name).read_text(encoding='utf-8-sig'))


def read_source(path):
    text = path.read_bytes().decode('utf-8')
    return re.search(r'``` javascript\r?\n([\s\S]+?)\r?\n```',text)[1]


def inspect_loader(path):
    html = path.read_text(encoding='utf-8')
    packets = re.findall(r'\.enqueue\(("(?:\\.|[^"\\])*")\)',html, re.S)
    message = ''.join(json.loads(p) for p in packets)
    nodes = json.JSONDecoder().raw_decode(message.lstrip())[0]

    def tree(value,depth=0):
        def get(idx):
            return tree(nodes[idx],depth+1) if isinstance(idx,int) and 0<=idx<len(nodes) and depth<10 else None
        if isinstance(value,dict):
            return {nodes[int(key[1:])]:get(idx) for key,idx in value.items() if key.startswith('_')}
        if isinstance(value,list):
            return [get(idx) for idx in value]
        return value

    return tree(nodes[0])['loaderData']


mirrors = []
for i in range(3):
    meta = load(f'repo-mirror-{i}.json')
    path = HERE / f'mirror-{i}.md'
    data = path.read_bytes()
    git = hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
    assert git == meta['matches'][0]['sha']
    assert hashlib.sha256(read_source(path).encode()).hexdigest() == PINNED_JS
    mirrors.append({'repo':meta['repo'], 'snapshot':meta['ref'], 'git_blob_sha1':git, 'document_sha256':sha(path),
                    'file_history':load(f'history-{i}.json'), 'public_blob':meta['matches'][0]['url']})
assert mirrors[1]['file_history']['sha']=='0b6c45ecbb5508b8d3da5438de541d77a8286937'
assert mirrors[1]['file_history']['date']=='2019-08-24T04:29:03Z'
assert mirrors[0]['document_sha256']==mirrors[2]['document_sha256']=='4ab6bfcaef5ef9bae7dba270d7237d94507e360e759b50505dcafc4fc81ae61a'
src = read_source(HERE/'mirror-1.md')
assert re.findall(r'Futures_OKCoin_[A-Z]+_USD',src) == ['Futures_OKCoin_BSV_USD']*5
assert sorted(set(re.findall(r'\$\.(\w+)\(',src))) == ['get_ChinaTimeString','get_exchange_id','perform_limited_order','set_params']

bindings = {}
for name,url in {'publisher.body':'https://www.fmz.com/strategy/157372',
                 'public-copy.body':'https://www.fmz.com/m/copy-strategy/157372',
                 'public-editor.body':'https://www.fmz.com/m/edit-strategy/157372'}.items():
    p = HERE / name
    data = inspect_loader(p)
    b = {'url':url,'sha256':sha(p),'loader_keys':list(data)}
    if name=='publisher.body':
        obj=data['routes/app/strategy.$id']['strategy']
        assert obj['source'].strip()==src.strip()
        assert obj['id']==157372 and obj['username']=='coin989' and obj['public']==1
        assert json.loads(obj['args'])==[] and obj['meta'] is None and obj['manual']=='', (obj['args'],obj['meta'],obj['manual'])
        b.update({'source_content_matches_fenced_archive_after_trimming_outer_whitespace':True,
                  'id':obj['id'],'username':obj['username'],'displayed_args':json.loads(obj['args']),'meta':obj['meta'],
                  'manual':obj['manual'],'strategy_field_names':sorted(obj)})
    else:
        assert list(data)==['root']
    bindings[name]=b

replay = load('host-receipt.json')
assert (HERE/'host-receipt.json').read_bytes() == (HERE/'host-repeat.json').read_bytes()
assert replay['missing']['failure']=={'name':'ReferenceError','message':'$ is not defined'}
assert replay['missing']['venueQueries']==0
counts = {}
for asset in ('BTC','ETH'):
    cases = replay[asset]
    assert len(cases)==3
    summary = {'poll_count':0,'long_trigger_count':0,'short_trigger_count':0}
    for label,case in cases.items():
        assert case['probe'] == [5,3,True,True,3]
        assert case['failure'] is None and case['context_position_count']==case['native_order_requests']==0
        for side in ('buy','sell'):
            assert case['sample'][side]['first']['rounded_size']==case['sample'][side]['last']['rounded_size']=='NaN'
        summary['poll_count']+=case['recordQueries']
        summary['long_trigger_count']+=case['counts']['buy']
        summary['short_trigger_count']+=case['counts']['sell']
    counts[asset]=summary
assert sum(a['poll_count'] for a in counts.values()) == 21514
assert sum(a['long_trigger_count']+a['short_trigger_count'] for a in counts.values()) == 2915

archive_file=HERE/'archive4855.json'
archived_searches=load(archive_file.name) if archive_file.exists() else None
result={
    'schema_version':1,'title':'FMZ Turtle Soup original dependency and numeric host verification','strategy_id':4855,
    'coverage':[[4855,STATUS,REASON]],'results':[],
    'metrics':{'win_rate':None,'gross_pnl':None,'net_pnl':None,'drawdown':None},
    'published_script_sha256':PINNED_JS,'archived_git_mirrors':mirrors,'public_loader_observations':bindings,
    'related_archive_searches':archived_searches,
    'published_contract_dictionary':'Futures_OKCoin_BSV_USD only. USD 10 divisor, 2 price decimals, tick 0.05, integer contract count, minimum 1.',
    'historical_diagnostic_window_utc':'2019-08-01 00:00:00 through 04:00:00',
    'historical_diagnostic_design':'Legacy OKEX BTC-USD-SWAP and ETH-USD-SWAP public Tardis data. Three independently sampled 3s poll clocks per product with offsets 0s, 1s and 2s. Each poll uses a quote received within the prior 3s and 51 contiguous one-minute bars formed strictly from trades already received. These phase runs overlap and counts represent branch evaluations.',
    'offline_current_numeric_runtime':{
        'url':'https://github.com/fmzquant/backtest_javascript/blob/fdf1a5fa55c800fcd3d796ab3c1c98e541d82345/backtest_javascript_wasm.js',
        'sha256':sha(HERE/'official-backtest.js'),
        'scope':'Official pure helpers TA.ATR, TA.Highest, TA.Lowest and _N extracted from that pinned local runtime. The original live 2019 FMZ host version was unavailable. No original trading template code is replaced in the attribution. A diagnostic intercept gives the correct venue pair key, records sizing, returns zero without any order call, and uses positive isolated Stocks=8. The startup control omits the template entirely.',
        'observations':counts,'native_replay_receipt_sha256':sha(HERE/'host-receipt.json'),'byte_identical_rerun':True,
        'market_inputs':load('market-inputs.json')},
    'recovery_requirement':'An original author package with the exact four trading template exports, including residual-fill, retry, cancel and direction dispatch, plus a BTC or ETH preset with the matching instrument sizing dictionary and venue contract or expiry, chart cadence, and a settlement model. The separate public quote and trade tapes cannot establish those settings.',
    'references':['https://www.fmz.com/strategy/157372','https://www.fmz.com/strategy/157635',
                  'https://www.fmz.com/user-guide/platform-basics/strategy-library/import-and-export-of-complete-strategies',
                  'https://www.fmz.com/lang/en/syntax-guide/fun/ta/ta.highest','https://www.fmz.com/lang/en/syntax-guide/fun/ta/ta.atr',
                  'https://docs.tardis.dev/historical-data-details/okex-swap'],
}
report=HERE/'fmz-native-round87-4855-pinned-host-diagnostic.json'
report.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(report.name,sha(report))
