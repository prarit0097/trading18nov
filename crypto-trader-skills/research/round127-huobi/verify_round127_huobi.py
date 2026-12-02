from argparse import ArgumentParser
from datetime import datetime
from hashlib import sha256
from html import unescape
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import ast
import json
import re
import sqlite3
import tempfile

source_root = Path(__file__).resolve().parent
receipts = json.loads((source_root / 'round127-huobi-source-receipts.json').read_bytes())
parser = ArgumentParser()
parser.add_argument('--fetch', action='store_true', help='Fetch any missing public input body. Dynamic captures can change.')
if parser.parse_args().fetch:
    for key, receipt in receipts.items():
        path = source_root / (key + '.body')
        if path.exists():
            continue
        req = Request(receipt['url'], headers={'User-Agent':'Historical strategy source research'})
        try:
            response = urlopen(req, timeout=15)
        except HTTPError as exc:
            response = exc
        with response:
            raw = response.read(5_000_000)
            assert response.status == receipt['status'] and sha256(raw).hexdigest() == receipt['sha256'], key
            path.write_bytes(raw)

def read(key, expect=200):
    receipt = receipts[key]
    assert receipt['status'] == expect, key
    raw = (source_root / (key + '.body')).read_bytes()
    assert sha256(raw).hexdigest() == receipt['sha256'], key
    assert len(raw) == receipt['bytes'], key
    return raw.decode('utf-8')

def fenced(key, language):
    return re.search(r'\x60{3} *' + language + r'\r?\n(.*?)\r?\n\x60{3}', read(key), re.S)[1]

expected_first_editions = {
    'git-history-4807': ('5ac7b446ef37b75852fe99200919ab213bab0cee','2018-12-08T04:40:55Z'),
    'git-history-5141': ('276639d2f093ece1c8d933c9368b87985cbf2fdb','2020-01-02T09:51:10Z'),
    'git-boll-history': ('758dab0c914f007dcb1f0b44ed7724a9a4b4ec6f','2019-07-09T04:09:54Z'),
}
for key, expected in expected_first_editions.items():
    first = json.loads(read(key))[-1]
    assert (first['sha'],first['commit']['committer']['date']) == expected, key
assert any(row['sha'] == '243db7e816558a875b22361fd12a3eeb29f64d54' and
           row['commit']['committer']['date'] == '2020-06-04T08:20:35Z'
           for row in json.loads(read('git-boll-history')))

old4807 = fenced('git-4807-old','javascript')
pin4807 = fenced('git-pinned-4807','javascript')
assert old4807 == pin4807 == fenced('git-4807-latest-mirror','javascript')
assert sha256(pin4807.encode()).hexdigest() == '49011090fefe430b2c37c522b7637b4af8849c1d482a6e6f864a5342f8607434'
def arguments(key):
    return [tuple(line.split('|')[1:-1]) for line in read(key).splitlines() if re.match(r'^\|[a-z]+\|',line)]
assert arguments('git-4807-old') == arguments('git-pinned-4807')
assert len(arguments('git-4807-old')) == 6
active = re.sub(r'/\*.*?\*/|//[^\r\n]*', '', pin4807, flags=re.S)
orders = re.findall(r'exchanges\[(\d)\]\.(?:Go\("(Buy|Sell)"|((?:Buy|Sell))\()', active)
assert [(int(index), threaded or direct) for index, threaded, direct in orders] == [(0,'Sell'),(1,'Buy'),(0,'Buy'),(1,'Sell')]
assert not re.search(r'\b(?:hbid|okid)\.wait\(|\.GetOrder\(|\.CancelOrder\(', active)
assert re.search(r'\bif\s*\(ii\)',active) and '++ii' in active

old5141 = fenced('git-5141-old','python')
pin5141 = fenced('git-pinned-5141','python')
assert old5141 == pin5141 == fenced('gitee-mirror-5141','python')
assert read('gitee-mirror-5141') == read('git-5141-old')
assert sha256(read('git-pinned-5141').encode()).hexdigest() == '7ad9ece11b07d423ba777d502ed1f5a029e4282a498784b33fe3b67b2ac7911b'
assert 'from api import *' in pin5141 and 'from Huobiapi import *' in pin5141
tree5141 = json.loads(read('git-5141-old-tree'))
assert not tree5141['truncated'] and len(tree5141['tree']) == 329
assert not {'api.py','huobiapi.py'} & {row['path'].lower().rsplit('/',1)[-1] for row in tree5141['tree']}
author_path = '/user/1530bf1b64a9dcb0ce2ccd49a4ec23f0'
for name in ('fmz-5141','fmz-boll','fmz-market-maker'):
    assert re.search(r'href="[^"]*'+author_path+r'"', read(name)),name
assert '3piggy' in read('fmz-author-5141')
boll_args = {}
for name in ('git-boll-2019','git-boll-2020'):
    raw = fenced(name,'python')
    buys = re.findall(r'exchange\.Buy\(-1,(account\.Balance.*?)\)', raw)
    sells = re.findall(r'exchange\.Sell\(-1,(account\.Stocks.*?)\)', raw)
    assert len(buys) == len(sells) == raw.count('exchange.Buy(') == raw.count('exchange.Sell(')
    assert 'from api import *' not in raw and 'Huobiapi' not in raw
    boll_args[name] = {'market_buy_amounts': sorted(set(buys)), 'market_sell_amounts': sorted(set(sells))}
assert boll_args['git-boll-2019'] == {'market_buy_amounts':['account.Balance','account.Balance*0.1'], 'market_sell_amounts':['account.Stocks','account.Stocks*0.1']}
assert boll_args['git-boll-2020'] == {'market_buy_amounts':['account.Balance*0.1'], 'market_sell_amounts':['account.Stocks*0.1']}
boll_live = unescape(re.search(r'<pre[^>]*>(.*?)</pre>',read('fmz-boll'),re.S)[1])
assert re.search(r'exchange\.Buy\(-1,account\.Balance\*0\.1\)',boll_live)
assert re.search(r'exchange\.Sell\(-1,account\.Stocks\*0\.1\)',boll_live)

def exercise_balance_check(fail_first_notice):
    module = ast.parse(pin5141.expandtabs(4))
    assert pin5141.expandtabs(4).split() == pin5141.split()
    module.body = [node for node in module.body if isinstance(node,ast.FunctionDef) and node.name == 'check']
    calls, notices, connections = [], [], []
    def connect(path):
        assert path == '/root/bot/hedge.db'
        connection = sqlite3.connect(filepath)
        connections.append(connection)
        return connection
    def buy(asset, quantity):
        calls.append([asset, quantity])
        return False
    def notify(*_):
        notices.append('WeChat')
        if fail_first_notice and len(notices) == 1:
            raise RuntimeError('offline notification failure')
    env = {
        'Buy': buy,
        'wechatmsg': notify,
        'dingmsg': lambda *args:notices.append('DingTalk'),
        'sqlite3': SimpleNamespace(connect=connect),
        'time':SimpleNamespace(strftime=lambda *_:'offline', localtime=lambda *_:0, time=lambda:0),
        'GetBalance':lambda:[{'coin':{'unit':'ETH'},'balance':4.5,'frozenBalance':0.0}],
        'print':lambda *_:None,
    }
    exec(compile(module,'pinned-check','exec'), env)
    with tempfile.TemporaryDirectory() as staging:
        filepath = Path(staging) / 'hedge.db'
        with sqlite3.connect(filepath) as db:
            db.executescript(
                "create table balance(id integer primary key, coin, balance, time); "
                "create table hedge(coin, hedge_amount, status, time); "
                "insert into balance(coin,balance,time) values('ETH',5,'prior');"
            )
        db.close()
        if fail_first_notice:
            try:
                env['check']()
            except RuntimeError as exc:
                assert str(exc) == 'offline notification failure'
            else:
                raise AssertionError('Notification failure should propagate')
            connections[-1].close()
        env['check']()
        assert calls == [['ETH', -0.5]] * (2 if fail_first_notice else 1)
        with sqlite3.connect(filepath) as db:
            rows = db.execute('select coin,hedge_amount,status,time from hedge').fetchall()
        db.close()
        assert rows == [('ETH', -0.5, 0, 'offline')]
    return {'synthetic':True,'buy_wrapper_return':False,'calls':calls,'notifications':notices,'persisted_hedge_rows':rows}

wrapper_rejected = exercise_balance_check(False)
notification_retry = exercise_balance_check(True)

ok_home = read('january29-home')
price = re.search(r'<em id="dataTradePriceBtc">([\d,.]+)</em>',ok_home)[1]
assert price == '6,374.00'
assert re.search(r'id="dataTradePriceBtc">6,374\.00</em>.*?\bCNY</span>',ok_home,re.S)
assert re.search(r"#dataTradePriceBtc[^;\n]*\.text\(data\.last\)",ok_home)
assert not re.search(r'\b(?:depth_buy_context|depth_sell_context)\b',ok_home)

def empty_list_rows(page, id_):
    elem = re.search(r'<ul\b[^>]*\bid="' + id_ + r'"[^>]*>(.*?)</ul>',page,re.S)
    assert elem is not None and elem[1].strip() == '', id_
    return 0
ok_feb15 = read('okcoin-feb15')
assert 'https://img.okcoin.cn/v_20170210004/js/market/pushmarket.js' in ok_feb15
assert json.loads(read('pushmarket-index'))['archived_snapshots'] == {}
read('pushmarket-feb15',404)
ok_feb15_book = {id_:empty_list_rows(ok_feb15,id_) for id_ in ('depth_buy_context','depth_sell_context')}
huobi_jan29 = read('huobi-market-cny-btc-jan29')
assert re.search(r"seajs\.use\('dev/page_trade_depth'\)",huobi_jan29)
huobi_jan29_book = {id_:empty_list_rows(huobi_jan29,id_) for id_ in ('buy_box','sell_box')}
for suffix in ('-index','-bare-index'):
    assert json.loads(read('huobi-depth-module'+suffix))['archived_snapshots'] == {}
for venue in ('okcoin','huobi'):
    for date in ('pre-date','post-date'):
        assert read('feeder-fmz-'+venue+'-'+date,500).strip() == ({'okcoin':'OKCoin','huobi':'Huobi'}[venue]+'.BTC_CNY not found')
capture_format = '%Y%m%d%H%M%S'
capture_delta = (datetime.strptime('20170129111447',capture_format)-datetime.strptime('20170129110752',capture_format)).total_seconds()
assert capture_delta == 415
for key, expected in {'w-huobi-depth-jan':'20170914172325','w-okcoin-index-jan':'20170215085658'}.items():
    assert json.loads(read(key))['archived_snapshots']['closest']['timestamp'] == expected
assert json.loads(read('w-okcoin-book-jan'))['archived_snapshots'] == {}

evidence_keys = (
    'fmz-5141','fmz-author-5141','fmz-boll','fmz-market-maker','git-history-5141','git-5141-old-tree',
    'git-5141-old','git-pinned-5141','gitee-mirror-5141','git-boll-history','git-boll-2019','git-boll-2020',
    'fmz-4807','git-history-4807','git-4807-old','git-pinned-4807','git-4807-latest-mirror',
    'january29-home','okcoin-feb15','huobi-market-cny-btc-jan29','pushmarket-index','pushmarket-feb15',
    'huobi-depth-module-index','huobi-depth-module-bare-index','w-huobi-depth-jan','w-okcoin-index-jan','w-okcoin-book-jan',
    'feeder-fmz-okcoin-pre-date','feeder-fmz-okcoin-post-date','feeder-fmz-huobi-pre-date','feeder-fmz-huobi-post-date',
)
report = {
    'schema':'fmz_cross_venue_source_and_early_market_diagnostic_v1',
    'coverage':[
        [4807,'Pending · earlier native BTC/CNY captures lack paired executable depth',
         'The January 29, 2017 OKCoin China homepage retained a last price of CNY 6,374.00. Huobi’s BTC/CNY book page captured 6m55s earlier has empty sides, as does OKCoin’s February 15 market page. The earliest GitHub version has identical order branches and parameter values. Inventory, paired quotes with sizes, fills and unwind remain unverified.'],
        [5141,'Pending · same-author unit convention and local retry boundary verified',
         'Two dated editions of the author’s Boll+MABoll sibling use available quote cash for native FMZ market buys and base stocks for market sells. The January 2020 source mirrored on Gitee retains both missing imports. Offline fixtures show a false result can still produce a hedge row, and a failure during notification can lead to a repeated request. The original wrappers, upstream balance history and matched venue fills and fees remain unverified.'],
    ],
    'results':[],
    'strategy_4807':{
        'git_history_first_revision':'5ac7b446ef37b75852fe99200919ab213bab0cee',
        'git_history_first_revision_utc':'2018-12-08T04:40:55Z',
        'old_code_equals_pinned':True,
        'six_exported_argument_values_equal':True,
        'source_body_sha256':sha256(pin4807.encode()).hexdigest(),
        'orders':[
            {'direction':1, 'ordered_calls':['Huobi Sell via Go','OKCoin Buy directly']},
            {'direction':2, 'ordered_calls':['Huobi Buy via Go','OKCoin Sell directly']},
        ],
        'reverse_branch':'Runs only when the first branch made no submission in that polling cycle. Uses current quotes, inventory and its own threshold, with no linkage to earlier order IDs or fill sizes.',
        'active_fill_acknowledgement_or_cancel':False,
        'okcoin_home_capture_utc':'2017-01-29T11:14:47Z',
        'okcoin_cny_home_last_price':'6374.00',
        'okcoin_home_price_clock':'Archive retrieval timestamp only. The last-price HTML value has no independent event timestamp, price levels or sizes.',
        'huobi_book_capture_utc':'2017-01-29T11:07:52Z',
        'huobi_book_capture_precedes_okcoin_seconds':int(capture_delta),
        'huobi_book_rows':huobi_jan29_book,
        'okcoin_market_capture_utc':'2017-02-15T08:56:58Z',
        'okcoin_market_rows':ok_feb15_book,
        'asset_boundary':'OKCoin identifies the versioned pushmarket.js asset and Huobi identifies a client depth module. The chosen public archive indexes do not list these versioned depth scripts. That result does not establish archive-wide absence.',
        'fmz_history_boundary':'Four exact 300-second requests around publication returned instrument not found, two per venue. These are bounded route responses.',
    },
    'strategy_5141':{
        'git_history_first_revision':'276639d2f093ece1c8d933c9368b87985cbf2fdb',
        'git_history_first_revision_utc':'2020-01-02T09:51:10Z',
        'author_sibling_publisher':'https://www.fmz.com/strategy/146391',
        'author_sibling_git_2019_utc':'2019-07-09T04:09:54Z',
        'author_sibling_git_2020_utc':'2020-06-04T08:20:35Z',
        'author_sibling_amount_expressions':boll_args,
        'source_tree_entries':len(tree5141['tree']),
        'mirror_equals_earliest_export':True,
        'offline_false_return':wrapper_rejected,
        'offline_notification_retry':notification_retry,
        'unit_boundary':'The sibling uses native FMZ methods. It provides a same-author quote/base convention without identifying the actual Huobiapi implementation, its order type, price conversion or handling of signed input.',
        'retry_boundary':'The fixture explicitly closes the failed sqlite connection to roll back its transaction before retry. It tests the caller’s lack of a durable admission receipt, without assuming wrapper idempotency or real venue acceptance.',
    },
    'sources':{key:receipts[key] for key in evidence_keys},
}
path=source_root/'round127-huobi-okcoin-source-and-market-evidence.json'
path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('Verified two exact source histories, two offline caller fixtures and three native venue captures.')
print('No replay scored.')
print(path,sha256(path.read_bytes()).hexdigest())

