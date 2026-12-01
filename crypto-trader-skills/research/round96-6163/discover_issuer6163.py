from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlencode, urljoin
from bs4 import BeautifulSoup
import requests

root=Path(__file__).resolve().parent
slug='/help-center/article/How-to-Get-Started-With-Dual-Asset'
entries={f'guide-{lang}':f'https://www.bybit.com/{lang}{slug}' for lang in ('en','zh-TW','ja-JP','ko-KR','ru-RU','es-ES','pt-PT','vi-VN','id-ID','tr-TR','uk-UA','fr-FR','de-DE','ar-AE','hi-IN')}
entries.update({
 'guide-kz':'https://www.bybit.kz/en-KAZ'+slug,
 'guide-eu':'https://www.bybit.eu/en-EU'+slug,
 'data-export':'https://www.bybit.com/en/help-center/article/How-to-export-my-account-data-Order-History-Trade-History-Assets-History-Closed-P-L',
 'api-order':'https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/order',
 'api-position':'https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/position',
 'api-product':'https://bybit-exchange.github.io/docs/v5/finance/advanced-earn/dual-asset/product-info',
 'paired-article':'https://www.bybit.com/en/learn/bybit-360/dual-asset-eth-btc-innovative-tools',
 'old-kz-learn':'https://www.bybit.kz/en-KAZ/learn/bybit-earn/what-is-bybit-dual-asset-mining',
 'earn-eth-page':'https://www.bybit.com/en/earn/dual-asset?symbol=ETH-USDT',
 'earn-eth-direct':'https://www.bybit.com/en/earn/dual-asset/ETH-USDT',
 'earn-general-page':'https://www.bybit.com/en/earn/dual-asset',
})
cdx={
 'cdx-eth-symbol':'www.bybit.com/en/earn/dual-asset*ETH*',
 'cdx-eth-coin':'www.bybit.com/en/earn/dual-asset*eth*',
 'cdx-eth-slug':'www.bybit.com/en/earn/dual-asset/ETH-USDT',
 'cdx-legacy-offer':'www.bybit.com/en/earn/dual-asset*',
 'cdx-get-started':'www.bybit.com/en'+slug,
 'cdx-kz-guide':'www.bybit.kz/en-KAZ/learn/bybit-earn/what-is-bybit-dual-asset-mining',
 'cdx-bybit-legacy':'help.bybit.com/hc/en-us/articles/*Dual-Asset-Mining*',
}
entries.update({k:'https://web.archive.org/cdx/search/cdx?'+urlencode({'url':u,'output':'json','filter':'statuscode:200','collapse':'digest','limit':70}) for k,u in cdx.items()})


def get(item):
    k,u=item; suffix='.json' if k.startswith('cdx-') else '.html'
    data={'url':u,'filename':k+suffix}
    try:
        r=requests.get(u,timeout=18)
    except requests.exceptions.RequestException as exc:
        data['transport_error']=type(exc).__name__
        return k,data
    data.update(status=r.status_code,final_url=r.url,bytes=len(r.content))
    if not r.ok:return k,data
    target=root/data['filename']; target.write_bytes(r.content)
    data['sha256']=sha256(r.content).hexdigest()
    if suffix=='.json':
        try: rows=r.json()
        except ValueError: rows=[]
        data['captures']=[{'timestamp':x[1],'url':x[2]} for x in rows[1:]]
    else:
        soup=BeautifulSoup(r.content,'html.parser'); data['title']=soup.title.get_text(' ',strip=True) if soup.title else None
        imgs=[]
        for n in soup.select('img'):
            src=n.get('data-src') or n.get('src')
            if not src or src.startswith('data:'):continue
            full=urljoin(r.url,src)
            if full not in imgs:imgs.append(full)
        data['images']=imgs
        data['content_locale']=soup.html.get('lang') if soup.html else None
    return k,data

with ThreadPoolExecutor(max_workers=7) as pool:
    receipts=dict(pool.map(get,entries.items()))
(root/'issuer-discovery-6163.json').write_text(json.dumps(receipts,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
for k,v in receipts.items():
    if 'captures' in v:print(k,v['status'],len(v['captures']),v['captures'][:5])
    else: print(k,v.get('status'),v.get('bytes'),len(v.get('images',[])))
