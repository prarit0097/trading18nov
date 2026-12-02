from datetime import UTC, datetime
from decimal import Decimal as D
from hashlib import sha256
import io
from itertools import groupby
import json
from pathlib import Path
import sys
from zipfile import ZipFile

root = Path(sys.argv[1])
sys.path[:0] = sys.argv[2:]
import duckdb
import fsspec
import zstandard

def pack(path):
    return path.read_bytes()

def reconstruct(db, file, record, trigger):
    cutoff = record['cutoff_ms']
    valid = record['in_hour_prior_snapshots']
    result = {'day':record['day'], 'cutoff_ms':cutoff, 'raw_sha256':record['sha256']}
    if not valid:
        return {**result,'error':'No in-hour prior snapshot'}
    before = record['causal_boundary']['before']
    assert before and record['causal_boundary']['native_id_link']
    report = []
    for identifier, _, timestamp, n_bids, n_asks in valid:
        if n_asks != 1000 or n_bids != 1000:
            continue
        book = {'ask':{},'bid':{}}
        q = """SELECT side, price, quantity FROM read_parquet(?)
            WHERE event_type='snapshot' AND last_update_id=?"""
        rows = db.execute(q,[file,identifier]).fetchall()
        assert len(rows)==2000
        for side,p,q in rows:
            price,qty=D(p),D(q)
            assert price>0 and qty>0
            prior=book[side].get(price)
            if prior is not None:
                assert prior==qty
            book[side][price]=qty
        bid_count,ask_count=len(book['bid']),len(book['ask'])
        if min(bid_count,ask_count)<500:
            report.append({'snapshot_id':identifier,'levels':[bid_count,ask_count],
                           'error':'insufficient unique levels'})
            continue
        # Restrict inferred top-of-book capacity to the anchored price range.
        bounds={s:(min(levels),max(levels)) for s,levels in book.items()}
        identity=identifier
        first=None
        last=None
        count=0
        error=None
        cursor=db.execute("""SELECT first_update_id,final_update_id,prev_final_update_id,event_time,transaction_time,
          received_time,side,price,quantity FROM read_parquet(?,file_row_number=true)
          WHERE event_type='update' AND final_update_id>=? AND file_row_number<=?
          ORDER BY file_row_number""",[file,identifier,before[-1]])
        def buffered():
            while part:=cursor.fetchmany(16384):
                yield from part
        for ids, levels in groupby(buffered(), key=lambda r:r[:6]):
            u0,u,pu,event,transaction,received=ids
            if first is None:
                if not u0<=identifier<=u:
                    error=['snapshot not bridged',u0,u]
                    break
                first=list(ids)
            elif pu!=identity:
                error=['sequence gap',identity,pu,u]
                break
            if max(event,transaction)>cutoff:
                error=['exchange clock past cutoff',event,transaction,cutoff]
                break
            for side,p,q in (item[6:] for item in levels):
                price,qty=D(p),D(q)
                if qty: book[side][price]=qty
                else: book[side].pop(price,None)
            if not book['bid'] or not book['ask'] or max(book['bid'])>=min(book['ask']):
                error=['empty or crossed book',u]
                break
            identity=u
            last=list(ids)
            count+=1
        attempt={'snapshot_id':identifier,'snapshot_receipt_ns':timestamp,'first_update':first,
                 'last_update':last,'linked_messages':count,'error':error,'unique_snapshot_levels':[bid_count,ask_count]}
        report.append(attempt)
        if error or not first or identity!=before[4]:
            continue
        tape=root/f"BTCUSDT-aggTrades-{record['day']}.zip"
        assert sha256(pack(tape)).hexdigest()==trigger['sha256']
        levels=dict(book['bid'])
        remaining_prints=0
        with ZipFile(tape) as z,z.open(z.namelist()[0]) as stream:
            stream.readline()
            for line in stream:
                row=line.strip().split(b',')
                clock=int(row[5])
                if clock<max(last[3:5]):continue
                if clock>cutoff:break
                if row[6]!=b'true':continue
                remaining_prints+=1
                price,qty=D(row[1].decode()),D(row[2].decode())
                levels={p:q for p,q in levels.items() if p<=price}
                if price in levels:
                    levels[price]=max(D(0),levels[price]-qty)
        last_levels=[(str(p),str(q)) for p,q in sorted(levels.items(),reverse=True)
                     if q>0 and p>=bounds['bid'][0]][:10]
        result.update({'anchored':True,'conservative_eligible_bid_levels':last_levels,
           'best_bid':str(max(book['bid'])),'best_ask':str(min(book['ask'])),
           'signed_bid_depletion_prints':remaining_prints,
           'receipt_after_cutoff_ms':round((last[5]-cutoff*1_000_000)/1_000_000,3)})
        break
    return {**result,'snapshot_attempts':report}

wanted = json.loads((root/'later-depth-receipts.json').read_bytes())
triggers = json.loads((root/'later-triggers.json').read_bytes())
rec,trig = next((r,t) for r,t in zip(wanted,triggers,strict=True) if r['day']=='2026-05-23')
data = pack(root/rec['raw_file'])
assert sha256(data).hexdigest()==rec['sha256']
fs=fsspec.filesystem('memory')
virtual='memory://may23.parquet'
try:
    with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)) as inp, fs.open(virtual,'wb') as out:
        while chunk:=inp.read(1048576):
            assert out.tell()+len(chunk)<=180_000_000
            out.write(chunk)
    with duckdb.connect(config={'threads':'1'}) as db:
        db.register_filesystem(fs)
        result=reconstruct(db,virtual,rec,trig)
finally:
    if fs.exists(virtual):
        fs.rm(virtual)
(root/'may23-exit-anchor.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(result,flush=True)

