from argparse import ArgumentParser
from bs4 import BeautifulSoup
from hashlib import sha256
from pathlib import Path
import ast,json

parser=ArgumentParser()
parser.add_argument("--scratch", type=Path, required=True)
parser.add_argument("--source", type=Path, required=True)
args=parser.parse_args()
root=args.scratch
captures=json.loads((root/'captures-5141.json').read_bytes())
keys=('publisher','author','legacy-docs','official-python-commit','old-sdk-tree','old-sdk-trade','sibling')
raw={}
for key in keys:
    source=captures[key]
    raw[key]=(root/(key+'.body')).read_bytes()
    assert source['http']==200 and sha256(raw[key]).hexdigest()==source['sha256'],key
assert '20191119103919' in captures['legacy-docs']['final_url']
soup=BeautifulSoup(raw['legacy-docs'],'html.parser')
cells={' '.join(row.get_text(' ',strip=True).split()) for row in soup.select('tr')}
for token in ('for market buy order type', 'Minimum order amount', 'Minimum order value',
              'order-marketorder-amount-error','order-limitorder-amount-error',
              'client\'s query on transaction fee rate applied to the user'):
    assert any(token in row for row in cells),token
issuer=soup.get_text(' ',strip=True)
for token in ('/v1/order/orders/{order-id}/matchresults','trade-id','filled-fees','filled-amount'):
    assert token in issuer,token

sdk_date=json.loads(raw['official-python-commit'])[0]
sdk_names={node.name for node in ast.walk(ast.parse(raw['old-sdk-trade'])) if isinstance(node,ast.FunctionDef)}
assert sdk_date['sha']=='21bbb0d4407e981e57d3c2284e95f2ec3fe33d1b'
assert sdk_date['commit']['committer']['date']=='2019-10-29T03:10:30Z'
assert {'create_spot_order','create_order','get_match_results_by_order_id'} <= sdk_names
assert not {'Buy','Sell'} & sdk_names
paths=[row['path'].casefold().split('/')[-1] for row in json.loads(raw['old-sdk-tree'])['tree']]
assert 'huobiapi.py' not in paths
published=BeautifulSoup(raw['publisher'],'html.parser').get_text(' ',strip=True)
assert 'No module named' in published and '178194' in captures['publisher']['url']
sibling=BeautifulSoup(raw['sibling'],'html.parser').get_text(' ',strip=True)
assert '3piggy' in sibling and 'from api import *' in sibling
pinned=args.source.read_bytes()
assert sha256(pinned).hexdigest()=='7ad9ece11b07d423ba777d502ed1f5a029e4282a498784b33fe3b67b2ac7911b'
source=pinned.decode('utf-8')
assert source.count('v = (n,d,0,t)')==2
assert source.count('Buy(n,d)')==source.count('Sell(n,d)')==1
assert source.index('Buy(n,d)') < source.index('conn.commit()')
assert source.index('Sell(n,d)') < source.index('conn.commit()')

report={
    'strategy_id':5141,
    'status':'Pending · original balance and Huobi adapter history required',
    'author_date_displayed':'2019-12-12 14:32:00',
    'issuer_2019_order_boundary': {
        'market_buy_amount_unit':'Quote currency order value',
        'limit_and_market_sell_amount_unit':'Base currency order size',
        'admission':'Symbol reference distinguishes minimum amount and minimum value. API documents invalid-order amount errors.',
        'fill_proof':'Per-order match results join to order ID, trade ID, filled amount and fee. The issuer documents a separate user-specific fee lookup.',
    },
    'pinned_official_sdk_comparison':'2019-10-29 issuer Python revision exposes create_order and get_match_results_by_order_id, no Huobiapi module and no Buy or Sell methods in TradeClient. This does not recover the author wrapper.',
    'original_amount_boundary':'The balance delta is in units of the original asset. The d<0 branch passes that signed delta unchanged to Buy. Submission requires evidence that the wrapper normalizes the sign and uses suitable order-type units. The small venue balance order, quote market and wrapper are unavailable.',
    'original_receipt_boundary':'The script discards both wrapper return values and records hedge.status=0 without order ID, amount filled or venue timestamp. It invokes wrappers before the sqlite commit. A hedge record alone cannot establish admission or fill.',
    'publisher_boundary':'An independent publisher comment reports the missing api import. The same author market-making publication also imports api without revealing the dependency or binding the original venue.',
    'sources':{key:captures[key] for key in keys},
    'original_document_sha256':sha256(pinned).hexdigest(),'results':[],
}
path=root/'round112-5141-issuer-order-boundary.json'
path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print('Verified seven public captures and pinned original source.')
print(sha256(path.read_bytes()).hexdigest())
