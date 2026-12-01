import concurrent.futures, gzip, hashlib, json, urllib.error, urllib.request
from pathlib import Path

refs = {
    'expiry-2023-07-25.html':'https://www.fxcm.com/il/client-notifications/25-07-23/',
    'expiry-2023-08-22.html':'https://www.fxcm.com/il/client-notifications/22-08-23/',
    'fxcm-ngas.html':'https://www.fxcm.com/uk/help/commodities-ngas/',
    'fxcm-symbols.md':'https://raw.githubusercontent.com/fxcm/ForexConnectAPI/master/AvailableSymbols.md',
    'fxcm-candledata.md':'https://raw.githubusercontent.com/fxcm/MarketData/master/README.md',
    'eia-ng1.html':'https://www.eia.gov/dnav/ng/hist/rngc1d.htm',
    'eia-ng2.html':'https://www.eia.gov/dnav/ng/hist/rngc2d.htm',
    'eia-definitions.html':'https://www.eia.gov/dnav/ng/TblDefs/ng_pri_fut_tbldef2.asp',
}
samples = {
    'sample-documented-EURUSD-H1-2020':'https://candledata.fxcorporate.com/H1/EURUSD/2020/1.csv.gz',
    'sample-current-control-EURUSD-H1-2023':'https://candledata.fxcorporate.com/H1/EURUSD/2023/34.csv.gz',
    'sample-quote-NATGAS-H1-2023':'https://candledata.fxcorporate.com/H1/NATGAS/2023/34.csv.gz',
    'sample-quote-NGAS-H1-2023':'https://candledata.fxcorporate.com/H1/NGAS/2023/34.csv.gz',
    'sample-quote-NATGAS-D1-2023':'https://candledata.fxcorporate.com/D1/NATGAS/2023.csv.gz',
    'sample-quote-NGAS-D1-2023':'https://candledata.fxcorporate.com/D1/NGAS/2023.csv.gz',
}

def fetch(item):
    key,url=item
    headers={'User-Agent':'Mozilla/5.0 historical market research'}
    try:
        with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=18) as r:
            data=r.read(2300000)
            code=r.status
            mime=r.headers.get('Content-Type')
    except urllib.error.HTTPError as e:
        code=e.code
        data=e.read(20000)
        mime=e.headers.get('Content-Type')
    except Exception as e:
        return key,{'url':url,'error':type(e).__name__,'message':str(e)}
    is_gzip=data[:2]==bytes.fromhex('1f8b')
    if key in refs and code==200:
        Path(key).write_bytes(data)
    if key in samples and is_gzip:
        Path(key+'.csv.gz').write_bytes(data)
    return key,{'url':url,'http':code,'mime':mime,'bytes':len(data),'is_gzip':is_gzip,'sha256':hashlib.sha256(data).hexdigest()}

with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
    out=dict(ex.map(fetch,{**refs,**samples}.items()))
Path('official4021-intake.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
for key,r in out.items():
    print(key,r.get('http'),r.get('bytes'),r.get('error',''),r.get('is_gzip',''))

