"""Rebuild compact availability masks from original cached public replies, without downloads."""
from argparse import ArgumentParser
from base64 import b64encode
from collections import Counter,defaultdict
from datetime import timezone,datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs,urlparse,urlencode
import gzip,json,os,re
from tape_calendar_coverage import ROOT, BLOCKS, SYMBOLS, epoch

PTH=ROOT/'tape_calendar_receipts.json.gz'
CACHE=Path('F:/Trade-research-scratch')
VENUES={'demo':'https://cdn-ind.testnet.deltaex.org/v2','production':'https://api.india.delta.exchange/v2'}


def cached_index():
    found={}
    for parent,dirs,files in os.walk(CACHE):
        dirs[:]=[v for v in dirs if v not in ('node_modules','.git','__pycache__','objects') and not ('npm-cache' in v or v.startswith('retained-git') or v.endswith('workbook'))]
        for name in files:
            if re.fullmatch(r'[0-9a-f]{64}\.gz',name):found[name[:-3]]=Path(parent)/name
    return found


def references(obj,group):
    if isinstance(obj,dict):
        url=obj.get('url','')
        if ('delta.exchange' in url or 'testnet.deltaex.org' in url) and '/history/candles?' in url:
            if parse_qs(urlparse(url).query).get('resolution')==['1m']:
                h=obj.get('response_sha256',obj.get('sha256'))
                if h:
                    if url in group:assert h==group[url]
                    group[url]=h
        for k,v in obj.items():
            if k not in ('rows','series','market','schedule'):references(v,group)
    elif isinstance(obj,list) and obj and isinstance(obj[0],dict):
        for v in obj:references(v,group)


def extract():
    cache=cached_index()
    refs={}
    source_files=['native_reactivation_*_production.json.gz','seasonal_room*production.json.gz',
                  'calendar_impulse_inputs.json.gz','shock_recovery_inputs.json.gz',
                  'jump_roster_delta.json.gz','jump_recovery_delta.json.gz']
    for pattern in source_files:
        for p in sorted(ROOT.glob(pattern)):
            references(json.loads(gzip.decompress(p.read_bytes())),refs)
    names=set(SYMBOLS)|{'MARK:'+s for s in SYMBOLS}
    lookup={urlparse(u).netloc:v for v,u in VENUES.items()}
    holidays=set()
    for start,n in BLOCKS.items():
        for day in range(epoch(start),epoch(start)+n*86400,86400):holidays.add(day)
    full=defaultdict(set)
    for day in range(epoch('2025-01-01'),epoch('2026-12-03'),86400):
        for venue,host in VENUES.items():
            for end in (day+86340,day+86399):
                for s in sorted(names):
                    url=host+'/history/candles?'+urlencode(dict(symbol=s,resolution='1m',start=day,end=end))
                    key=sha256(url.encode()).hexdigest()
                    if key in cache:
                        full[venue,day].add(s)
                        if day in holidays:refs.setdefault(url,None)
    ref_rows=[]; bins=defaultdict(lambda:[0,0,0]); covered=Counter()
    def mark(venue,s,t,active):
        d=t//86400*86400
        if d not in holidays:return
        bit=1<<((t-d)//60);b=bins[(venue,d,s)]
        b[0]|=bit;b[1 if active else 2]|=bit
    for url,expected in sorted(refs.items()):
        parts=urlparse(url);venue=lookup[parts.netloc];qs=parse_qs(parts.query);s=qs['symbol'][0]
        if s not in names:continue
        key=sha256(url.encode()).hexdigest()
        raw_file=cache.get(key)
        if raw_file is None:
            kind='mark' if s.startswith('MARK:') else 'trade'
            named=CACHE/'holdout-calendar-2025'/f"{venue}_{kind}_{s.removeprefix('MARK:')}_{qs['start'][0]}.gz"
            if named.is_file() and int(qs['end'][0])-int(qs['start'][0])==86399:
                raw_file=named
                assert expected and expected==named.with_suffix('.sha256').read_text().strip()
            else:
                covered['absent_local_raw']+=1
                continue
        body=gzip.decompress(raw_file.read_bytes());actual=sha256(body).hexdigest()
        if expected:assert actual==expected
        data=json.loads(body);assert data['success']
        seen=set();start,end=int(qs['start'][0]),int(qs['end'][0])
        for r in data['result']:
            t=r['time']
            if not start<=t<=end:continue
            assert t%60==0 and t not in seen and 0<r['low']<=min(r['open'],r['close'])<=max(r['open'],r['close'])<=r['high']
            seen.add(t)
            if s.startswith('MARK:'):active=True
            else:
                v=r['volume'];assert v>=0 and int(v)==v
                active=v>=3
            mark(venue,s,t,active)
        ref_rows.append([url,actual,len(seen)])
        covered['raw_verified']+=1
    daily=json.loads((ROOT/'crosslead_v2_manifest.json').read_bytes())
    for group in ('nov11_20','nov22_dec01'):
        for q in daily[group]:
            p=CACHE/'crosslead_v2'/q['file'];blob=p.read_bytes();h=sha256(blob).hexdigest();assert h==q['sha256']
            file=json.loads(gzip.decompress(blob))
            for s in names:
                assert len(file[s])==q['rows'][s];seen=set()
                for t,o,hi,lo,c,v in file[s]:
                    assert t%60==0 and t not in seen and 0<lo<=min(o,c)<=max(o,c)<=hi
                    seen.add(t);mark('demo',s,t,True if s.startswith('MARK:') else v>=3)
            ref_rows.append([q['file'],h,sum(q['rows'][s] for s in names)])
    def blob(mask):
        return b64encode(mask.to_bytes(180,'little')).decode()
    return dict(full_day_request_search=dict(years=['2025-01-01','2026-12-02'],complete={v:sorted(datetime.fromtimestamp(d,timezone.utc).date().isoformat() for (w,d),sy in full.items() if w==v and sy==names) for v in VENUES}),
                covered=dict(covered),sources=ref_rows,conflicting_minutes=sum((v[1]&v[2]).bit_count() for v in bins.values()),
                masks=[[v,d,s,blob(seen),blob(yes&~no)] for (v,d,s),(seen,yes,no) in sorted(bins.items())])

if __name__=='__main__':
    p=ArgumentParser();p.add_argument('--write',action='store_true');a=p.parse_args()
    result=extract();data=json.dumps(result,sort_keys=True,separators=(',',':')).encode()
    if a.write:PTH.write_bytes(gzip.compress(data,mtime=0))
    assert gzip.decompress(PTH.read_bytes())==data
    print(result['covered'],len(result['sources']),len(result['masks']),result['conflicting_minutes'],PTH.stat().st_size)
