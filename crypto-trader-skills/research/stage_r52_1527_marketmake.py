from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import unquote
import json, re, sys, hashlib, zipfile

def sha(data):
 return hashlib.sha256(data).hexdigest()
def read(page):
 u=f'https://www.fmz.com/strategy/{page}'
 with urlopen(Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=20) as f:
  raw = f.read(2_000_001)
 assert 0<len(raw)<=2_000_000
 h=raw.decode()
 prefix='DELAY' if page in {114044,113618} else 'buyjingdu'
 match=re.search(r'\[\[([\\]+")'+prefix,h)
 if match:
  fields=json.loads(h[match.start():h.index(']]',match.start())+2].replace(match[1],'"'))
 else:fields=[]
 print(page,'publisher params',[(r[0],r[3]) for r in fields], sha(raw),flush=True)
 (dst/f'public-{page}.html').write_bytes(raw)
 return str(page),{'sha256':sha(raw),'parameters':{r[0]:r[3] for r in fields}}
dst=Path(sys.argv[1]);manifest=Path(sys.argv[2]);source=Path(sys.argv[3])
ids={1526:114044,1527:113618,1850:88472}
lookup={r['id']:r for r in json.loads(manifest.read_bytes())['disposition']}
with ThreadPoolExecutor(max_workers=3) as p: public=dict(p.map(read,ids.values()))
out={}
fence=chr(96)*3
with zipfile.ZipFile(source) as z:
 for n,p in ids.items():
  u=lookup[n]['source']; raw=z.read('strategies-'+unquote(u.split('/blob/',1)[1]))
  (s,)=re.findall(fr'(?ms)^{fence} javascript[^\n]*\n(.*?)^{fence}',raw.decode())
  body=s.strip()
  code=re.sub(r'(?s)^/\*.*?\*/\s*','',body)
  out[str(n)]={'title':lookup[n]['name'],'url':u,'author_page':f'https://www.fmz.com/strategy/{p}',
              'source':s,'body_sha256':sha(code.encode()),'source_sha256':sha(s.encode()),'document_sha256':sha(raw),**public[str(p)]}
assert out['1526']['body_sha256']==out['1527']['body_sha256']
assert out['1526']['parameters']==out['1527']['parameters']=={'DELAY':5,'PRICE_INCREMENT':1e-6,'AMOUNT_INCREMENT':.01,'AMOUNT_MINIMUM':.01,'SPREAD':.3}
out['tape_sha256']=sha((dst/'round45-5094-input.json.gz').read_bytes())
assert out['tape_sha256']=='a27dd0dbaeea95cf7919bb96b26376db16c165d408316e78d0da57e3311cd845'
(dst/'r52-rebalance-input.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')),encoding='utf-8',newline='\n')
