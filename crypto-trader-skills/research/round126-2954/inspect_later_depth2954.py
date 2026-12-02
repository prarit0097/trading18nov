from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from datetime import datetime,timedelta
import io
import json
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

root = Path(sys.argv[1])
sys.path[:0] = [v for v in sys.argv[2:] if v != '--previous']
import duckdb
import fsspec
import zstandard

def gather(trigger):
    day, hour = trigger['day'], trigger['hour']
    cutoff = trigger['trade_ms'] + 40
    key = f'binance_futures/{day}/{hour}/BTCUSDT_orderbook.parquet'
    url = 'https://api.cryptohftdata.com/download?' + urlencode({'file': key})
    name = f'crypto-hft-{day}-{hour}.zst'
    path = root / name
    receipt = {'day': day, 'hour': hour, 'cutoff_ms': cutoff, 'url': url}
    try:
        if not path.exists():
            tmp = path.with_suffix('.part')
            with urlopen(url, timeout=28) as reader, tmp.open('wb') as dest:
                while chunk := reader.read(1048576):
                    if dest.tell() + len(chunk) > 60_000_000:
                        return {**receipt, 'error':'compressed input exceeds size cap'}
                    dest.write(chunk)
            tmp.replace(path)
    except HTTPError as exc:
        return {**receipt,'http':exc.code}
    except (TimeoutError, URLError) as exc:
        return {**receipt,'error':type(exc).__name__}
    data = path.read_bytes()
    receipt.update({'raw_file':name, 'compressed_bytes':len(data), 'sha256':sha256(data).hexdigest()})
    if not data.startswith(bytes.fromhex('28b52ffd')):
        return {**receipt, 'error':'unexpected archive envelope'}
    fs = fsspec.filesystem('memory')
    virtual_file = 'memory://' + name + '.parquet'
    n = 0
    try:
        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)) as inp, fs.open(virtual_file,'wb') as out:
            while chunk := inp.read(1048576):
                n += len(chunk)
                if n > 180_000_000:
                    return {**receipt,'error':'decoded input exceeds size cap'}
                out.write(chunk)
        with duckdb.connect(config={'threads':'1'}) as db:
            db.register_filesystem(fs)
            fields = 'event_time,transaction_time,received_time,first_update_id,final_update_id,prev_final_update_id'
            base = f'SELECT {fields}, file_row_number FROM read_parquet(?,file_row_number=true)'
            counts = db.execute("""SELECT event_type,count(*), count(last_update_id),min(received_time),max(received_time)
                FROM read_parquet(?) GROUP BY event_type ORDER BY event_type""",[virtual_file]).fetchall()
            mark = {}
            for side, op, direction in [('before','<=','DESC'),('after','>','ASC')]:
                row = db.execute(base + f' WHERE greatest(event_time,transaction_time){op}?'
                                 f' ORDER BY file_row_number {direction} LIMIT 1',[virtual_file,cutoff]).fetchone()
                mark[side] = list(row) if row else None
            anchors = db.execute("""SELECT last_update_id,min(received_time),max(received_time),
              count(*) FILTER(WHERE side='bid'),count(*) FILTER(WHERE side='ask')
              FROM read_parquet(?) WHERE event_type='snapshot' AND received_time<=?
              GROUP BY 1 ORDER BY 3 DESC LIMIT 10""",[virtual_file,cutoff*1_000_000]).fetchall()
        before, after = mark['before'], mark['after']
        if before and after:
            mark['adjacent_rows'] = before[-1]+1 == after[-1]
            mark['native_id_link'] = before[4] == after[5]
        receipt.update({'decoded_bytes':n,'event_counts':counts,'boundary_columns':fields.split(',')+['file_row_number'],
                        'causal_boundary':mark,'in_hour_prior_snapshots':anchors})
        return receipt
    finally:
        if fs.exists(virtual_file):
            fs.rm(virtual_file)
def inspect(trigger):
    observed = gather(trigger)
    print({k:observed.get(k) for k in ('day','hour','http','error','event_counts','in_hour_prior_snapshots','causal_boundary')},flush=True)
    return observed

wanted = json.loads((root / 'later-triggers.json').read_bytes())
previous='--previous' in sys.argv[2:]
if previous:
    def prev_hour(r):
        date=datetime.fromisoformat(f"{r['day']}T{r['hour']}:00")-timedelta(hours=1)
        return {**r,'day':date.date().isoformat(),'hour':date.strftime('%H')}
    wanted=[prev_hour(r) for r in wanted if r['day']!='2026-05-23']
with ThreadPoolExecutor(max_workers=2) as pool:
    receipts = list(pool.map(inspect,wanted))
(root/('earlier-hour-receipts.json' if previous else 'later-depth-receipts.json')).write_text(json.dumps(receipts,indent=2)+'\n',encoding='utf-8')

