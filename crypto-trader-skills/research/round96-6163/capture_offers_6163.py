from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from bs4 import BeautifulSoup
import requests

root=Path.cwd()
base='https://www.bybit.com/en/earn/dual-asset-mining/'
entries={'current-canonical':base, 'current-eth-symbol':base+'?symbol=ETH-USDT', 'current-eth-base':base+'?baseCoin=ETH',
         'current-eth-coin':base+'?coin=ETH', 'current-eth-sell-type':base+'?symbol=ETH-USDT&type=SellHigh'}
for stamp in ('20240112174231','20240415015156','20240620155913','20240917030942','20241207012019','20250316020909', '20250618062640','20260611031802'):
    entries[f'archive-{stamp}']=f'https://web.archive.org/web/{stamp}id_/{base}'
entries['archive-june-zh']='https://web.archive.org/web/20260618023945id_/https://www.bybit.com/zh-TW/earn/dual-asset-mining/'


def read(item):
    label,url=item
    d={'url':url}
    try:
        response=requests.get(url,timeout=22)
        d.update(status=response.status_code, final=response.url,bytes=len(response.content))
        if not response.ok:return label,d
        data=response.content; d['sha256']=sha256(data).hexdigest()
        d['file']=label+'.html'; (root/d['file']).write_bytes(data)
        soup=BeautifulSoup(data, 'html.parser')
        d['title']=soup.title.get_text(' ',strip=True) if soup.title else None
        d['candidate_tables']=[{'rows':len(table.select('tr')),'summary':' '.join(table.stripped_strings)[:375]} for table in soup.select('table')]
        d['state_blocks']=[{'id':t.get('id'), 'prefix':t.get_text().strip()[:100], 'length':len(t.get_text()),
          'ETH_or_SELL_occurrences':{code:t.get_text().count(code) for code in ('ETHUSDT','ETH-USDT','SellHigh','sellHigh','sell_high','targetPrice')}}
         for t in soup.select('script') if len(t.get_text())>4000 and ('ETH' in t.get_text() or 'targetPrice' in t.get_text())]
        return label,d
    except requests.exceptions.RequestException as e:
        return label,{'url':url,'error':type(e).__name__}

with ThreadPoolExecutor(max_workers=6) as pool:
    out=dict(pool.map(read,entries.items()))
(root/'official-offer-captures6163.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
for k,d in out.items():print(k,d.get('status'),d.get('final'),d.get('bytes'),d.get('candidate_tables'),d.get('state_blocks'))
