from bs4 import BeautifulSoup
from pathlib import Path
from collections import deque
import json
p=Path(__file__).resolve().parent
x=BeautifulSoup((p/'tradingview3845.html').read_text(encoding='utf-8'),'html.parser')
for i,t in enumerate(x.find_all('script')):
 body=t.string or t.get_text()
 if 'initial_capital=100000' in body:
  print(i,t.attrs,len(body),body[:120])
  try: decoded=json.loads(body)
  except ValueError: continue
  queue=deque([((),decoded)])
  while queue:
   trail,v=queue.popleft()
   if isinstance(v,str) and 'initial_capital=100000' in v and len(v)<100000:
    print('path',trail,'lines',len(v.splitlines()),'preview',repr(v[:90]),'NGAS count',v.count('NGAS'),'FX:NGAS',v.count('FX:NGAS'))
    dest=p/f'author-source-3845-{len(v)}.pine'
    dest.write_bytes(v.encode('utf-8'))
   elif isinstance(v,dict): queue.extend(((*trail,k),u) for k,u in v.items())
   elif isinstance(v,list): queue.extend(((*trail,k),u) for k,u in enumerate(v))
