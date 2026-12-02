from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from bs4 import BeautifulSoup
import json
import re

parser = ArgumentParser()
parser.add_argument("--scratch", type=Path, required=True)
parser.add_argument("--archive-root", type=Path, required=True)
args = parser.parse_args()
root = args.scratch
earlier = args.archive_root / 'round70' / 'fmex358'
receipts = json.loads((root / 'capture-receipts.json').read_bytes())
pinned_358 = args.archive_root / 'round97' / 'fmex358_359' / '358-pinned.js'
legacy_mirror = '276639d2f093ece1c8d933c9368b87985cbf2fdb'
mirror_paths = [
    earlier / f'{legacy_mirror}.md',
    earlier / f'359-{legacy_mirror}.md',
]
captures = [
    '358-20191115073320',
    '359-20191115073252',
    'resting-20191115083611',
    '358-20201026094721',
    '358-20210415105724',
]

def normalized(code):
    return '\n'.join(line.rstrip() for line in code.strip().splitlines())

def read_publisher_archive(name):
    filename = name + '.html'
    raw = (root / filename).read_bytes()
    assert sha256(raw).hexdigest() == receipts[filename]['sha256']
    page = BeautifulSoup(raw, 'html.parser')
    assert 'Author: 小草' in page.get_text(' ', strip=True)
    return normalized(page.select_one('pre').get_text())

def read_mirror(path):
    text = path.read_text(encoding='utf-8')
    return normalized(re.search(r'``` javascript[^\n]*\n(.*?)\n```', text, re.S).group(1))

sources = [read_publisher_archive(name) for name in captures]
trade_legacy, rank_legacy, resting, trade_2020, trade_2021 = sources
assert trade_legacy == read_mirror(mirror_paths[0])
assert rank_legacy == read_mirror(mirror_paths[1])
assert trade_2020 == trade_2021 == normalized(pinned_358.read_text(encoding='utf-8'))
assert 'var ticker = _C(exchange.GetTicker)' in trade_legacy
assert 'var sellPrice = ticker.Sell' in trade_legacy and 'var buyPrice = ticker.Buy' in trade_legacy
assert 'calcDepth' not in trade_legacy
assert "exchange.Buy(buyPrice, Amount)" in trade_legacy and "exchange.Sell(sellPrice, Amount)" in trade_legacy
assert 'getPostiton()' in trade_legacy and 'function cover' not in trade_legacy
assert 'return [depthInfo.asks[max_asks][1], depthInfo.bids[max_bids][1]]' in rank_legacy
assert 'var buyPrice = price[1]' in rank_legacy
assert 'if(pos){cover(pos,depth)}' in rank_legacy
assert 'if(sellId){exchange.CancelOrder(sellId)}' in rank_legacy
assert 'if(buyId){exchange.CancelOrder(buyId)}' in rank_legacy
assert 'return [depthInfo.asks[max_asks][3]-0.5, depthInfo.bids[max_bids][3]+0.5]' in resting
assert '/v2/market/depth/L150/btcusd_p' in resting
assert 'var price = calcDepth(depth)' in trade_2020
assert 'function calcDepth' not in trade_2020 and len(re.findall(r'\bcalcDepth\(', trade_2020)) == 1
assert 'var sellPrice = price[0]' in trade_2020 and 'var buyPrice = price[2]' in trade_2020
assert 'exchange.Buy(buyPrice, Amount, _N(price[1],3))' in trade_2020
assert 'exchange.Sell(sellPrice, Amount, _N(price[3],3))' in trade_2020
assert len(re.findall(r'\bcoverPosition\(', trade_2020)) == 1
aug_archive = '359-20200809165125.html'
aug_raw = (root / aug_archive).read_bytes()
assert sha256(aug_raw).hexdigest() == receipts[aug_archive]['sha256']
aug_page = BeautifulSoup(aug_raw, 'html.parser')
assert aug_page.select_one('pre') is None and 'not found' in aug_page.get_text(' ', strip=True)

report={
    'strategy_ids':[358,359],
    'status':'pending',
    'author':'小草',
    'source_archive_evidence':{
        name: {
            **receipts[name + '.html'],
            'normalized_source_sha256':sha256(code.encode()).hexdigest(),
        }
        for name,code in zip(captures,sources)
    },
    'mirrored_legacy':{
        'commit':legacy_mirror,
        'commit_author_date_utc':'2020-01-02',
        'normalized_source_matches_2019_publisher_for_both':True,
    },
    'legacy_358':'Publisher date 2019-10-25. November archive uses top-of-book ticker bid and ask with Amount and position bounds. CoverTime schedules a position refresh. There is no calcDepth call or dedicated position close method.',
    'pinned_lineage_358':'October 2020 and April 2021 captures match the pinned executable. The sole calcDepth(depth) call reads ask price at slot 0 and bid price at slot 2, using slots 1 and 3 as numeric order log arguments. The archive has no calcDepth implementation, and coverPosition only appears in its declaration.',
    'legacy_359':'Publisher date 2019-10-23. November archive contains the two-slot rank helper [ask, bid] and periodically invokes a cover function that requests top-of-book closure and cancels any returned order ID immediately.',
    'later_359_capture':{**receipts[aug_archive], 'result':'HTTP 200 with an archived not-found page. No executable body.'},
    'resting_sibling_171258':'Publisher date 2019-10-24. This separately published same-author resting-order bot runs the L150 raw endpoint and returns two price slots with group boundary offsets. It supplies neither slot 2 nor slot 3 for the later #358 call.',
    'remaining':['An original compatible four-slot helper and runtime bindings for pinned #358.',
                 'Chronological FMEX order/book and fill records anchoring opening and closing execution.',
                 'The attributable FMEX fees, funding and confirmed mining or creditor posting.'],
    'results':[],
}
report_path = root / 'round113-358-359-fmex-publisher-lineage.json'
report_path.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode())
print(sha256(report_path.read_bytes()).hexdigest(), report_path)
