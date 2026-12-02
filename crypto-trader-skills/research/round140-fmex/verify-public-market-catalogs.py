from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from io import StringIO
import csv,json,re,sys
import requests

out=Path(sys.argv[1])
cm='https://community-api.coinmetrics.io/v4/'
targets={
 'cm-public-exchanges':(cm+'catalog/exchanges',{}),
 'cm-public-markets-fmex':(cm+'catalog/markets',{'exchange':'fmex','page_size':3}),
 'cm-public-markets-fcoin':(cm+'catalog/markets',{'exchange':'fcoin','page_size':3}),
 'cm-public-markets-okex':(cm+'catalog/markets',{'exchange':'okex','page_size':3}),
 'cm-public-markets-binance':(cm+'catalog/markets',{'exchange':'binance','page_size':3}),
 'cdd-datasets':('https://api.cryptodatadownload.com/static/catalog/CDD_Datasets.csv',{}),
}
keyword=re.compile(r'\b(?:fmex|fcoin|btcusd_p)\b',re.I)
def get(request):
 name,(url,params)=request
 try:
  with requests.get(url,params=params,stream=True,timeout=(7,12)) as res:
   raw=res.raw.read(1000001,decode_content=True)
   assert len(raw)<=1000000
   result={'url':res.url,'http':res.status_code,'bytes':len(raw),'sha256':sha256(raw).hexdigest(),'content_type':res.headers.get('Content-Type')}
 except requests.RequestException as err: return name,{'url':url,'error':type(err).__name__}
 if name=='cdd-datasets' and result['http']==200 and 'html' not in result['content_type'].lower():
  reader=csv.DictReader(StringIO(raw.decode('utf-8-sig')))
  rows=list(reader)
  columns=reader.fieldnames
  matches=[r for r in rows if any(keyword.search(v) for v in r.values() if isinstance(v,str))]
  result.update(row_count=len(rows),columns=columns,relevant_rows=matches,
    positive_examples=[r for r in rows if any('binance' in v.lower() for v in r.values() if isinstance(v,str))][:3])
 elif 'json' in result['content_type'].lower():
  payload=json.loads(raw)
  if 'data' in payload:
   rows=payload['data']
   if name.endswith('exchanges'):
    result.update(row_count=len(rows),exchange_identifiers=[x.get('exchange') for x in rows],next_page=bool(payload.get('next_page_token')),
        matching=[x for x in rows if keyword.search(str(x.get('exchange','')))])
   else:
    result.update(row_count=len(rows),examples=rows[:3],next_page=bool(payload.get('next_page_token')))
  if 'error' in payload: result['service_error']=payload['error']
 (out/(name+'.body')).write_bytes(raw)
 return name,result
with ThreadPoolExecutor(max_workers=6) as pool: output=dict(pool.map(get,targets.items()))
(out/'public-market-catalogs.json').write_text(json.dumps(output,indent=2)+'\n',encoding='utf-8',newline='\n')
print({k:(v.get('http'),v.get('row_count'),v.get('service_error'),v.get('error')) for k,v in output.items()})
