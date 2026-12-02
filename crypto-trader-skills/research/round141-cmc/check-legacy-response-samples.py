from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
from hashlib import sha256
import json,re,sys
import requests

out=Path(sys.argv[1])
tree=json.loads((out/'legacy-client-trees.json').read_bytes())
targets=[]
for repo,info in tree.items():
 if info.get('truncated') is not False:
  continue
 for f in info.get('fixtures_readme_and_tests',[]):
  name=f['path']
  # Auth/config files are unrelated to captured quote examples.
  if name=='README.md' or name=='test' or ('bin/' not in name and 'obj/' not in name and re.search(r'(^|/)(tests?|examples?)/.*\.(go|py|r|json)$',name,re.I)):
   if f.get('size') and f['size']<=70_000:
    targets.append((repo,info['commit'],name,f['git_blob']))
def get(item):
 repo,commit,name,blob=item
 url='https://raw.githubusercontent.com/'+repo+'/'+commit+'/'+quote(name,safe='/')
 try:
  with requests.get(url,stream=True,timeout=(7,12)) as req:
   raw=req.raw.read(70001,decode_content=True)
   assert len(raw)<=70000
   r={'repo':repo,'path':name,'commit':commit,'url':req.url,'status':req.status_code,'bytes':len(raw),'sha256':sha256(raw).hexdigest()}
 except requests.RequestException as e:
  return {'repo':repo,'path':name,'url':url,'exception':type(e).__name__}
 if r['status']==200:
  from hashlib import sha1
  assert sha1(('blob '+str(len(raw))+'\0').encode()+raw).hexdigest()==blob
  content=raw.decode('utf-8',errors='replace')
  fields={
    'legacy_public_route':r'api[.]coinmarketcap[.]com/v2/ticker|["\x27]/v2/ticker/',
    'labelled_legacy_doc_route':r'GET\s+/v2/ticker/',
    'legacy_single_token_825_url':r'/v2/ticker/825(?:/|\b)',
    'tether_symbol_or_name':r'\busdt\b|\btether\b',
    'tether_structured_identifier':r'["\x27]id["\x27]\s*:\s*["\x27]?825\b',
    'last_updated_field':r'last_updated|lastupdated',
    'publisher_timestamp_field':r'["\x27]timestamp["\x27]\s*:',
    'price_in_USD':r'price_usd|quotes[\s\S]{0,70}USD[\s\S]{0,70}price',
  }
  counts={k:len(re.findall(term,content,re.I)) for k,term in fields.items()}
  r['counts']=counts
  r['file']=repo.replace('/','--')+'--'+name.replace('/','--')+'.body'
  (out/r['file']).write_bytes(raw)
 return r
with ThreadPoolExecutor(max_workers=5) as pool: result=list(pool.map(get,targets))
(out/'legacy-client-content-receipts.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8',newline='\n')
print('Targets',len(result),'successful',sum(x.get('status')==200 for x in result))
for e in result:
 c=e.get('counts',{})
 if any(c.values()):
  print(e['repo'],e['path'],{k:v for k,v in c.items() if v})
