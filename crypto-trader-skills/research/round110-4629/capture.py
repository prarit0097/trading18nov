from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
import hashlib, json
p=Path(__file__).resolve().parent
targets={
    'fmz-2020': 'https://www.fmz.com/bbs-topic/5600',
    'fmz-2023-tutorial': 'https://www.fmz.com/bbs-topic/9976',
    'fmz-2023-thread': 'https://www.fmz.com/bbs-topic/10229',
    'binance-2021-archive': 'https://web.archive.org/web/20211101100000id_/https://binance-docs.github.io/apidocs/futures/en/',
}
def capture(entry):
    name,url=entry
    try:
        with urlopen(Request(url,headers={'User-Agent':'HistoricalResearch/1.0'}),timeout=12) as receipt:
            body=receipt.read()
            (p/f'{name}.html').write_bytes(body)
            return name,dict(url=url, final_url=receipt.url, status=receipt.status, sha256=hashlib.sha256(body).hexdigest(), bytes=len(body))
    except Exception as exc:
        return name,dict(url=url,error=repr(exc))
with ThreadPoolExecutor(max_workers=4) as pool:
    report=dict(pool.map(capture,targets.items()))
(p/'4629-io-sources.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,indent=2))
