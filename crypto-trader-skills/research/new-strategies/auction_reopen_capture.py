"""Supervise one already verified future public auction event. Default CLI is offline."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parent
BASE=Path('F:/Trade-research-scratch/auction-reopen-dec05')
PIN='37e327c178e6508a36966c5b47ab1f1b67e1930f7e9e4645ad49717379bb5307'
NS=10**9
PRODUCTS_URL='https://cdn-ind.testnet.deltaex.org/v2/products?page_size=100&contract_types=perpetual_futures'
SYMBOLS=('BTCUSD','ETHUSD','SOLUSD','XRPUSD')


def utc(h,m,s=0):
    return int(datetime(2026,12,5,h,m,s,tzinfo=timezone.utc).timestamp())


FIRST=utc(15,0)
LAST=utc(18,59,30)
# Original session-04 first permitted coordinator start through last socket watermark.
PRIORITY=(utc(18,28,21),utc(18,45,48))


def stamps(h,target):
    """Earliest/latest host monotonic instants reaching UTC target at 500 ppm."""
    lo,hi=h['receipt_utc_ns']; mono=h['observed_monotonic_ns']
    if target*NS<hi:raise ValueError('Target must follow the original receipt')
    a=(target*NS-hi)*10**6
    b=(target*NS-lo)*10**6
    return mono+a//1_000_500, mono+(b+999_499)//999_500


def plan(h):
    fields=('grid_utc_s','T','D','E','X','observed_monotonic_ns')
    if (h.get('version')!=1 or h.get('protocol_sha256')!=PIN or h.get('symbol') not in ('BTC-USD','ETH-USD')
        or any(type(h.get(k)) is not int for k in fields)):
        raise ValueError('Invalid source identity or event clocks')
    lo,hi=h['receipt_utc_ns']
    g=h['grid_utc_s']; t=h['T']
    if not (type(lo) is int and type(hi) is int and FIRST<=g<=LAST and g%30==0
            and g*NS<=lo<=hi<=(g+5)*NS and t==hi//NS+1 and h['D']==t+118
            and h['E']==t+120 and h['X']==t+720 and h['X']+3<utc(19,13)):
        raise ValueError('Receipt, UTC grid or original deadline mismatch')
    return dict(probes=[h['D'],*range(h['E'],h['X']+1,60)],
                priority_conflict=lo<=(PRIORITY[1]+1)*NS and h['X']+3>=PRIORITY[0])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path,obj):
    """Publish each completed receipt once, without exposing a partial JSON document."""
    payload=json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode()
    tmp=path.with_suffix(path.suffix+'.partial')
    with tmp.open('xb') as f:
        f.write(payload);f.flush();os.fsync(f.fileno())
    os.link(tmp,path)
    tmp.unlink()


def catalog(folder,open_url=urlopen):
    """Seal the actual public response and the usable native terms before scoring."""
    begin=[time.time_ns(),time.monotonic_ns()]
    try:
        with open_url(PRODUCTS_URL,timeout=15) as response:
            if response.status!=200 or response.geturl()!=PRODUCTS_URL:raise ValueError('Invalid public catalog response')
            raw=response.read(4*1024*1024+1)
        finish=[time.time_ns(),time.monotonic_ns()]
        if len(raw)>4*1024*1024:raise ValueError('Product reply exceeds size cap')
        with (folder/'products.raw').open('xb') as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
        body=json.loads(raw); rows=body['result'];meta=body['meta']
        if body.get('success') is not True or meta['after'] or meta['total_count']!=len(rows):
            raise ValueError('Incomplete native catalog')
        products={}
        for row in rows:
            s=row.get('symbol')
            if s not in SYMBOLS:continue
            if s in products:raise ValueError('Duplicate contract')
            if (row['underlying_asset']['symbol']!=s[:-3] or row['quoting_asset']['symbol']!='USD'
                or row['settling_asset']['symbol']!='USD' or row['contract_type']!='perpetual_futures'):
                raise ValueError('Wrong contract identity')
            keys=('symbol','id','state','trading_status','contract_value','contract_type','notional_type',
                  'contract_unit_currency','tick_size','initial_margin','initial_margin_scaling_factor',
                  'taker_commission_rate','product_specs')
            products[s]={k:row[k] for k in keys}
            if not row['product_specs'].get('rate_exchange_interval'):raise ValueError('Missing funding interval')
        if set(products)!=set(SYMBOLS):raise ValueError('Missing registered asset')
        save(folder/'products.json',dict(url=PRODUCTS_URL,begin=begin,finish=finish,
             sha256=hashlib.sha256(raw).hexdigest(),products=products))
    except Exception as err:
        save(folder/'products-error.json',dict(url=PRODUCTS_URL,begin=begin,finish=[time.time_ns(),time.monotonic_ns()],
             error=type(err).__name__,reason=str(err)[:300]))


def capture(base, verify_handoff, write_witness, probe, catalog_reader=catalog):
    detector=base/'detector';folder=base/'capture'
    h=verify_handoff(detector); schedule=plan(h)
    if hashlib.sha256((ROOT/'auction_reopen_protocol.md').read_bytes().replace(b'\r\n',b'\n')).hexdigest()!=PIN:
        raise ValueError('Protocol digest changed')
    folder.mkdir(exist_ok=False)
    def stopped():
        return any(p.exists() for p in (base/'STOP',folder/'STOP',detector/'STOP'))
    def terminal(status,**extras):
        save(folder/'end.json',dict(status=status,event_id=h['event_id'],monotonic_ns=time.monotonic_ns(),**extras))
    begin=time.monotonic_ns()
    if stopped() or schedule['priority_conflict'] or begin>=stamps(h,h['D'])[0]:
        terminal('owner_or_quota' if stopped() else 'priority_reserved' if schedule['priority_conflict'] else 'late_handoff')
        return
    if begin<h['observed_monotonic_ns']:raise ValueError('Monotonic clock predates receipt; original host required')
    source=ROOT/'auction_reopen_socket.mjs'
    stop=stamps(h,h['X']+3)[1]
    # Also bound true-UTC occupancy above by the hard 19:13 cutoff.
    stop=min(stop,stamps(h,utc(19,13))[0]-1)
    save(folder/'registration.json',dict(protocol_sha256=PIN,event_id=h['event_id'],handoff_sha256=digest(detector/'handoff.json'),
         source_sha256=digest(source),reference=[time.time_ns(),time.monotonic_ns()],T=h['T'],D=h['D'],E=h['E'],X=h['X'],
         stop_monotonic_ns=str(stop),start_by_monotonic_ns=str(stamps(h,h['D'])[0]),probes=schedule['probes']))
    def pause(t,p):
        while p.poll() is None and not stopped():
            remaining=(t-time.monotonic_ns())/NS
            if remaining<=0:return True
            time.sleep(min(.1,remaining))
        return False
    def measure(t):
        try: q=probe()
        except Exception as err: q={'error':type(err).__name__}
        save(folder/f'probe-{t}.json',q)
    tasks=[]
    for u in schedule['probes']:
        tasks.append((stamps(h,u-10)[0],'clock',u))
    tasks.append((stamps(h,h['D'])[1]+220_000_000,'witness',h['D']))
    with (folder/'socket.log').open('xb') as log:
        proc=subprocess.Popen(['node',str(source),str(folder)],stdout=log,stderr=subprocess.STDOUT,
                              creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        try:
            save(folder/'processes.local.json',dict(parent=os.getpid(),child=proc.pid))
            with ThreadPoolExecutor(3) as workers:
                jobs=[workers.submit(catalog_reader,folder)]
                for when,action,target in sorted(tasks):
                    if not pause(when,proc):break
                    if action=='clock':
                        if time.monotonic_ns()>=stamps(h,target)[0]:
                            save(folder/f'probe-{target}.json',dict(error='probe_missed_cut'))
                        else: jobs.append(workers.submit(measure,target))
                    elif time.monotonic_ns()<stamps(h,h['E'])[0]:
                        try:
                            write_witness(base)
                        except Exception as err:
                            save(folder/'witness-error.json',dict(error=type(err).__name__,reason=str(err)[:300]))
                for job in jobs:job.result()
                pause(stop+NS,proc)
        finally:
            if proc.poll() is None:
                if time.monotonic_ns()<stop or stopped():(folder/'STOP').touch()
                try:proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.terminate();proc.wait(timeout=3)
            end=folder/'socket-end.json'
            status='incomplete'
            if end.exists() and json.loads(end.read_bytes())['reason']=='deadline' and proc.returncode==0:status='tape_sealed'
            terminal(status,child_code=proc.returncode,socket_end_sha256=digest(end) if end.exists() else None)


def watch(base, run_once):
    """Read local files only until the original detector publishes a handoff."""
    detector=base/'detector'
    if (base/'capture').exists():raise FileExistsError('Original capture already recorded')
    while time.time()<LAST+120:
        if (base/'STOP').exists() or (detector/'STOP').exists():return 'stopped'
        if (detector/'handoff.json').is_file():
            run_once()
            return 'handoff_observed'
        if (detector/'terminal.json').is_file():return 'detector_terminal_without_handoff'
        time.sleep(.15)
    return 'handoff_expired'


if __name__=='__main__':
    if sys.argv[1:] not in (['record'],['watch']):
        print('Offline by default. watch waits locally; record requires a verified current handoff.')
    else:
        from aligned_pair_capture import probe
        from auction_reopen_detector import verify_handoff
        from auction_reopen_spot import write_witness
        def run_once():capture(BASE,verify_handoff,write_witness,probe)
        if sys.argv[1:] == ['watch']:print(watch(BASE,run_once))
        else:run_once()

