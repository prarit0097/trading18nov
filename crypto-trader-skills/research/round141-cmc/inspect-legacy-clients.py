from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hashlib import sha256
import json,re,sys

import requests

out=Path(sys.argv[1])
repos=('miguelmota/go-coinmarketcap','awaisse003/coinMarketCap','tosunthex/CoinMarketCap-Api',
 'trafficonese/coinmarketcap_v2','tosunthex/Coinmarketcap','anand-san/cexy-pro-coinmarketcap-api-ticker-Discord-',
 'togrul88/CoinMarketCapApi','barnumbirr/coinmarketcap','shyuntech/coinmarketcap-api')
fixture=re.compile(r'(^|/)(?:tests?|fixtures?|cassette|examples?|samples?)([./_]|$)|(?:\.json|\.csv|\.rds|\.RData|\.yaml|\.yml|\.rda|\.ipynb)$|^README',re.I)
def capture(url):
 with requests.get(url,timeout=(7,12),stream=True,headers={'Accept':'application/vnd.github+json'}) as res:
  raw=res.raw.read(400001,decode_content=True)
  assert len(raw)<=400000
  receipt={'url':res.url,'status':res.status_code,'sha256':sha256(raw).hexdigest(),'bytes':len(raw)}
  value=res.headers.get('Retry-After')
  if value: receipt['retry_after']=value
  remaining=res.headers.get('X-RateLimit-Remaining')
  if remaining is not None:receipt['rate_limit_remaining']=remaining
  return receipt,json.loads(raw)

def check(repo):
 base='https://api.github.com/repos/'+repo
 try:
  receipt,ref=capture(base+'/git/ref/heads/master')
  if receipt['status']!=200: return repo,{'ref':receipt}
  commit=ref['object']['sha']
  tree,directory=capture(base+'/git/trees/'+commit+'?recursive=1')
  entries=directory.get('tree',[])
  return repo,{'ref':receipt,'commit':commit,'tree':tree,'tree_sha':directory.get('sha'),'truncated':directory.get('truncated'),
     'entries':len(entries),'fixtures_readme_and_tests':[dict(path=e['path'],size=e.get('size'),git_blob=e['sha'])
        for e in entries if e['type']=='blob' and fixture.search(e['path'])]}
 except (requests.RequestException,ValueError) as err:
  return repo,{'exception':type(err).__name__}
with ThreadPoolExecutor(max_workers=5) as executor:
 data=dict(executor.map(check,repos))
(out/'legacy-client-trees.json').write_text(json.dumps(data,indent=2)+'\n',encoding='utf-8',newline='\n')
for repo,value in data.items():
 print(repo, value.get('tree',{}).get('status',value.get('ref',{}).get('status')),value.get('entries'),
       [x['path'] for x in value.get('fixtures_readme_and_tests',[])][:14])
