"""Finite public capture. A run-local STOP flag terminates only this process's direct child."""
from concurrent.futures import ThreadPoolExecutor
from math import ceil
import os, subprocess, time, urllib.request
from aligned_pair_capture import probe, stamp
from roster_books import *

def wait(t):
    while time.time()<t:
        if (SCRATCH/'STOP').exists():raise InterruptedError('owner_or_quota_stop')
        time.sleep(min(.2,max(0,t-time.time())))

def public_catalog():
    url='https://cdn-ind.testnet.deltaex.org/v2/products?page_size=100&contract_types=perpetual_futures'
    start=stamp()
    with urllib.request.urlopen(url,timeout=15) as r:raw=r.read()
    data=json.loads(raw);assert not data['meta']['after'] and data['meta']['total_count']==len(data['result'])
    keys=('symbol','id','state','trading_status','contract_value','contract_type','notional_type','contract_unit_currency','tick_size','initial_margin','initial_margin_scaling_factor','taker_commission_rate','product_specs')
    products={}
    for p in data['result']:
        s=p['symbol']
        if s==p['underlying_asset']['symbol']+'USD' and p['underlying_asset']['symbol'] in OWNER and p['notional_type']=='vanilla' and p['quoting_asset']['symbol']==p['settling_asset']['symbol']=='USD' and p['contract_type']=='perpetual_futures' and p['state']=='live' and p['trading_status']=='operational':
            products[s]={k:p[k] for k in keys}
    assert sorted(products)==FIVE and all(p['product_specs']['expiry_interval']==28800 for p in products.values())
    (SCRATCH/'products.raw').write_bytes(raw)
    return dict(url=url,begin=start,finish=stamp(),sha256=sha(raw),inventory=[p['symbol'] for p in data['result']],products=products)

def collect(epoch,reference,allproducts):
    wait(epoch-8)
    pre=probe();off=calibrated(pre,reference,epoch,True)['range_ms'];save(SCRATCH/f'probe-{epoch}.json',pre)
    wait(epoch+1.3)
    material=phase(epoch,rows(SCRATCH),off)
    save(SCRATCH/f'phase-{epoch}.json',material)
    if epoch+10 in SLOTS:
        tag=epoch+10
        anchor=read(SCRATCH/f'phase-{tag-120}.json')
        witness=select(anchor,material,allproducts);obj=dict(slot=tag,created=stamp(),selection=witness)
        path=SCRATCH/f'witness-{tag}.json'
        with path.open('xb') as fd:fd.write(blob(obj));fd.flush();os.fsync(fd.fileno())
        finished=stamp()
        save(SCRATCH/f'witness-seal-{tag}.json',dict(finished=finished,sha256=sha(path.read_bytes())))
    return epoch

def main():
    SCRATCH.mkdir(parents=True,exist_ok=True);(SCRATCH/'once.lock').open('x').close()
    ref=stamp(); assert ref[0]/1e9 < SLOTS[0]-140
    product_info=public_catalog();save(SCRATCH/'products.json',product_info)
    original=(ROOT/'passive_microtape.mjs').read_bytes()
    src=original.decode('utf8');old="const symbols = ['BTCUSD','ETHUSD','SOLUSD','XRPUSD'];";assert src.count(old)==1
    derived=src.replace(old,"const symbols = ['BTCUSD','ETHUSD','SOLUSD','XRPUSD','DOGEUSD'];").encode()
    nodepath=SCRATCH/'five.mjs';nodepath.write_bytes(derived)
    deadline=SLOTS[-1]+605;log=(SCRATCH/'worker.log').open('x')
    proc=subprocess.Popen(['node',str(nodepath),str(SCRATCH),str(ceil(deadline-time.time())),'95'],stdout=log,stderr=subprocess.STDOUT)
    state=dict(reference=ref,original_sha256=sha(original),recorder_sha256=sha(derived),protocol=sha(PROTOCOL.read_bytes()),pid=os.getpid(),node_pid=proc.pid,deadline=deadline)
    save(SCRATCH/'worker.json',state)
    jobs=sorted(set(v for t in SLOTS for v in (t-120,t-10,t,t+600)))
    try:
        with ThreadPoolExecutor(len(jobs)) as pool:
            tasks={t:pool.submit(collect,t,ref,product_info['products']) for t in jobs}
            for t,job in tasks.items():
                try:job.result()
                except Exception as e:save(SCRATCH/f'failed-{t}.json',dict(reason=type(e).__name__,detail=str(e)))
        wait(deadline+4)
    finally:
        if proc.poll() is None:proc.terminate()
        proc.wait(timeout=6);state.update(done=stamp(),returncode=proc.returncode);save(SCRATCH/'worker.json',state);log.close()
if __name__=='__main__':main()
