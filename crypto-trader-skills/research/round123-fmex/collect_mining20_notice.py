from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from bs4 import BeautifulSoup
import json,requests,sys
p=Path(sys.argv[1]); cdx='https://web.archive.org/cdx/search/cdx'; ava='https://archive.org/wayback/available'; notice='https://fcoin.zendesk.com/hc/en-us/articles/360038330633'
plans=[('documented-referendum-live',notice,None),('documented-referendum-cdx',cdx,{'url':notice,'matchType':'prefix','output':'json','from':'2019','to':'2021','limit':'30'}),('documented-referendum-available',ava,{'url':notice,'timestamp':'20191107000000'}),('fcoin-listing-source','https://kontactr.com/website/index.php/site/fcoin.com',None),('chinese-referendum-cdx',cdx,{'url':'fcoin.zendesk.com/hc/zh-cn/articles/360038330633','matchType':'prefix','output':'json','from':'2019','to':'2021','limit':'30'}),('support-referendum-cdx',cdx,{'url':'support.fcoin.com/hc/en-us/articles/360038330633','matchType':'prefix','output':'json','from':'2019','to':'2021','limit':'30'})]

def collect(plan):
 name,url,params=plan
 try:
  with requests.get(url,params=params,timeout=(4,10),stream=True) as r:
   b=r.raw.read(600_000,decode_content=True); assert len(b)<600_000
   file=name+'.body'; (p/file).write_bytes(b)
   out={'label':name,'url':r.url,'status':r.status_code,'file':file,'bytes':len(b),'sha256':sha256(b).hexdigest()}
   try: out['index']=json.loads(b)
   except (ValueError,UnicodeError):
    if name=='fcoin-listing-source':
     d=BeautifulSoup(b,'html.parser');out['notice_links']=[(a.get_text(' ',strip=True),a['href']) for a in d.find_all('a',href=True) if any(term in a.get_text(' ',strip=True).lower() for term in ('fmex','sustainable mining','unlock','liquidation'))][:28]
   return out
 except requests.RequestException as e:return {'label':name,'url':url,'error':type(e).__name__}
with ThreadPoolExecutor(max_workers=6) as pool: rows=list(pool.map(collect,plans))
b=(json.dumps(rows,indent=2,ensure_ascii=False)+'\n').encode(); (p/'mining-20-issuer-notice-index.json').write_bytes(b)
print(sha256(b).hexdigest()); [print(x['label'],x.get('status'),str(x.get('index') or x.get('notice_links'))[:1300],x.get('error')) for x in rows]