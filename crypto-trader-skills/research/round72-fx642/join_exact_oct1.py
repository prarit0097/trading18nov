from datetime import datetime,timezone
from pathlib import Path
from hashlib import sha256
from decimal import Decimal as D
from zlib import decompressobj
import json,csv,io

root=Path(__file__).resolve().parent
read=lambda file:json.loads((root/file).read_bytes())
epoch=lambda text:int(datetime.strptime(text,'%Y%m%d%H%M%S').replace(tzinfo=timezone.utc).timestamp())
iso=lambda t:datetime.fromtimestamp(t/1_000_000,timezone.utc).isoformat()
snapshot='20191001001715'
capture=epoch(snapshot)*1_000_000
archive=read('exact-provider-oct1-market-manifest.json')
references=read('cmc-exact-v2-legacy-tether.json')
receipt=next(row for row in references if row['capture']==snapshot)
assert 'v2_tether' in receipt
assert sha256((root/receipt['file']).read_bytes()).hexdigest()==receipt['payload_sha256']
message=receipt['v2_tether']
assert message['symbol']=='USDT' and message['id']==825
quote=D(str(message['quotes']['USD']['price']))
assert quote==D('1.0041648564')
assert int(message['last_updated'])*1_000_000<=capture
assert len(archive)==8 and all(x['http_status'] in (200,206) for x in archive)

def recover(x):
 blob=(root/x['file']).read_bytes()
 assert sha256(blob).hexdigest()==x['sha256']
 d=decompressobj(31)
 body=d.decompress(blob)
 assert len(body)>len(blob)
 stream=io.StringIO(body.decode('utf8',errors='strict'))
 rows=list(csv.DictReader(stream))
 if rows and (not d.eof):
    # The range can end in the middle of a CSV row.
    rows.pop()
 index=[]
 max_visible=0
 for r in rows:
    assert r['symbol']==x['product']
    seen=max(int(r['timestamp']),int(r['local_timestamp']))
    if seen>max_visible:max_visible=seen
    if seen<=capture:
      if x['channel']=='trades':
        index.append((seen,r))
      else:
        good=all(r[s+'[0].price'] and r[s+'[0].amount'] for s in ('bids','asks'))
        if good:
           index.append((seen,r))
 assert max_visible>capture+3_000_000
 visible,row=max(index,key=lambda x:x[0])
 if x['channel']=='trades':
    return {'last':row['price'],'size':row['amount'],'side':row['side'],'trade_id':row['id'],
       'clock_seen_us':visible,'exchange_timestamp':row['timestamp'],
       'source_archive_covers_past_observation':True}
 bid,ask=D(row['bids[0].price']),D(row['asks[0].price'])
 assert 0<bid<ask
 return {'bid':str(bid),'ask':str(ask),'bid_quantity':row['bids[0].amount'],
   'ask_quantity':row['asks[0].amount'],'clock_seen_us':visible,
   'source_archive_covers_past_observation':True}

view={(x['product'],x['channel']):recover(x) for x in archive}
rows=[]
for asset in ('BTC','ETH'):
 S=asset+'-USDT'
 F=asset+'-USD-191004'
 spot=view[S,'trades']
 future=view[F,'trades']
 spotbook=view[S,'book_snapshot_5']
 futurebook=view[F,'book_snapshot_5']
 basis=D(future['last'])/(D(spot['last'])*quote)-1
 for item in (spot,future): assert capture-item['clock_seen_us']<30_000_000
 for item in (spotbook,futurebook): assert capture-item['clock_seen_us']<3_000_000
 rows.append({'asset':asset,'spot':spot,'future':future,'spot_book':spotbook,'future_book':futurebook,
      'basis':str(basis),'would_signal':abs(basis)>D('.015'),
      'expiry_utc':'2019-10-04T08:00:00Z'})
body={
 'publisher_snapshot_format':'Legacy v2 full-ticker response. The USDT record is genuine and selected without changing price. Its field layout is bridged to the single-ticker shape only in the offline control.',
 'provider_quote_visible_by_utc':iso(capture),'provider_capture_us':capture,
 'provider_reported_last_update_utc':iso(int(message['last_updated'])*1_000_000),
 'provider_metadata_time_utc':iso(int(receipt['metadata']['timestamp'])*1_000_000),
 'publisher_payload':receipt,'single_ticker_shaped_response_from_exact_record':{'data':message},
 'native_market_verified_prior_only':rows,'archive_provenance':archive,
 'range_note':'Eight HTTP byte-range prefixes reconstructed causal trade and book states with confirmed coverage beyond the common launch timestamp. Later observations are excluded from the source input.',
}
(root/'exact-provider-oct1-case642.json').write_bytes((json.dumps(body,indent=2)+'\n').encode())
for row in rows:
 print(row['asset'],row['spot']['last'],row['future']['last'],row['basis'],row['would_signal'],flush=True)
