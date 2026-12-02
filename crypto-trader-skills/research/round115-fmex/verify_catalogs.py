from csv import DictReader
from hashlib import sha256
from io import StringIO
from pathlib import Path
from bs4 import BeautifulSoup
import json

p=Path(__file__).resolve().parent
receipts=json.loads((p/'public-catalog-receipts.json').read_bytes())

def read(name):
    data=(p/f'{name}.body').read_bytes()
    assert receipts[name]['status']==200
    assert len(data)==receipts[name]['bytes']
    assert sha256(data).hexdigest()==receipts[name]['sha256']
    return data

def json_body(name):
    return json.loads(read(name))

venue_terms=('fmex','fcoin')
def matches(rows, keys):
    return [row for row in rows if any(alias in ' '.join(str(row.get(key,'')) for key in keys).lower() for alias in venue_terms)]

kaiko_markets=json_body('kaiko-venue-reference')['data']
tardis_markets=json_body('tardis-exchanges')
kaiko_derivatives=list(DictReader(StringIO(read('kaiko-derivative-table').decode('utf-8-sig'))))
assert len(kaiko_markets)==175 and matches(kaiko_markets,('code','name'))==[]
assert len(tardis_markets)==74 and matches(tardis_markets,('id','name'))==[]
assert len(kaiko_derivatives)==15 and matches(kaiko_derivatives,('Exchange Name',))==[]
assert any('FTX (Historical Data)' in row['Exchange Name'] for row in kaiko_derivatives)
coinapi=BeautifulSoup(read('coinapi-exchanges-f'),'html.parser')
coinapi_rows=[[td.get_text(' ',strip=True) for td in tr.select('td')] for tr in coinapi.select('tr')]
rows=[row for row in coinapi_rows if row and any(alias in row[0].lower() for alias in venue_terms)]
assert rows==[['FCOIN','https://www.fcoin.com/','','']]

history=json_body('coingecko-cassette-history')
proposal=json_body('coingecko-original-pr-commits')
assert [row['sha'] for row in history]==['24ebe3d290b6083da481911282f3cfb11b78d5de']
assert [row['sha'] for row in proposal]==['108c171cf0ac0cc8d1aad3594585fcab2d29faa4']
tree_names=['coingecko-original-pr-tree','coingecko-known-merge-tree','coingecko-current-fmex-tree']
trees=[{row['name']:row['sha'] for row in json_body(tree)} for tree in tree_names]
assert trees[0]==trees[1]==trees[2] and len(trees[0])==4
assert all('trade' not in name for name in trees[0])

report={
    'strategy_ids':[10,11,358,359],
    'status':'pending',
    'new_scope':'Public primary vendor coverage and complete CoinGecko FMEX cassette directory commit provenance.',
    'catalog_outcomes':{
        'kaiko_exchange_registry':{'rows':len(kaiko_markets),'fmex_or_fcoin_identifiers':[]},
        'kaiko_derivatives_coverage':{'rows':len(kaiko_derivatives),'fmex_or_fcoin_identifiers':[],'includes_historical_ftx_control':True},
        'tardis_exchanges':{'rows':len(tardis_markets),'fmex_or_fcoin_identifiers':[]},
        'coinapi_exchanges_f':{'fmex_identifiers':[],'fcoin_row':rows[0]},
    },
    'coingecko':{
        'original_pr_commit':proposal[0]['sha'],
        'only_cassette_directory_change':history[0]['sha'],
        'original_pr_merge_and_current_contents_identical':True,
        'files':trees[0],
    },
    'limit':'The checked registries document their own coverage. The one known FMEX cassette set leaves chronological trades, order admission, settlement and credited debt unavailable. Original price guard settings and the later #358 helper remain unresolved.',
    'sources':{name:receipts[name] for name in [
       'kaiko-venue-reference','kaiko-derivative-table','tardis-exchanges','coinapi-exchanges-f',
       'coingecko-cassette-history','coingecko-original-pr-commits',*tree_names]},
    'results':[],
}
out=p/'round115-fmex-market-catalog-boundary.json'
out.write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode())
print(sha256(out.read_bytes()).hexdigest(),out)
