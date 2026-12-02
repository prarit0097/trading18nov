"""Verify archived funding and screen conditional TP quotes without replaying orders."""
from bisect import bisect_left, bisect_right
from csv import reader
from datetime import datetime, timezone
from decimal import Decimal as D
from gzip import open as gzip_open
from hashlib import sha256
from io import BytesIO, TextIOWrapper
from pathlib import Path
from zipfile import ZipFile
import json

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
DAY = 1654041600000
EVENT = DAY + 960 * 60000


def read(path, digest):
    data = path.read_bytes()
    assert sha256(data).hexdigest() == digest, path
    return data


def packet(relative, digest):
    return json.loads(read(ROOT / relative, digest))


def issuer(symbol, kind):
    folder = ROOT / 'round116' / 'ghost-issuer' / symbol
    digest, zip_name = (folder / f'{kind}-checksum.body').read_text().split()
    data = read(folder / f'{kind}-file.body', digest)
    with ZipFile(BytesIO(data)) as archive:
        member, = archive.namelist()
        assert member == zip_name.replace('.zip', '.csv')
        with archive.open(member) as handle:
            rows = list(reader(TextIOWrapper(handle, encoding='utf-8')))
    return rows, {'archive_name': zip_name, 'archive_member': member, 'sha256': digest, 'archive_bytes': len(data)}


def utc(millis):
    return datetime.fromtimestamp(millis / 1000, timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')


def describe(row):
    return None if row is None else {'utc': utc(row[0]), 'venue_ms': row[0], 'last_trade_id': row[1], 'price': str(row[2])}


rank_path = 'round112/ghost4547/june1-exact-selector.json'
rank_sha = '4eb556c56bd733b360a0dc8dfa476c4f0fecc0766c21665c11498ed157de4a3a'
ranks = packet(rank_path, rank_sha)
source_path = 'round75/ghost4547/reproducibility/4548.md'
source_sha = '248c97ccb86be9441c36fdd2f4e34ebba41dbc83087bbc981d25173c13ade854'
source = read(ROOT / source_path, source_sha)
assert b'side == 0 and price >= firstPrice' in source and b'side == 1 and price <= firstPrice' in source
assert b'positionAmt = stopSurplusCount*positionAmt' in source
for minute, symbol, close in ((900,'ENS','11.402'),(915,'PEOPLE','0.02156'),(930,'PEOPLE','0.02148'),
                              (945,'PEOPLE','0.02135'),(1080,'ENS','10.852'),(1095,'PEOPLE','0.02055'),
                              (1110,'AXS','21.81'),(1125,'AXS','21.77'),(1140,'AXS','21.75')):
    record = ranks[minute // 15]
    assert record['symbol'] == symbol+'_USDT' and D(str(record['close'])) == D(close)
assert all(D(str(row['close'])) < D('21.77') and row['symbol'] == 'AXS_USDT' for row in ranks[77:])

capture = {symbol: ROOT / 'round117' / folder for symbol, folder in (
    ('ENSUSDT','ens4547'),('PEOPLEUSDT','people4547'),('AXSUSDT','axs-final'))}
manifest_names = {'ENSUSDT': 'ens-quote-manifest.json', 'PEOPLEUSDT': 'people-quote-manifest.json',
                  'AXSUSDT':'axs-final-quotes-manifest.json'}
manifest_hashes = {'ENSUSDT': 'de7f29d6ae41df6e04bea2a55f424f009d65bf4e99e8f96437fad3f34c3f58b8',
                   'PEOPLEUSDT':'4d7b973835f91bc791a84c75366010faf28ee261c5e2bcc54e3d0b1e72744c1a',
                   'AXSUSDT':'33ed1cafc3619bd2c8cda69ff4914e628f6cebd32d0f839ca92cf6fb13694eda'}


def quote(symbol, minute, arrival=80):
    folder = capture[symbol]
    manifest = json.loads(read(folder / manifest_names[symbol], manifest_hashes[symbol]))
    receipt, = (item for item in manifest if item['offset_min'] == minute)
    file = folder / receipt['file']
    digest = receipt.get('sha256', receipt.get('compressed_sha256'))
    assert len(read(file, digest)) == receipt.get('bytes', receipt.get('compressed_bytes'))
    with gzip_open(file, 'rb') as handle:
        events = [(at.decode(), json.loads(row)['data']) for at, row in
                  (line.split(b' ',1) for line in handle if line.strip())]
    offset = DAY+minute*60_000+15_000
    source_ms = offset+40
    source_tag = utc(source_ms).removesuffix('Z')+'0000Z'
    source_trade = max((body for at,body in events if at<=source_tag and body['e']=='trade' and body['T']<=source_ms), key=lambda x:x['t'])
    arrival_ms = offset+arrival
    venue_bbo = max((body for _,body in events if body['e']=='bookTicker' and body['T']<=arrival_ms), key=lambda x:x['u'])
    return {'minute':minute,'quote_archive':file.name,'sha256':digest,'source_last_utc':utc(source_ms),
            'source_last_trade':{key:source_trade[key] for key in ('p','T','t')},'route_utc':utc(arrival_ms),
            'venue_best_quote':{key:venue_bbo[key] for key in ('b','B','a','A','T','u')}}


fund_rows, fund_receipt = issuer('PEOPLEUSDT', 'funding')
mark_rows, mark_receipt = issuer('PEOPLEUSDT', 'mark')
fund_index, fund = next((i,row) for i,row in enumerate(fund_rows,1) if row[0] == str(EVENT))
mark_index, mark = next((i,row) for i,row in enumerate(mark_rows,1) if row[0] == str(EVENT))
assert fund == ['1654099200000','8','0.00010000'] and mark[1] == '0.02114316'
fund_receipt.update(csv_line=fund_index,csv_row=fund)
mark_receipt.update(csv_line=mark_index,csv_row=mark)

# These venue quote-derived basis estimates screen missing data. The callback replay decides executed basis and quantity.
cases = [
    ('ENSUSDT',900,915,'11.388',-1),
    ('PEOPLEUSDT',915,930,'0.0214415',-1),
    ('PEOPLEUSDT',930,945,'0.02130',1),
    ('PEOPLEUSDT',945,1080,'0.02119',-1),
    ('ENSUSDT',1080,1095,'10.8287',-1),
    ('PEOPLEUSDT',1095,1110,'0.02059',-1),
    ('AXSUSDT',1110,1125,'21.76',-1),
    ('AXSUSDT',1125,1140,'21.72',1),
    ('AXSUSDT',1140,1440,'21.43',-1),
]
trades = {}
for symbol in sorted({row[0] for row in cases}):
    raw, receipt = issuer(symbol, 'trades')
    events = sorted((int(row[5]),int(row[4]),D(row[1])) for row in raw if row[0].isdigit())
    trades[symbol] = (events,[event[0] for event in events],receipt)

quote_inputs = {minute: quote(symbol,minute) for symbol,minute,_,_,_ in cases}
assert quote_inputs[915]['source_last_trade']['p'] == '0.02146'
assert quote_inputs[945]['venue_best_quote']['b'] == '0.02119'
assert D(quote_inputs[1110]['source_last_trade']['p']) == D('21.77')
assert D(quote_inputs[1125]['venue_best_quote']['a']) == D('21.72')
assert D(quote_inputs[1140]['venue_best_quote']['b']) == D('21.43')

screens = []
for symbol,start,end,estimate,side in cases:
    basis = D(estimate)
    condition = basis * (1 + side * D('0.03'))
    events,times,_ = trades[symbol]
    begin = DAY+start*60_000+15_080
    cutoff = DAY+end*60_000
    segment = events[bisect_left(times,begin):bisect_left(times,cutoff)]
    qualifying = [event for event in segment if side*(event[2]-condition)>=0]
    poll_match = None
    poll_ms = None
    for minute in range(start,end,15):
        scan = DAY+minute*60_000+15_000+(80 if minute==start else 0)
        for clock in range(scan,min(DAY+(minute+15)*60_000,cutoff),3000):
            last = events[bisect_right(times,clock)-1]
            if side*(last[2]-condition)>=0:
                poll_match = last
                poll_ms = clock
                break
        if poll_match:
            break
    minutes = sorted({(event[0]-DAY)//60_000 for event in qualifying})
    screen = {'symbol':symbol,'held_from':utc(begin),'through_exclusive':utc(cutoff),
              'assumed_side':'LONG' if side>0 else 'SHORT','indicative_entry_basis':str(basis),'threshold':str(condition),
              'signed_price_min':str(min(event[2] for event in segment)), 'signed_price_max':str(max(event[2] for event in segment)),
              'first_qualifying_signed_event':describe(qualifying[0] if qualifying else None),
              'first_3s_venue_poll_utc':utc(poll_ms) if poll_ms is not None else None,
              'first_3s_venue_poll_trade':describe(poll_match), 'eligible_print_minutes':minutes}
    if poll_match:
        window = events[bisect_left(times,poll_ms-300):bisect_right(times,poll_ms)]
        screen['first_3s_venue_poll_minute'] = (poll_ms-DAY)//60_000
        screen['signed_qualifying_prints_within_300ms_before_first_venue_poll'] = [describe(event) for event in window if side*(event[2]-condition)>=0]
    screens.append(screen)
assert [row['first_3s_venue_poll_minute'] for row in screens if row['first_3s_venue_poll_utc']] == [1038,1212]

report = {'strategy_id':4547, 'date_utc':'2022-06-01', 'selector_sha256':rank_sha, 'helper_source_sha256':source_sha,
          'funding': {'symbol':'PEOPLEUSDT','utc':utc(EVENT),'venue_ms':EVENT,'signed_rate':fund[2],'interval_hours':int(fund[1]),
                      'issuer_minute_mark_open_reference':mark[1],'cash_debit_per_unit_for_long_usdt':str(D(fund[2])*D(mark[1])),
                      'expected_held_side_given_verified_route_candidates':'SHORT',
                      'funding_archive':fund_receipt,'mark_archive':mark_receipt},
          'route_quote_inputs':quote_inputs,'quote_manifest_hashes':manifest_hashes,
          'signed_trade_archives':{symbol:row[2] for symbol,row in trades.items()},
          'conditional_signed_stop_screens':screens,'priority_native_quote_minutes':{'PEOPLEUSDT':[1038],'AXSUSDT':[1212]},
          'scope':'Signed archive venue-time observations and verified raw quote inputs. A quote-derived basis screens missing raw data. Venue-time trade eligibility does not determine receipt-clock availability or modeled fills.',
          'results':[]}
encoded = (json.dumps(report,indent=2)+'\n').encode()
(OUT / 'people-funding-and-next-stop-inputs.json').write_bytes(encoded)
print(sha256(encoded).hexdigest())
for row in screens:
    print(row['symbol'],row['held_from'],row['first_3s_venue_poll_utc'],row['eligible_print_minutes'][:4])