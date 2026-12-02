from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import difflib,json,re
from bs4 import BeautifulSoup
parser=ArgumentParser()
parser.add_argument("--scratch", type=Path, required=True)
parser.add_argument("--fixture", type=Path, required=True)
args=parser.parse_args()
root=args.scratch
receipts=json.loads((root/"captures-5092.json").read_bytes())
selected=('2016-cn-old-rest-doc','2016-usd-old-rest-doc','rest_api.html','market.do','market-btc.html',
          'original-initial-groovy','original-typo-groovy','author-limitPrice-issues','CC-MAIN-2016-44')
raw={}
for name in selected:
    file=root/(name+'.body')
    raw[name]=file.read_bytes()
    assert sha256(raw[name]).hexdigest()==receipts[name]['sha256'],name

def extract_example(name,spot):
    soup=BeautifulSoup(raw[name],'html.parser')
    api=next(x for x in soup.select('a') if x.get_text(' ',strip=True).casefold().startswith('get /api/v1/depth'))
    section=api.parent
    text=section.get_text(' ',strip=True)
    assert f'symbol=btc_{spot}' in text and re.search(r'value:\s*(?:must be between )?1\s*-\s*200',text),name
    pre=section.select_one('pre.prettyprint').get_text()
    example=json.loads(pre[pre.index('{'):pre.rindex('}')+1])
    head=pre[:pre.index('{')]
    assert 'size=' not in head,name
    assert set(example)=={'bids','asks'},name
    return example

cny=extract_example('2016-cn-old-rest-doc','cny')
extract_example('2016-usd-old-rest-doc','usd')
assert cny==extract_example('rest_api.html','cny')
fixture=args.fixture.read_bytes()
assert cny==json.loads(fixture)
assert len(cny['asks'])==5 and len(cny['bids'])==7

for name in ('market.do','market-btc.html'):
    soup=BeautifulSoup(raw[name],'html.parser')
    assert all(not soup.select_one('#depth_'+side+'_context').get_text(strip=True) for side in ('buy','sell')),name
    assert '￥' in soup.select_one('#marketEntrust').get_text()
    assert '฿' in soup.select_one('#marketEntrust').get_text()

initial=raw['original-initial-groovy'].decode('utf8')
fixed=raw['original-typo-groovy'].decode('utf8')
for version in (initial,fixed):
    assert 'getOrderBook(CurrencyPair.BTC_CNY, 2)' in version
    assert 'orderBook.bids[2].limitPrice' in version and 'orderBook.asks[2].limitPrice' in version
diff=list(difflib.ndiff(initial.splitlines(),fixed.splitlines()))
changes=[x for x in diff if x.startswith(('- ','+ '))]
assert len(changes)==6,changes
for index,weight in enumerate(('0.7','0.2','0.1')):
    before,after=changes[index*2:index*2+2]
    assert f'/ 2 + {weight}' in before and before[2:].replace(f'/ 2 + {weight}',f'/ 2 * {weight}')==after[2:],changes
assert json.loads(raw['author-limitPrice-issues'])['items'][0]['number']==2
assert receipts['CC-MAIN-2016-44']['status']==404 and json.loads(raw['CC-MAIN-2016-44'])['message'].startswith('No Captures')

report={'strategy_id':5092,'status':'Pending · original CNY book/trade clock and financed account',
   'native_venue_contract':'The April 22 2016 China issuer spot REST capture documents BTC/CNY depth and size 1–200. The August 26 2016 international spot issuer capture independently documents the same range. Size 2 is permitted by the documented parameter range. Actual historical response count for that size remains unobserved.',
   'fixture_provenance':'The pinned client fixture matches all 12 price/size tuples from the April 2016 China issuer documentation example, and the later 2019 mirror reproduces the same values. The example has no size query or event timestamp, so it cannot establish response behavior or supply replay depth.',
   'author_release_scope':'Both Jan 23 public upload and Feb 8 typo-fix code request two levels and use index 2 on both sides. All three changed lines fix the weight arithmetic from addition to multiplication by 0.7, 0.2 and 0.1. Author issue #2 is about that arithmetic, not depth count.',
   'market_page_scope':'May 2016 and Feb 2017 China venue HTML identify quote units as CNY and sizes as BTC. Both archived bid/ask depth containers are empty. The Nov 2016 Common Crawl index returns an explicit no-capture for the tested v1 depth prefix. Three other index checks were inconclusive.',
   'source_boundaries':'No documented exact wire response at size 2 in the native BTC/CNY environment, synchronized 2016 book/trade receipt clocks, financed account state, accepted native orders or fill and close receipts.',
   'inputs':{name:receipts[name] for name in selected},
   'fixture_sha256':sha256(fixture).hexdigest(),'results':[]}
file=root/'round112-5092-depth-contract.json'
file.write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
print('Verified issuer example tuple parity, both source revisions, two empty archives, and the bounded Common Crawl negative.')
print(sha256(file.read_bytes()).hexdigest())
