"""Retrieve the publisher's actual TON/DOT derivatives for a dated plugin test."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
import gzip
import json

ROOT=Path(__file__).parent
DAY="2024-08-01"
FEEDS=('TON-USDT-SWAP','DOT-USDT-SWAP')
KINDS=('book_snapshot_5','trades','quotes')

def digest(f):
    with f.open("rb") as g:
        return file_digest(g,"sha256").hexdigest()

def fetch(pair):
    symbol,kind=pair
    if kind=='meta':
        path=ROOT/f'{symbol}-metadata.json'
        url=f'https://api.tardis.dev/v1/instruments/okex-swap/{symbol}'
    else:
        path=ROOT/f'{DAY}-{symbol}-{kind}.csv.gz'
        url=f'https://datasets.tardis.dev/v1/okex-swap/{kind}/2024/08/01/{symbol}.csv.gz'
    try:
        if not path.is_file():
            temp=path.with_suffix(".part")
            with urlopen(Request(url,headers={'User-Agent':'offline-market-research'}),timeout=50) as r,temp.open("wb") as f:
                for b in iter(lambda:r.read(1024*1024),b""):
                    f.write(b)
            temp.replace(path)
        if kind=='meta':
            body=json.loads(path.read_bytes())
            assert body["id"]==symbol
            print(symbol,body,flush=True)
        else:
            with gzip.open(path,"rb") as g:
                assert g.readline().startswith(b"exchange,symbol,")
        return f'{symbol}/{kind}',{"url":url,"status":200,"file":path.name,"bytes":path.stat().st_size,"sha256":digest(path)}
    except HTTPError as e:
        return f'{symbol}/{kind}',{"url":url,"status":e.code}
    except (OSError,URLError) as e:
        return f'{symbol}/{kind}',{"url":url,"status":str(e)}

if __name__=="__main__":
    with ThreadPoolExecutor(5) as pool:
        x=dict(pool.map(fetch,((v,k) for v in FEEDS for k in ("meta",*KINDS))))
    (ROOT/"tapes4352.json").write_text(json.dumps(x,indent=2)+"\n",encoding="utf8",newline="\n")
    print([(k,r["status"],r.get("bytes")) for k,r in x.items()])
