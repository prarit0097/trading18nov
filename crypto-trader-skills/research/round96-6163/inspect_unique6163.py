from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import json
from io import BytesIO
import subprocess
from bs4 import BeautifulSoup
from PIL import Image
import requests

root=Path(__file__).resolve().parent
exe='C:/Program Files/Tesseract-OCR/tesseract.exe'
index=json.loads((root/'issuer-discovery-6163.json').read_bytes())
base=set(index['guide-en']['images'])
parts={}
for locale in ('guide-vi-VN','guide-id-ID','guide-uk-UA','guide-kz','data-export','paired-article'):
  for i,u in enumerate(index[locale]['images']):
    if u in base or any(k in u for k in ('.svg','logo','bycsi-root')): continue
    parts.setdefault(u,(locale,i))


def fetch(it):
    u,(part,i)=it
    r=requests.get(u,timeout=18)
    meta={'url':u,'status':r.status_code}
    name=f'{part}-{i:02d}'
    if not r.ok:return name,meta
    data=r.content
    f=root/(name+'.png')
    try:
        img=Image.open(BytesIO(data)); img.convert('RGB').save(f)
    except OSError:
        return name,meta | {'image_decode_failure':True}
    out=subprocess.run([exe,str(f),'stdout','--psm','11'],capture_output=True,text=True,encoding='utf-8',timeout=30)
    (root/(name+'.txt')).write_text(out.stdout,encoding='utf-8')
    if img.width>500 and img.height>300:
        (root/(name+'.original')).write_bytes(data)
    return name,{**meta,'sha256':sha256(data).hexdigest(),'width':img.width,'height':img.height,'ocr_returncode':out.returncode}

with ThreadPoolExecutor(max_workers=4) as pool:
    rows=dict(pool.map(fetch,parts.items()))
(root/'unique-issuer-image-receipts-6163.json').write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
print([(k,v['status'],v.get('height')) for k,v in rows.items()])
