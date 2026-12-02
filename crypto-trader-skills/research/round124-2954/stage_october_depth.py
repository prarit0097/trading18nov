from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from hashlib import file_digest
import json,sys
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError,URLError

root=Path(sys.argv[1]); sys.path.insert(0,sys.argv[2])
import duckdb,zstandard
triggers=json.loads((root/"october-triggers.json").read_bytes())
def fetch(trigger):
    day,hour=trigger["day"],trigger["hour"]
    key=f"binance_futures/{day}/{hour}/BTCUSDT_orderbook.parquet"
    url="https://api.cryptohftdata.com/download?"+urlencode({"file":key})
    raw=root/f"book-{day}-{hour}.zst"
    decoded=root/f"book-{day}-{hour}.parquet"
    try:
        if not raw.exists():
            tmp=raw.with_suffix(".part")
            with urlopen(url,timeout=25) as reader,tmp.open("wb") as writer:
                while b:=reader.read(1048576):
                    writer.write(b)
                    assert writer.tell()<=150_000_000
            tmp.replace(raw)
    except HTTPError as e:
        return {"url":url,"http":e.code,"day":day,"hour":hour}
    except (ValueError,URLError,TimeoutError) as e:
        return {"url":url,"error":type(e).__name__,"day":day,"hour":hour}
    with raw.open("rb") as f:
        assert f.read(4)==bytes.fromhex("28b52ffd")
        f.seek(0)
        with zstandard.ZstdDecompressor().stream_reader(f) as unz,decoded.open("wb") as out:
            while b:=unz.read(1048576):
                out.write(b)
                assert out.tell()<=170_000_000
    def sha(path):
        with path.open("rb") as f:
            return file_digest(f,"sha256").hexdigest()
    with duckdb.connect() as db:
        schema=db.execute("DESCRIBE SELECT * FROM read_parquet(?)",[str(decoded)]).fetchall()
        rows=db.execute("SELECT count(*), min(event_time), max(event_time) FROM read_parquet(?)",[str(decoded)]).fetchone()
    receipt={"day":day,"hour":hour,"url":url,"raw_file":raw.name,"raw_bytes":raw.stat().st_size,"raw_sha256":sha(raw),
             "decoded_file":decoded.name,"parquet_sha256":sha(decoded),"header":[list(c[:2]) for c in schema],"row_stats":rows}
    print(receipt,flush=True)
    return receipt
with ThreadPoolExecutor(max_workers=2) as pool:
    receipts=list(pool.map(fetch,triggers))
(root/"october-depth-receipts.json").write_text(json.dumps(receipts,indent=2)+"\n",encoding="utf-8",newline="\n")
