"""Collect immutable PoW identity, two difficulty sources and the public node receipt."""
from datetime import datetime,timezone
from collections import Counter
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal as D
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from statistics import mean
import gzip,json,sys,struct,requests,time
import claims_move_sources as cm
from claims_move_sources import ROOT,sha,read,freeze
CACHE=Path('F:/Trade-research-scratch/bitcoin-retarget');CACHE.mkdir(parents=True,exist_ok=True)
PROTOCOL=ROOT/'retarget_move_protocol.md'
DOC=ROOT/'retarget_move_blocks.json.gz'
BARS=ROOT/'retarget_move_spot.json.gz'
SIGNALS=ROOT/'retarget_move_signals.json.gz'
INDEX='https://mempool.space/api/v1/mining/difficulty-adjustments/all'
UTC=timezone.utc
def epoch(s):return datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
def utc(t):return datetime.fromtimestamp(t,UTC)
def qtr(day):return day[:4]+'Q'+str((int(day[5:7])-1)//3+1)
def source(url):
    p=CACHE/(sha(url.encode())+'.raw')
    if p.exists():return p.read_bytes()
    for attempt in range(3):
        try:
            r=requests.get(url,timeout=11)
            if r.status_code==429:raise RuntimeError('public endpoint rate-limited')
            r.raise_for_status();p.write_bytes(r.content);return r.content
        except (requests.RequestException,RuntimeError):
            if attempt==2:raise
            time.sleep(2+attempt)
def target(bits):
    mant=bits&0x007fffff;exp=bits>>24
    assert mant and not bits&0x00800000 and 3<=exp<=32
    return mant<<(8*(exp-3))
def header(d):
    return struct.pack('<I',d['ver']&0xffffffff)+bytes.fromhex(d['prev_block'])[::-1]+bytes.fromhex(d['mrkl_root'])[::-1]+struct.pack('<III',int(epoch(d['time'])),d['bits'],d['nonce'])
def index():
    b=source(INDEX);a=sorted(json.loads(b),key=lambda z:z[1]);focus=[i for i,row in enumerate(a) if 2023<=utc(row[0]).year and utc(row[0]).date().isoformat()<='2026-11-30']
    return b,a[max(0,min(focus)-1):max(focus)+2]
def collect(row):
    stamp,h,diff,factor=row;node=f'https://api.blockcypher.com/v1/btc/main/blocks/{h}?limit=1';explorer=f'https://mempool.space/api/block-height/{h}'
    rec=dict(height=h,index_time=stamp,index_diff=str(diff),index_factor=str(factor),node_url=node,second_url=explorer,state='unknown')
    try:
        b=source(node);o=json.loads(b);z=source(explorer);raw=header(o);digest=sha256(sha256(raw).digest()).digest()[::-1].hex()
        assert h%2016==0 and o['height']==h and o['chain']=='BTC.main' and z.decode().strip()==o['hash']==digest
        assert int(epoch(o['time']))==stamp and int(digest,16)<=target(o['bits'])
        check=D(target(0x1d00ffff))/D(target(o['bits']));assert abs(check/D(str(diff))-1)<D('.00000001')
        rec.update(node_sha=sha(b),second_sha=sha(z),hash=digest,raw_header=raw.hex(),bits=o['bits'],miner_time=o['time'])
        received=o.get('received_time')
        if not received:rec['reason']='missing node received_time';return rec
        stamp_us=round(epoch(received)*1_000_000);entry=((stamp_us+299999999)//300000000)*300+60
        assert entry-epoch(received)>=60
        rec.update(received=received,day=utc(epoch(received)).date().isoformat(),t=entry,funding_clear=(entry%28800!=0 and entry//28800==(entry+600)//28800),state='verified')
    except (OSError,ValueError,KeyError,AssertionError,RuntimeError) as e:
        rec['reason']=type(e).__name__+': '+str(e)
        # A single provider receipt can be absent even when the confirmed target for the next period is public.
        try:
            z=source(explorer);block=z.decode().strip();u=f'https://mempool.space/api/block/{block}/header';v=source(u);raw=bytes.fromhex(v.decode().strip())
            bits=int.from_bytes(raw[72:76],'little');stamp=int.from_bytes(raw[68:72],'little')
            assert len(raw)==80 and sha256(sha256(raw).digest()).digest()[::-1].hex()==block and stamp==rec['index_time']
            assert int(block,16)<=target(bits) and abs(D(target(0x1d00ffff))/D(target(bits))/D(rec['index_diff'])-1)<D('.00000001')
            rec.update(second_sha=sha(z),fallback_url=u,fallback_sha=sha(v),hash=block,raw_header=raw.hex(),bits=bits)
        except (OSError,ValueError,KeyError,AssertionError,RuntimeError) as error:rec['fallback_reason']=str(error)
    return rec
def collect_all():
    b,rows=index();rr=[]
    for row in rows:
        r=collect(row);rr.append(r)
        if len(rr)%20==0:print(len(rr),Counter(z['state'] for z in rr),flush=True)
        # Anonymous BlockCypher and mempool rate limits are shared. Pace first fetches.
        if not r.get('node_sha'):time.sleep(1)
    for i,r in enumerate(rr):
        if i and rr[i-1].get('bits') and r.get('bits'):
            old=rr[i-1];assert old['height']+2016==r['height'];x=D(target(old['bits']))/D(target(r['bits']))-1
            assert abs((1+x)-D(r['index_factor']))<D('.00001')
            r.update(x=str(x),old_bits=old['bits'])
        elif i:r.update(state='unknown',reason=r.get('reason','prior or current target unavailable'))
    return dict(protocol=sha(PROTOCOL.read_bytes()),url=INDEX,index_sha=sha(b),rows=rr)
def forecast(docs,bars):
    p={(r['day'],r['symbol']):D(r['change']) for r in bars if r['state']=='verified'}
    ev=[];seen=set()
    for r in docs['rows']:
        day=r.get('day') or utc(r['index_time']).date().isoformat()
        if not '2023-01-01'<=day<='2026-11-30':continue
        first=qtr(day) not in seen;seen.add(qtr(day))
        y=str((p[day,'BTC']+p[day,'ETH'])/2) if (day,'BTC') in p and (day,'ETH') in p else None
        ev.append(dict(height=r['height'],day=day,t=r.get('t'),state=r['state'],x=r.get('x'),y=y,first_quarter=first,funding_clear=r.get('funding_clear')))
    tr=[q for q in ev if q['day']<'2025' and q['funding_clear'] and q['y'] is not None and q['state']=='verified' and q['x'] is not None];den=sum(D(v['x'])**2 for v in tr)
    b=sum(D(v['x'])*D(v['y']) for v in tr)/den if len(tr)>=30 and den else None
    for v in ev:
        f=b*D(v['x']) if b is not None and v['state']=='verified' and v['funding_clear'] else None
        v.update(prediction=str(f) if f is not None else None,side=(int(f>0)-int(f<0)) if f is not None else None,above_stress=(f is not None and abs(f)>D('.00267')))
    return dict(events=ev,trained=len(tr),beta=str(b) if b is not None else None,docs=sha(DOC.read_bytes()),bars=sha(BARS.read_bytes()))
if __name__=='__main__':
    if '--collect' in sys.argv:
        a=collect_all();print(Counter(z['state'] for z in a['rows']),flush=True);freeze(DOC,a)
    else:
        a=read(DOC);cm.CACHE=CACHE;jobs=[(r['day'],r['t'],s) for r in a['rows'] if r['state']=='verified' and '2023-01-01'<=r['day']<='2026-11-30' and r['funding_clear'] for s in ('BTC','ETH')]
        with ThreadPoolExecutor(8) as ex:b=list(ex.map(cm.candles,jobs))
        freeze(BARS,dict(rows=b,source_sha256=sha(DOC.read_bytes())));m=forecast(a,b);freeze(SIGNALS,m);print('training',m['trained'],m['beta'],'selected',Counter(q['day'][:4] for q in m['events'] if q['above_stress']))
