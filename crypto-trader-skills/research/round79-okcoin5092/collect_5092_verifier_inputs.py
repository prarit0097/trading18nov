from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import requests

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.')
root.mkdir(exist_ok=True, parents=True)
client = 'https://raw.githubusercontent.com/sutra/okcoin-client/57602a10bc3b14ada5c8cff28257bc44af852878/okcoin-client-rest/src'
author = 'https://raw.githubusercontent.com/richox/okcoin-leeks-reaper/df8895853c306dfdafbee20125790f145bbf17c1/'
urls = {
    '5092.md':'https://raw.githubusercontent.com/fmzquant/strategies/7853bb2bf262c4567ac238d3552d97f0e50cb801/%E7%A7%BB%E6%A4%8D-OKCoin-%E9%9F%AD%E8%8F%9C%E6%94%B6%E5%89%B2%E6%9C%BA-%E6%B3%A8%E9%87%8A.md',
    'author-upstream.groovy':author+'trading_okcoin.groovy',
    'org-oxerr-sources.jar':'https://repo.maven.apache.org/maven2/org/oxerr/okcoin-client-rest/3.0.0/okcoin-client-rest-3.0.0-sources.jar',
    'original-client-OKCoinMarketDataService.java':client+'/main/java/org/oxerr/okcoin/rest/service/polling/OKCoinMarketDataService.java',
    'original-client-OKCoinAdapters.java':client+'/main/java/org/oxerr/okcoin/rest/OKCoinAdapters.java',
    'original-client-OKCoin.java':client+'/main/java/org/oxerr/okcoin/rest/OKCoin.java',
    'original-client-depth.json':client+'/test/resources/org/oxerr/okcoin/rest/dto/depth.json',
}

def download(item):
    name,url = item
    r = requests.get(url, timeout=(12,25))
    r.raise_for_status()
    (root/name).write_bytes(r.content)
    print(name,len(r.content))

with ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(download, urls.items()))
