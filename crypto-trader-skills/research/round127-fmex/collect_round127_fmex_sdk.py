from collect_round127_fmex import fetch
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
sources = {
    'legacy-sdk-rest': 'https://raw.githubusercontent.com/guotie/GoEx/59b361522394e101ccd7555106c32f93e1c5e263/fmex/fmex_swap.go',
    'legacy-sdk-ws': 'https://raw.githubusercontent.com/guotie/GoEx/59b361522394e101ccd7555106c32f93e1c5e263/fmex/fmex_ws.go',
    'legacy-sdk-order-history-commit': 'https://api.github.com/repos/guotie/GoEx/commits/2dceae898362f8e7362352bee03f7ddab9766cd6',
    'legacy-sdk-rest-clock-commit': 'https://api.github.com/repos/guotie/GoEx/commits/f16e932851edf1963b56eab2aa959ce6b6976053',
    'legacy-sdk-tree': 'https://api.github.com/repos/guotie/GoEx/contents/fmex?ref=59b361522394e101ccd7555106c32f93e1c5e263',
}
with ThreadPoolExecutor(max_workers=5) as pool:
    receipts = dict(pool.map(fetch, sources.items()))
Path('fmex-sdk-receipts.json').write_text(json.dumps(receipts,indent=2)+'\n', encoding='utf-8')
for name, v in receipts.items():
    print(name,v.get('status'),v.get('bytes'))
