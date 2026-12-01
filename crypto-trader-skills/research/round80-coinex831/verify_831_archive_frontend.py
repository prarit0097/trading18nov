from pathlib import Path
from hashlib import sha256
from datetime import datetime,timezone
import json,re,sys

root=Path(sys.argv[1]) if len(sys.argv)>1 else Path('.')
def bytes_of(name):return (root/name).read_bytes()
def digest(name):return sha256(bytes_of(name)).hexdigest()
page='coinex-history-r57.js'
transport='coinex-app-base.js'
assert digest(page)=='5a4b7ad0356702bfbf1f03e4bacf5e9c6745a9070f08eb09aed724b799f11c2a'
assert digest(transport)=='1cadbcf6d9b8038b168f77389d3d9ceac5a3f9e57a2599d2419ecca9b9e30b22'
a,b=bytes_of(page).decode(),bytes_of(transport).decode()
assert 'j as q' in a[:250] and 'from"./BjY6_4Rd00.js"' in a[:250]
assert re.search(r'\bce as j[,}]',b[-18000:]) and 'method:"get",params:t' in b
assert 'q("/system/historical-data",t)' in a
assert 'type:o,market:a.market,start_time:parseInt(Date.UTC(+e[0],+e[1]-1)/1e3)' in a
assert 'let n="2023-05-01"' in a
assert 'c.dataType[0]==="KLINE"&&c.dataType[1]==="MINUTE"&&(c.marketType==="SPOT"&&(n="2020-01-01")' in a
record=json.loads(bytes_of('coinex-corrected-history-probes.json'))
assert len(record)==24 and all(row['http']==200 and row['code']==233 and not row['file_url'] for row in record)
cutoff=1682899200000
market=json.loads(bytes_of('kaiko-eth-bch.json'))
items=market['data']
exact=next(row for row in items if row['exchange_code']=='cnex' and row['exchange_pair_code']=='ETHBCH')
assert exact['base_asset']=='eth' and exact['quote_asset']=='bch' and exact['trade_end_timestamp']==1683618972428
assert exact['trade_start_timestamp']<cutoff<exact['trade_end_timestamp']
assert datetime.fromtimestamp(exact['trade_end_timestamp']/1000,timezone.utc).month==5
out={'front_end':'https://www.coinex.com/en/markets/history','spot_minute_candles_first_ui_month':'2020-01','spot_trades_first_ui_month':'2023-05','type_and_utc_units':'The frontend passes SPOT and TRADE_HISTORY with market ETHBCH and UTC first of month as seconds on a GET. Minute bars use KLINE, DEAL_PRICE and MINUTE. The frontend builds advertised file names only after it receives a file URL.','exact_coinex_provider_metadata':exact,'provider_scope':'Public Kaiko lookup dates show only first and last observed trade. The overlap is the May 2023 monthly partition in the current frontend, not a proven downloadable file or supported 2019 strategy setting.','probe_receipts':record,'active_control_limit':'The same code and body on BTCUSDT means these responses are not evidence that the ETHBCH file does not exist.','inputs_sha256':{name:digest(name) for name in [page,transport,'kaiko-eth-bch.json']}}
name='archive_frontend831.json';(root/name).write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8');print(name,digest(name))
