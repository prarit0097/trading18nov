from bs4 import BeautifulSoup
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse,parse_qs,urljoin
import hashlib,json,requests
p=Path(__file__).parent
urls={}
for doc in p.glob('*.html'):
    d=BeautifulSoup(doc.read_bytes(),'html.parser')
    for img in d.find_all('img'):
        src=img.get('src') or ''
        if 'bybithelp.com/en-US/servlet/rtaImage' in src:
            urls.setdefault(parse_qs(urlparse(src).query)['refid'][0],src)
        elif 'help-center-svc/article' in src:
            urls.setdefault(src.rsplit('/',1)[1].split('.',1)[0],urljoin('https://www.bybit.com',src))
def get(item):
    key,url=item
    try:
        r=requests.get(url,timeout=15)
        content_type=r.headers.get('Content-Type','').split(';',1)[0]
        output={'url':url,'status':r.status_code,'type':content_type,'bytes':len(r.content)}
        ext={'image/png':'.png','image/jpeg':'.jpg','image/webp':'.webp'}.get(content_type)
        if r.ok and ext:
            output['filename']='guide-'+key+ext
            output['sha256']=hashlib.sha256(r.content).hexdigest()
            (p/output['filename']).write_bytes(r.content)
        return key,output
    except requests.RequestException as exc:
        return key,{'url':url,'error':str(exc)}
with ThreadPoolExecutor(5) as pool:
    result=dict(pool.map(get,urls.items()))
(p/'illustration-probes.json').write_text(json.dumps(result,indent=2)+'\n')
print(len(result),'public illustration URLs',sum('sha256' in x for x in result.values()),'images')
