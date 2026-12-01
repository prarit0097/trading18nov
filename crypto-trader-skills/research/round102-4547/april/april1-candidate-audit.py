import csv
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import sys
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(sys.argv[1])
OUT = Path(sys.argv[2])
WARMUP = OUT / 'warmup'
WARMUP.mkdir(exist_ok=True)
REPORT = OUT / 'april1-candidate-audit.json'
MANIFEST_SHA = '73c48c88925bf32e9453130281d00bcf9f21358c568330f044501a255fa6c2dc'
PERIOD = 900_000
LOOKBACK = 168
DATES = ('2022-03-30','2022-03-31','2022-04-01')
MAJORS = {'BTC_USDT','ETH_USDT'}

def stamp(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp()) * 1000

def utc(millis):
    return datetime.fromtimestamp(millis / 1000, timezone.utc).isoformat()

def digest(payload):
    return hashlib.sha256(payload).hexdigest()

def bounded_fetch(url, max_bytes, range_zip=False):
    headers = {'User-Agent':'archive-verification/1.0'}
    if range_zip:
        headers['Range'] = f'bytes=0-{max_bytes-1}'
    for trial in range(2):
        try:
            with urlopen(Request(url,headers=headers),timeout=9) as response:
                content = response.read(max_bytes+1)
                if len(content) > max_bytes:
                    raise ValueError(f'Exceeded {max_bytes} byte cap at {url}')
                return response.status,content
        except HTTPError as exc:
            if exc.code < 500 or trial == 1:
                raise
        except (TimeoutError, URLError):
            if trial == 1:
                raise
        sleep(.3)

def fetch_one(pair):
    market, date = pair
    market_name = market.replace('_','')
    name = f'{market_name}-15m-{date}.zip'
    url = f'https://data.binance.vision/data/futures/um/daily/klines/{market_name}/15m/{name}'
    checksum_url = url+'.CHECKSUM'
    row = {'market':market,'date_utc':date,'name':name,'url':url,'checksum_url':checksum_url}
    try:
        zip_path = WARMUP / name
        checksum_path = WARMUP / (name+'.CHECKSUM')
        if zip_path.is_file() and checksum_path.is_file():
            payload,sidecar = zip_path.read_bytes(),checksum_path.read_bytes()
            row['source']='verified scratch cache'
        else:
            row['checksum_http_status'],sidecar=bounded_fetch(checksum_url,1024)
            row['zip_http_status'],payload=bounded_fetch(url,32768,range_zip=True)
        expected, expected_name = sidecar.decode('ascii').split()
        assert expected_name == name and len(expected) == 64
        assert digest(payload) == expected, f'Checksum mismatch for {name}'
        assert len(payload) <= 32768
        zip_path.write_bytes(payload)
        checksum_path.write_bytes(sidecar)
        row.update(sha256=expected,bytes=len(payload))
    except HTTPError as exc:
        row.update(error=f'HTTP {exc.code}',http_status=exc.code,failed_url=exc.url)
    except (AssertionError, ValueError, OSError) as exc:
        row.update(error=str(exc) or type(exc).__name__)
    return row

def read_bars(file, first, stop):
    parsed = {}
    with ZipFile(file) as archive, archive.open(archive.namelist()[0]) as raw:
        for fields in csv.reader(io.TextIOWrapper(raw,encoding='utf-8')):
            if not fields[0].isdigit():
                continue
            clock = int(fields[0])
            if first <= clock < stop:
                assert int(fields[6]) == clock + PERIOD - 1 and clock not in parsed
                parsed[clock] = Fraction(fields[1]),int(fields[8])
    return parsed

def main():
    previous = json.loads((ROOT / 'fmz-native-round75-4547-ghost-trend.json').read_bytes())
    universe = previous['authored_symbols']
    assert len(universe) == len(set(universe)) == 51
    assert previous['authored_numeric_fmz_defaults']['bfCount']==LOOKBACK
    manifest_file=ROOT/'binance-archive-manifest.json'
    assert digest(manifest_file.read_bytes()) == MANIFEST_SHA
    # Check the delisted-at-a-later-date member first before querying the rest of the archive.
    controls = ('SC_USDT','APE_USDT')
    tasks=[(market,date) for market in universe if market not in controls for date in DATES]
    receipts=[]
    with ThreadPoolExecutor(max_workers=12) as pool:
        exams=[[(market,date) for market in controls for date in DATES]]
        exams.extend(tasks[offset:offset+12] for offset in range(0,len(tasks),12))
        for batch in exams:
            rows=list(pool.map(fetch_one,batch))
            receipts.extend(rows)
            if any('error' in row for row in rows):
                break
    packet={'source_revision':previous['source_revision'],'candle_manifest_sha256':MANIFEST_SHA,
            'exact_candidates_requested':'April 1, 2022 UTC and 51 exact configured Binance USD-M futures markets',
            'warmup_receipts':receipts,'warmup_files_verified':sum('sha256' in r for r in receipts),'results':[]}
    if len(receipts)!=51*len(DATES) or any('error' in r for r in receipts):
        failures=[row for row in receipts if 'error' in row]
        packet['conclusion']='An exact warm-up archive row could not be retrieved. Ranking was skipped.'
        packet['failure_receipts']=failures
        return packet
    sample=stamp('2022-04-01')
    read_start=sample-(LOOKBACK+1)*PERIOD
    read_stop=sample+96*PERIOD
    bars={}
    for market in universe:
        market_name=market.replace('_','')
        files=[WARMUP/f'{market_name}-15m-{day}.zip' for day in DATES]
        bars[market]={}
        for f in files:
            batch=read_bars(f,read_start,read_stop)
            assert not (bars[market].keys() & batch.keys())
            bars[market].update(batch)
        assert sorted(bars[market]) == list(range(read_start,read_stop,PERIOD))
    packet['market_archives_verified']=len(universe)

    def rank(first,last):
        counts=Counter()
        invalid=[]
        majors=[]
        for clock in range(first,last,PERIOD):
            now=[bars[m][clock] for m in universe]
            ago=[bars[m][clock-LOOKBACK*PERIOD] for m in universe]
            zero_trades=[m for m,n,a in zip(universe,now,ago) if not (n[1] and a[1])]
            if zero_trades:
                invalid.append({'bar_open_utc':utc(clock),'zero_trade_markets':zero_trades})
                continue
            change=[abs(n[0]-a[0])/a[0] for n,a in zip(now,ago)]
            idx=change.index(max(change))
            winner=universe[idx]
            counts[winner]+=1
            if winner in MAJORS:
                majors.append({'symbol':winner,'bar_open_utc':utc(clock),'completion_utc':utc(clock+PERIOD),
                               'direction_if_flat':'BUY' if now[idx][0]>ago[idx][0] else 'SELL',
                               'return_abs_fraction':str(change[idx])})
        return {'compared':(last-first)//PERIOD,'valid_clocks':sum(counts.values()),'winner_counts':dict(sorted(counts.items())),
                'unserviceable':invalid,'major_candidates':majors}
    packet['april1_bar_open_dayscope'] = rank(sample,read_stop)
    packet['april1_causal_completed_bar_decisions'] = rank(sample-PERIOD,read_stop-PERIOD)
    packet['first_history_utc']=utc(read_start)
    packet['sc_delisted_utc']=previous['sc_delisting_utc']
    packet['conclusion']='Computed a candidate existence check only. Exact historical FMZ deployment parameters and executor remain unattested.'
    return packet

packet=main()
REPORT.write_text(json.dumps(packet,ensure_ascii=True,indent=2)+'\n',encoding='utf-8')
summary={k:v for k,v in packet.items() if k not in ('warmup_receipts',)}
for scope in ('april1_bar_open_dayscope','april1_causal_completed_bar_decisions'):
    if scope in summary:
        summary[scope]={**summary[scope],'unserviceable':summary[scope]['unserviceable'][:3]}
print(json.dumps(summary,ensure_ascii=True))
print('JSON SHA-256 '+digest(REPORT.read_bytes()))

